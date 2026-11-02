import json
from pathlib import Path
import tempfile
import unittest
from inbox.feed import parse_feed, canonical, words, plain
from inbox.archive import archive, import_files, decide
from inbox.ranking import pending, Reviewer
from inbox.review import export_review

FILES = [Path("samples/coast.rss"), Path("samples/posts.atom")]


class Parser(unittest.TestCase):
    def test_locale(self):
        self.assertEqual(list(parse_feed(FILES[1]))[1].language, "ru")
        self.assertEqual(words("Crème, Ёлка!"), ["crème", "ёлка"])

    def test_ignore_tracking_keep_app_params(self):
        self.assertEqual(
            canonical("https://SITE.example:443/a?utm_a=1&x=3&x=4#b"),
            "https://site.example/a?x=3&x=4",
        )
        for bad in [
            "ftp://host",
            "file:///tmp",
            "https://user@domain",
            "article",
            "",
            "http://example:wrong/",
        ]:
            with self.assertRaises(ValueError):
                canonical(bad)

    def test_summary(self):
        self.assertEqual(plain("A<br> B <b>C</b> &amp; D"), "A B C & D")

    def test_no_dtd(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "rss"
            f.write_text("<!DOCTYPE rss><rss/>")
            with self.assertRaises(ValueError):
                list(parse_feed(f))

    def test_html_safe(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "news.html"
            export_review([dict(title="</script><img src=x>")], f)
            self.assertNotIn("</script><img", f.read_text())
            self.assertIn(r"\u003c/script", f.read_text())


class Collection(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.p = Path(self.t.name) / "test.db"
        with archive(self.p) as db:
            self.stats = import_files(db, FILES)

    def test_syndication(self):
        self.assertEqual((self.stats["added"], self.stats["syndicated"]), (11, 1))
        with archive(self.p) as db:
            self.assertEqual(import_files(db, FILES)["unchanged"], 12)
            self.assertEqual(sum(r["copies"] for r in pending(db)), 1)

    def test_cold_start(self):
        with archive(self.p) as db:
            self.assertEqual(len(list(pending(db, per_source=2))), 4)
            self.assertTrue(all(r["score"] == 0.5 for r in pending(db)))

    def test_revisions(self):
        with archive(self.p) as db:
            row = next(pending(db))
            decide(db, row["url"], 1, "keep")
            other = Path(self.t.name) / "other"
            other.write_text(FILES[0].read_text().replace("microphone", "boat"))
            self.assertEqual(import_files(db, [other])["revised"], 1)
            self.assertEqual(next(pending(db))["revision"], 2)
            with self.assertRaises(ValueError):
                decide(db, row["url"], 1, "skip")

    def test_rollback(self):
        with self.assertRaises(ValueError):
            with archive(self.p) as db:
                row = next(pending(db))
                decide(db, row["url"], 1, "keep")
                decide(db, "bad", 0, "skip")
        with archive(self.p) as db:
            self.assertEqual(len(list(pending(db))), 11)

    def test_learn_preferences(self):
        with archive(self.p) as db:
            for row in json.loads(Path("samples/seed.json").read_text()):
                decide(db, **row)
            ranked = list(pending(db))
            self.assertGreater(ranked[0]["score"], 0.5)
            self.assertIn("market", ranked[-1]["title"])
            self.assertAlmostEqual(next(pending(db, "uncertain"))["score"], 0.5)

    def test_reviewer(self):
        sample = lambda s: dict(title=s, summary="")
        model = Reviewer(
            [dict(sample(w), status=c) for w, c in (("рыба", "keep"), ("зонт", "skip"))]
        )
        self.assertGreater(
            model.score(sample("рыба"))[0], model.score(sample("зонт"))[0]
        )
