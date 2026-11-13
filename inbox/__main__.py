import argparse, json, sqlite3
from pathlib import Path
from xml.etree.ElementTree import ParseError
from .archive import archive, import_files, decide
from .ranking import pending
from .review import export_review


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Review a collection of local RSS and Atom snapshots"
    )
    p.add_argument("--db", type=Path, default=Path("inbox.sqlite"))
    sub = p.add_subparsers(dest="task", required=True)
    ingest = sub.add_parser("import")
    ingest.add_argument("files", type=Path, nargs="+")
    for name in ("queue", "review"):
        q = sub.add_parser(name)
        q.add_argument("--mode", choices=["best", "uncertain"], default="best")
        q.add_argument("--limit", type=int, default=100)
        q.add_argument("--per-source", type=int)
        if name == "review":
            q.add_argument("output", type=Path)
    sub.add_parser("apply").add_argument("decisions", type=Path)
    sub.add_parser("export")
    sub.add_parser("stats")
    args = p.parse_args(argv)
    try:
        if args.task != "import" and not args.db.is_file():
            raise ValueError("import a feed first")
        with archive(
            args.db,
            readonly=args.task not in ("import", "apply"),
            initialize=args.task == "import",
        ) as db:
            if args.task == "import":
                print(json.dumps(import_files(db, args.files)))
            elif args.task == "stats":
                print(
                    json.dumps(
                        dict(
                            db.execute(
                                "SELECT status,count(*) FROM articles GROUP BY status"
                            )
                        )
                    )
                )
            elif args.task == "apply":
                decisions = json.loads(args.decisions.read_text(encoding="utf-8"))
                if not isinstance(decisions, list):
                    raise ValueError("expected an array")
                for row in decisions:
                    if (
                        not isinstance(row, dict)
                        or not isinstance(row.get("url"), str)
                        or type(row.get("revision")) is not int
                    ):
                        raise ValueError("invalid decision row")
                    decide(db, row["url"], row["revision"], row.get("status"))
                print(f"{len(decisions)} decisions applied")
            elif args.task == "export":
                for row in db.execute(
                    "SELECT url,title,summary,source,lang FROM articles WHERE status='keep' ORDER BY id"
                ):
                    print(json.dumps(dict(row), ensure_ascii=False))
            else:
                rows = list(pending(db, args.mode, args.limit, args.per_source))
                if args.task == "review":
                    if (
                        args.output.suffix.lower() != ".html"
                        or args.output.resolve() == args.db.resolve()
                    ):
                        raise ValueError("choose a separate .html file")
                    export_review(rows, args.output)
                else:
                    for row in rows:
                        print(json.dumps(row, ensure_ascii=False))
    except (ValueError, sqlite3.Error, OSError, ParseError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
