import unittest
from unittest.mock import patch

from ingestion_service.safe_fetch import FetchPolicyError, SafeHttpFetcher


class SafeFetchTests(unittest.TestCase):
    def test_rejects_non_https_url(self):
        fetcher = SafeHttpFetcher(("example.com",), 1024)
        with self.assertRaisesRegex(FetchPolicyError, "HTTPS"):
            fetcher._validate_url("http://example.com/notices")

    def test_rejects_unlisted_host(self):
        fetcher = SafeHttpFetcher(("example.com",), 1024)
        with self.assertRaisesRegex(FetchPolicyError, "allow-listed"):
            fetcher._validate_url("https://other.example/notices")

    @patch("ingestion_service.safe_fetch.socket.getaddrinfo")
    def test_rejects_private_resolution(self, getaddrinfo):
        getaddrinfo.return_value = [(None, None, None, None, ("127.0.0.1", 443))]
        fetcher = SafeHttpFetcher(("example.com",), 1024)
        with self.assertRaisesRegex(FetchPolicyError, "non-public"):
            fetcher._validate_url("https://example.com/notices")


if __name__ == "__main__":
    unittest.main()
