# Configuration

feedsync reads built-in defaults first, then the TOML file, then
[environment variables](#environment-variables). The loader is
[config.py](../feedsync/config.py).

## Settings file

The default file is `feedsync.toml` in the current directory. Point somewhere else
with `--config`. To start from the sample, copy `config/default.toml` and edit it.

| Key | Default | Meaning |
| --- | --- | --- |
| `timeout` | `30` | Seconds to wait for each request |
| `workers` | `4` | Feeds downloaded in parallel |
| `max_items` | `20` | Most entries in one digest |
| `output_dir` | `"digests"` | Where digest files are written |
| `database` | `"feedsync.db"` | SQLite file with feeds and entries |
| `user_agent` | `"feedsync/0.4"` | Header sent with each request |

An unknown key is an error, so typos do not pass silently.

## Environment overrides

| Variable | Overrides |
| --- | --- |
| `FEEDSYNC_CONFIG` | Path of the settings file, when `--config` is not given |
| `FEEDSYNC_TIMEOUT` | `timeout` |
| `FEEDSYNC_DATABASE` | `database` |

## Storage

The database is created on first use. It has two tables, `feeds` and `entries`;
the schema is in [store.py](../feedsync/store.py). See
[pruning](usage.md#pruning-old-entries) to keep it small.
