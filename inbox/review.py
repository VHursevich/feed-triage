import json
from pathlib import Path


def export_review(rows, output):
    markup = Path(__file__).with_name("reader.html").read_text(encoding="utf-8")
    bundle = json.dumps(rows, ensure_ascii=False).replace("<", r"\u003c")
    output.write_text(markup.replace("{{records}}", bundle), encoding="utf-8")
