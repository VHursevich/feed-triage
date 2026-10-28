"""Parse local feed snapshots without opening their external links."""

import re
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from xml.etree import ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
import unicodedata


@dataclass(frozen=True)
class Article:
    url: str
    title: str
    summary: str
    source: str
    language: str


class Plain(HTMLParser):
    def __init__(self):
        super().__init__()
        self.strings = []

    def handle_data(self, value):
        self.strings.append(value)


def plain(raw):
    parser = Plain()
    parser.feed(raw)
    parser.close()
    return " ".join(" ".join(parser.strings).split())


def canonical(url):
    p = urlsplit(url.strip())
    if (
        p.scheme not in {"http", "https"}
        or not p.hostname
        or p.username is not None
        or any(x.isspace() for x in p.netloc)
    ):
        raise ValueError("expected an absolute HTTP article URL")
    host = p.hostname.lower()
    if ":" in host:
        host = "[" + host + "]"
    if p.port is not None and (p.scheme, p.port) not in [("http", 80), ("https", 443)]:
        host += ":" + str(p.port)
    params = [
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in ("gclid", "fbclid")
    ]
    return urlunsplit((p.scheme, host, p.path or "/", urlencode(params), ""))


def local(tag):
    return tag.rsplit("}", 1)[-1]


def child(node, *names):
    for name in names:
        for elem in node:
            if local(elem.tag) == name:
                return " ".join(elem.itertext()).strip()
    return ""


def parse_feed(file):
    path = Path(file)
    with path.open("rb") as stream:
        data = stream.read(4_000_001)
    if len(data) > 4_000_000:
        raise ValueError("feed exceeds 4 MB")
    text = data.decode("utf-8-sig")
    if re.search(r"<!DOCTYPE|<!ENTITY", text, re.I):
        raise ValueError("DTD declarations are unsupported")
    root = ET.fromstring(text)
    if local(root.tag) not in ("rss", "feed", "RDF"):
        raise ValueError("unknown feed format")
    channel = next((x for x in root if local(x.tag) == "channel"), root)
    source = child(channel, "title") or path.stem
    langkey = "{http://www.w3.org/XML/1998/namespace}lang"
    language = child(channel, "language") or root.get(langkey, "und")
    for n, entry in enumerate(
        (e for e in root.iter() if local(e.tag) in ("entry", "item")), 1
    ):
        title = child(entry, "title")
        link = next(
            (
                x.get("href")
                for x in entry
                if local(x.tag) == "link"
                and x.get("rel", "alternate") == "alternate"
                and x.get("href")
            ),
            None,
        )
        if not title:
            raise ValueError(f"{path.name} item {n} has no title")
        url = canonical(link or child(entry, "link", "guid"))
        summary = plain(child(entry, "summary", "description", "content", "encoded"))
        yield Article(
            url,
            " ".join(title.split()),
            summary,
            source,
            entry.get(langkey, language).lower().split("-")[0],
        )


def words(s):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", s).casefold())
