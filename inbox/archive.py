from pathlib import Path
from contextlib import contextmanager
import sqlite3
from .feed import parse_feed, words

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles(
 id INTEGER PRIMARY KEY, url TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
 summary TEXT NOT NULL, source TEXT NOT NULL, lang TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','keep','skip')),
 revision INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS aliases(
 url TEXT PRIMARY KEY,article INTEGER REFERENCES articles(id),source TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS copies ON aliases(article);
CREATE INDEX IF NOT EXISTS by_status ON articles(status);
"""


def fingerprint(db):
    # Compare only application objects. SQLite may maintain its own statistics.
    return [
        tuple(row)
        for row in db.execute(
            "SELECT type,name,sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*' ORDER BY type,name"
        )
    ]


@contextmanager
def archive(path, *, readonly=False, initialize=True):
    mode = "ro" if readonly else ("rwc" if initialize else "rw")
    memory = str(path) == ":memory:"
    url = ":memory:" if memory else Path(path).resolve().as_uri() + "?mode=" + mode
    db = sqlite3.connect(url, uri=not memory)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        if readonly:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
        schema = SCHEMA
        existing = fingerprint(db)
        if not existing and not readonly and initialize:
            # The bundled schema has simple DDL, with no compound triggers.
            # Execute each statement inside the same transaction as the import.
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
        else:
            reference = sqlite3.connect(":memory:")
            try:
                reference.executescript(schema)
                if existing != fingerprint(reference):
                    raise ValueError("not a supported feed archive")
            finally:
                reference.close()
        yield db
        db.commit()
    finally:
        db.close()


def import_files(db, files, overlap=0.82):
    if not 0 < overlap <= 1:
        raise ValueError("invalid overlap")
    totals = dict(added=0, unchanged=0, revised=0, syndicated=0)
    # An inverted list avoids comparing titles with no shared words.
    by_term = {}
    heads = {}

    def insert(i, lang, title):
        terms = set(words(title))
        heads[i] = terms
        for term in terms:
            by_term.setdefault((lang, term), set()).add(i)

    for row in db.execute("SELECT id,lang,title FROM articles"):
        insert(*row)
    for file in files:
        for a in parse_feed(file):
            old = db.execute("SELECT * FROM articles WHERE url=?", (a.url,)).fetchone()
            if old:
                if (old["title"], old["summary"], old["lang"]) == (
                    a.title,
                    a.summary,
                    a.language,
                ):
                    totals["unchanged"] += 1
                    continue
                for t in heads[old["id"]]:
                    by_term[old["lang"], t].discard(old["id"])
                db.execute(
                    "UPDATE articles SET title=?,summary=?,source=?,lang=?,revision=revision+1,status='pending' WHERE url=?",
                    (a.title, a.summary, a.source, a.language, a.url),
                )
                insert(old["id"], a.language, a.title)
                totals["revised"] += 1
                continue
            if db.execute("SELECT 1 FROM aliases WHERE url=?", (a.url,)).fetchone():
                totals["unchanged"] += 1
                continue
            terms = set(words(a.title))
            candidates = set()
            if len(terms) >= 5:
                for term in terms:
                    candidates.update(by_term.get((a.language, term), ()))
            best, i = max(
                (
                    (len(terms & heads[i]) / len(terms | heads[i]), -i)
                    for i in candidates
                ),
                default=(0, 0),
            )
            if best >= overlap:
                db.execute("INSERT INTO aliases VALUES(?,?,?)", (a.url, -i, a.source))
                totals["syndicated"] += 1
            else:
                row = db.execute(
                    "INSERT INTO articles(url,title,summary,source,lang) VALUES(?,?,?,?,?)",
                    (a.url, a.title, a.summary, a.source, a.language),
                )
                insert(row.lastrowid, a.language, a.title)
                totals["added"] += 1
    return totals


def decide(db, url, revision, status):
    if status not in ("keep", "skip", "pending"):
        raise ValueError("invalid decision")
    if (
        db.execute(
            "UPDATE articles SET status=? WHERE url=? AND revision=?",
            (status, url, revision),
        ).rowcount
        != 1
    ):
        raise ValueError("unknown URL or stale revision")
