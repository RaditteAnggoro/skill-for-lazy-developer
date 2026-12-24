# Usage

Back to the [README](../README.md).

Global options go before the sub-command: `--config` picks the settings file and
`--verbose` turns on debug logging.

## init

Writes `feedsync.toml` in the current directory. It refuses to overwrite an existing
file unless you pass `--force`.

```sh
feedsync --config work.toml init --force
```

## add

Subscribes to one feed. Use `--name` to set the label shown in digests.

```sh
feedsync add https://example.com/feed.xml --name "Example Blog"
```

If a feed does not show up, check that the server answers:

```sh
curl -I https://example.com/feed.xml
```

## fetch

Downloads every subscribed feed. A feed that fails is logged and skipped, so one
broken server does not stop the run. `--timeout` overrides the request timeout.

```sh
feedsync fetch --parallel 8 --timeout 20
```

## digest

Writes the entries from the last 24 hours; change the window with `--max-age`.
The digest supports two output formats, chosen with `--format`. Markdown is the
default. The rendering code is in [digest.py](../feedsync/digest.py).

```sh
feedsync digest --format html --max-age 48
feedsync digest --output today.md
```

## list

Shows the subscribed feeds. Add `--json` for machine-readable output.

## Importing subscriptions

The [OPML importer](../scripts/opml_import.py) subscribes to every feed in an export
from another reader. Preview first with `--dry-run`:

```sh
python scripts/import_opml.py path/to/feeds.opml --dry-run
python scripts/import_opml.py path/to/feeds.opml
```

## Scheduling

A crontab line that fetches hourly and writes a digest each morning:

```
0 * * * * cd ~/feeds && feedsync fetch
0 7 * * * cd ~/feeds && feedsync digest
```

## Pruning old entries

`scripts/prune_cache.sh` deletes entries older than 30 days. Pass a number to change
the age. It needs the `sqlite3` command.
