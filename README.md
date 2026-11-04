# Feed triage

[Try the reading queue](https://vhursevich.github.io/feed-triage/) with fictional stories in three languages. Pick a few, undo a choice and save the decisions. Everything in the demo runs in the tab.

I wanted to work through a stack of saved feeds on a train. The review file has to work offline, and seeing the same syndicated story four times is a waste of a short ride.

## Review a batch

Python 3.10+ and SQLite. Run from the repository root.

```sh
python3 -m inbox import samples/coast.rss samples/posts.atom
python3 -m inbox apply samples/seed.json
python3 -m inbox review review.html
```

Open review.html. J/K move through the list, Y keeps, N skips and U undoes the last decision. Only the changes you download survive a reload. Move decisions.json next to the database.

```sh
python3 -m inbox apply decisions.json
python3 -m inbox stats
python3 -m inbox export > selected.jsonl
python3 -m inbox review review.html --mode uncertain --per-source 4
```

The example imports twelve entries, merges one reprint and applies two sample decisions. That leaves nine to review. Omit the seed step when starting your own archive. Pass `--db another.sqlite` before the command to keep collections separate. The CLI also accepts `queue` for JSON Lines.

## What changes the order?

* Keep and skip train a multinomial model on title and summary words, with double weight for titles. Until it has examples of both classes every score is 0.5. Word weights use add-one smoothing. The evidence line lists terms with the largest absolute effect, in either direction.
* The default puts the strongest matches first. Uncertain mode starts with scores closest to 0.5. A high score can come from one repeated word. Treat it as a sorting signal, especially in a language with few ratings.
* For exact URL matches, tracking parameters and fragments are ignored. A changed story returns to the queue and invalidates decisions on its older revision. A stale record rolls back the entire import of decisions. On the same revision the last decision wins.
* Across URLs a headline of at least five distinct words needs a same-language Jaccard similarity of 0.82 to count as a reprint. An alias stays attached to its original article. Recurring headlines can merge unrelated stories.

The parser accepts UTF-8 snapshots up to 4 MB each with absolute HTTP(S) article links. It doesn't fetch feeds, images or external entities. The review file contains all visible article text and links. Keep it private for personal subscriptions.

Run `python3 -m unittest -v` for the tests and `sh samples/build.sh` to rebuild the hosted demo.
