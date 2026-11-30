from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx


class FetchPolicyError(ValueError):
    pass


@dataclass(frozen=True)
class FetchResult:
    final_url: str
    content: bytes
    content_type: str
    etag: str | None


class SafeHttpFetcher:
    def __init__(
        self,
        allowed_hosts: tuple[str, ...],
        max_bytes: int,
        timeout_seconds: float = 20,
        max_redirects: int = 3,
    ) -> None:
        self.allowed_hosts = {host.lower() for host in allowed_hosts}
        self.max_bytes = max_bytes
        self.timeout_seconds = timeout_seconds
        self.max_redirects = max_redirects

    def _validate_url(self, url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme != "https":
            raise FetchPolicyError("Only HTTPS source URLs are allowed")
        if not parsed.hostname or parsed.hostname.lower() not in self.allowed_hosts:
            raise FetchPolicyError(f"Host is not allow-listed: {parsed.hostname}")
        if parsed.username or parsed.password:
            raise FetchPolicyError("Credentials in source URLs are not allowed")
        if parsed.port not in (None, 443):
            raise FetchPolicyError("Only the standard HTTPS port is allowed")

        addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses:
            raise FetchPolicyError("Source host did not resolve")
        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])
            if not ip.is_global:
                raise FetchPolicyError(f"Source resolved to a non-public address: {ip}")

    def fetch(self, url: str, json_body: dict | None = None) -> FetchResult:
        current_url = url
        method = "GET" if json_body is None else "POST"
        with httpx.Client(timeout=self.timeout_seconds, follow_redirects=False) as client:
            for redirect_count in range(self.max_redirects + 1):
                self._validate_url(current_url)
                with client.stream(
                    method,
                    current_url,
                    json=json_body,
                    headers={"User-Agent": "AgenticBidIngestion/0.1"},
                ) as response:
                    if response.is_redirect:
                        if redirect_count == self.max_redirects:
                            raise FetchPolicyError("Source exceeded the redirect limit")
                        location = response.headers.get("location")
                        if not location:
                            raise FetchPolicyError("Source returned a redirect without a location")
                        current_url = urljoin(current_url, location)
                        continue

                    response.raise_for_status()
                    content_length = response.headers.get("content-length")
                    if content_length and int(content_length) > self.max_bytes:
                        raise FetchPolicyError("Source exceeded the configured byte limit")

                    chunks: list[bytes] = []
                    total = 0
                    for chunk in response.iter_bytes():
                        total += len(chunk)
                        if total > self.max_bytes:
                            raise FetchPolicyError("Source exceeded the configured byte limit")
                        chunks.append(chunk)

                    return FetchResult(
                        final_url=str(response.url),
                        content=b"".join(chunks),
                        content_type=response.headers.get("content-type", "").split(";")[0],
                        etag=response.headers.get("etag"),
                    )

        raise FetchPolicyError("Source fetch did not produce a response")
