# feedsync

feedsync is a small command line tool that fetches RSS feeds, stores new entries in
SQLite, and writes a digest you can read over coffee. It has no runtime dependencies
and needs Python 3.11 or newer.

## Install

```sh
git clone https://github.com/example/feedsync.git
cd feedsync
make install
```

## Quick start

```sh
feedsync init
feedsync add https://example.com/feed.xml --name "Example Blog"
feedsync fetch
feedsync digest --since 24
```

The last command prints the path of the file it wrote. For example, a run on the
first of March creates this file:

```
digests/2024-03-01.md
```

## Commands

The command line has four sub-commands, each described in the
[usage guide](docs/usage.md). To run it unattended, see
[scheduling](docs/usage.md#running-on-a-schedule).

## Configuration

Settings live in `feedsync.toml`, which `feedsync init` creates. A commented sample
is in [config/example.toml](config/example.toml), and every key is listed in the
[configuration reference](docs/configuration.md).

## Development

Run `make test` for the test suite and `make check` for lint. More detail is in the
[development notes](docs/development.md) and [CONTRIBUTING.md](CONTRIBUTING.md).
Release notes are kept in the [changelog](CHANGELOG.md).

Feeds are parsed as [RSS 2.0](https://www.rssboard.org/rss-specification). Atom is
not supported.
