"""A small, interpretable multinomial classifier with explicit cold start."""

from collections import Counter
import math
from .feed import words

FILLERS = set(
    "the this that and for its from with you your his her are was had has have they how why can our what under two over into out del los las una con por que para как так это его для или при что был".split()
)


def features(article):
    tokens = words(article["title"]) * 2 + words(article["summary"])
    return Counter(t for t in tokens if len(t) > 2 and t not in FILLERS)


class Reviewer:
    def __init__(self, rows):
        self.counts = {k: Counter() for k in ("keep", "skip")}
        self.sizes = Counter()
        for row in rows:
            status = row["status"]
            if status in self.counts:
                self.sizes[status] += 1
                self.counts[status].update(features(row))
        self.vocabulary = set(self.counts["keep"]) | set(self.counts["skip"])
        self.total = {
            k: sum(v.values()) + len(self.vocabulary) for k, v in self.counts.items()
        }

    def score(self, row):
        if not all(self.sizes[k] for k in self.counts) or not self.vocabulary:
            return 0.5, []
        evidence = {}
        for word, n in features(row).items():
            if word not in self.vocabulary:
                continue

            def weight(label):
                return math.log((self.counts[label][word] + 1) / self.total[label])

            evidence[word] = min(3, n) * (weight("keep") - weight("skip"))
        logit = math.log((self.sizes["keep"] + 1) / (self.sizes["skip"] + 1)) + sum(
            evidence.values()
        )
        value = 1 / (1 + math.exp(-max(-40, min(40, logit))))
        return value, sorted(evidence, key=lambda k: (-abs(evidence[k]), k))[:4]


def pending(db, mode="best", limit=100, per_source=None):
    if limit < 1 or (per_source is not None and per_source < 1):
        raise ValueError("limits must be positive")
    model = Reviewer(db.execute("SELECT * FROM articles WHERE status!='pending'"))
    pool = []
    for item in db.execute(
        "SELECT a.*,(SELECT count(*) FROM aliases WHERE article=a.id) copies FROM articles a WHERE status='pending'"
    ):
        score, why = model.score(item)
        pool.append(dict(item, score=round(score, 5), terms=why))

    def priority(row):
        return (
            abs(row["score"] - 0.5) if mode == "uncertain" else -row["score"],
            row["id"],
        )

    used = Counter()
    for row in sorted(pool, key=priority):
        if per_source and used[row["source"]] >= per_source:
            continue
        used[row["source"]] += 1
        yield row
        limit -= 1
        if not limit:
            break
