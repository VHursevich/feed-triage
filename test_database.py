from inbox.archive import archive
import unittest, sqlite3, tempfile
from pathlib import Path


class Guard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name) / "db with ? mark.sqlite"

    def test_foreign_database(self):
        other = sqlite3.connect(self.p)
        other.execute("CREATE TABLE unrelated(n)")
        other.close()
        before = self.p.read_bytes()
        for readonly in (True, False):
            with self.assertRaises(ValueError):
                with archive(self.p, readonly=readonly):
                    pass
            self.assertEqual(self.p.read_bytes(), before)

    def test_reader(self):
        with archive(self.p):
            pass
        with archive(self.p, readonly=True) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("CREATE TABLE unexpected(n)")

    def test_reader_never_creates(self):
        with self.assertRaises(sqlite3.OperationalError):
            with archive(self.p, readonly=True):
                pass
        self.assertFalse(self.p.exists())

    def test_failed_initial_import(self):
        with self.assertRaises(ValueError):
            with archive(self.p):
                raise ValueError("input error")
        check = sqlite3.connect(self.p)
        self.assertEqual(
            check.execute("SELECT count(*) FROM sqlite_master").fetchone()[0], 0
        )
        check.close()
