"""One connection helper for SQLite (local runs and tests) and PostgreSQL (DATABASE_URL set).

Call sites write SQLite-style SQL with `?` placeholders. The PostgreSQL wrapper adapts the placeholders and
turns `BEGIN IMMEDIATE` (SQLite's write lock) into a transaction-scoped advisory lock.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import Lock
from typing import Any, Iterator

ENTRA_SCOPE = "https://ossrdbms-aad.database.windows.net/.default"
WRITE_LOCK_ID = 7241  # arbitrary key shared by every writer that needs serialising


class Row(dict):
    """A result row readable by column name or position, like sqlite3.Row."""

    def __getitem__(self, key):
        return super().__getitem__(key) if isinstance(key, str) else list(self.values())[key]


def _row_factory(cursor):
    names = [column.name for column in cursor.description or []]
    return lambda values: Row(zip(names, values))


class PostgresConnection:
    def __init__(self, connection) -> None:
        self.connection = connection

    def execute(self, sql: str, params: tuple[Any, ...] | None = None):
        if sql.strip() == "BEGIN IMMEDIATE":
            return self.connection.execute("SELECT pg_advisory_xact_lock(%s)", (WRITE_LOCK_ID,))
        return self.connection.execute(sql.replace("?", "%s"), params)

    def executescript(self, script: str) -> None:
        self.connection.execute(script)  # no parameters, so several statements are allowed


_credential = None


def _entra_token() -> str:
    global _credential
    from azure.identity import DefaultAzureCredential

    _credential = _credential or DefaultAzureCredential()
    return _credential.get_token(ENTRA_SCOPE).token


def _open(path: Path, database_url: str):
    """Return (raw connection, connection handed to callers)."""
    if not database_url:
        path.parent.mkdir(parents=True, exist_ok=True)
        # A shared request connection may be used by several worker threads one after another.
        connection = sqlite3.connect(path, timeout=10, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection, connection

    import psycopg

    # Without a password in the URL the managed identity's Entra token is used instead.
    extra = {} if "password=" in database_url else {"password": _entra_token()}
    connection = psycopg.connect(database_url, row_factory=_row_factory, **extra)
    return connection, PostgresConnection(connection)


@contextmanager
def _transaction(raw, wrapped) -> Iterator[Any]:
    try:
        yield wrapped
    except BaseException:
        raw.rollback()
        raise
    raw.commit()


_request: ContextVar[dict | None] = ContextVar("database_request", default=None)


@contextmanager
def request_scope() -> Iterator[None]:
    """Reuse one database connection for every block run during a single web request."""
    scope = {"lock": Lock(), "open": True}
    token = _request.set(scope)
    try:
        yield
    finally:
        _request.reset(token)
        with scope["lock"]:
            scope["open"] = False
            connection = scope.pop("raw", None)
        if connection is not None:
            connection.close()


@contextmanager
def connect(path: Path, database_url: str = "") -> Iterator[Any]:
    """Yield a connection whose transaction commits on success and rolls back on error."""
    scope = _request.get()
    # Nested or parallel blocks keep their own connection, exactly as without a request scope.
    if scope is not None and scope["lock"].acquire(blocking=False):
        try:
            if scope["open"] and scope.get("key", (path, database_url)) == (path, database_url):
                if "raw" not in scope:
                    scope["raw"], scope["wrapped"] = _open(path, database_url)
                    scope["key"] = (path, database_url)
                try:
                    with _transaction(scope["raw"], scope["wrapped"]) as db:
                        yield db
                except BaseException:
                    if getattr(scope["raw"], "closed", False):
                        scope.pop("raw")
                    raise
                return
        finally:
            scope["lock"].release()

    raw, wrapped = _open(path, database_url)
    try:
        with _transaction(raw, wrapped) as db:
            yield db
    finally:
        raw.close()
