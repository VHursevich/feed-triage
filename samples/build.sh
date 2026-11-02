#!/bin/sh
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 -m inbox --db "$tmp/news" import samples/coast.rss samples/posts.atom
python3 -m inbox --db "$tmp/news" apply samples/seed.json
python3 -m inbox --db "$tmp/news" review docs/index.html
