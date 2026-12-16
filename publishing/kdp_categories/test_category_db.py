"""REM02 database lifecycle, rollback and file protection tests."""
import copy
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import category_db as db


class CategoryDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = self.root / "test.sqlite3"
        self.data = db.load()

    def build(self):
        with redirect_stdout(StringIO()):
            db.build(self.data, self.target)

    def test_default_path_is_module_relative(self):
        self.assertEqual(db.DEFAULT_DB, db.ROOT / "categories.sqlite3")
        self.assertTrue(db.DEFAULT_DB.is_absolute())

    def test_build_search_and_release(self):
        self.build()
        self.assertEqual(len(db.search(self.target, "")), len(self.data["categories"]))
        self.assertTrue(db.search(self.target, "transportation"))
        self.assertEqual(db.search(self.target, "", fmt="paperback"), [])
        # Immediate rename/delete also detects lingering Windows file locks.
        renamed = self.target.with_suffix(".db")
        self.target.rename(renamed)
        renamed.unlink()

    def test_rebuild_and_application_marker(self):
        self.build()
        self.build()
        with closing(sqlite3.connect(self.target)) as conn:
            self.assertEqual(conn.execute("PRAGMA application_id").fetchone()[0], db.APPLICATION_ID)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0], len(self.data["categories"]))

    def test_legacy_schema_accepted(self):
        with closing(sqlite3.connect(self.target)) as conn:
            with conn:
                conn.execute(db.SCHEMA)
        self.build()
        self.assertTrue(db.search(self.target, "transportation"))

    def test_unrelated_file_not_overwritten(self):
        original = b"not a database"
        self.target.write_bytes(original)
        with self.assertRaises(sqlite3.Error):
            self.build()
        self.assertEqual(self.target.read_bytes(), original)

    def test_unrelated_database_not_overwritten(self):
        with closing(sqlite3.connect(self.target)) as conn:
            with conn:
                conn.execute("CREATE TABLE private_data (value TEXT)")
                conn.execute("INSERT INTO private_data VALUES ('keep')")
        original = self.target.read_bytes()
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(self.target.read_bytes(), original)

    def test_extra_table_rejected(self):
        self.build()
        with closing(sqlite3.connect(self.target)) as conn:
            with conn:
                conn.execute("CREATE TABLE sqliteX_extra (value TEXT)")
        original = self.target.read_bytes()
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(self.target.read_bytes(), original)

    def test_invalid_data_leaves_existing_db_untouched(self):
        self.build()
        original = self.target.read_bytes()
        data = copy.deepcopy(self.data)
        data["categories"][0]["note"] = None
        with self.assertRaises(ValueError):
            db.build(data, self.target)
        self.assertEqual(self.target.read_bytes(), original)

    def test_missing_database_not_created_by_search(self):
        with self.assertRaises(ValueError):
            db.search(self.target, "anything")
        self.assertFalse(self.target.exists())

    def test_disallowed_output_and_directory(self):
        protected = self.root / "categories.json"
        protected.write_text("keep", encoding="utf-8")
        with self.assertRaises(ValueError):
            db.build(self.data, protected)
        self.assertEqual(protected.read_text(encoding="utf-8"), "keep")
        self.target.mkdir()
        with self.assertRaises(ValueError):
            self.build()

    def test_connections_explicitly_closed(self):
        real_connect = sqlite3.connect
        connections = []
        def connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            connections.append(conn)
            return conn
        with patch.object(db.sqlite3, "connect", side_effect=connect):
            self.build()
            db.search(self.target, "transportation")
        self.assertEqual(len(connections), 2)
        for conn in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
