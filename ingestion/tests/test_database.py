import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ingestion_service import database
from ingestion_service.database import connect, request_scope


class RequestScopeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "db.sqlite3"
        with connect(self.path) as db:
            db.execute("CREATE TABLE item (name TEXT)")

    def tearDown(self):
        self.directory.cleanup()

    def test_one_connection_per_request_with_separate_transactions(self):
        opened = []
        real = sqlite3.connect
        with patch.object(database.sqlite3, "connect", lambda *a, **k: opened.append(1) or real(*a, **k)):
            with request_scope():
                with connect(self.path) as db:
                    db.execute("INSERT INTO item VALUES ('kept')")
                with self.assertRaises(RuntimeError), connect(self.path) as db:
                    db.execute("INSERT INTO item VALUES ('rolled back')")
                    raise RuntimeError
                with connect(self.path) as outer:
                    with connect(self.path) as inner:  # nested blocks still get their own connection
                        self.assertIsNot(inner, outer)
            self.assertEqual(len(opened), 2)
            with connect(self.path) as db:
                names = [row["name"] for row in db.execute("SELECT name FROM item")]
        self.assertEqual(names, ["kept"])


if __name__ == "__main__":
    unittest.main()
