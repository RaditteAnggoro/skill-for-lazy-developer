# Development

## Setup

```sh
make install
```

This runs `pip install -e ".[dev]"`, which also installs ruff.

## Layout

| Path | Contents |
| --- | --- |
| `feedsync/cli.py` | Argument parsing and sub-commands |
| `feedsync/fetch.py` | Download and RSS parsing |
| `feedsync/render.py` | Digest output |
| `feedsync/store.py` | SQLite storage |
| `scripts/` | Two helper scripts |

## Tests and lint

```sh
make test
make lint
```

Ruff can fix many findings itself:

```sh
ruff check --fix feedsync
```

The tests are [test_digest.py](../tests/test_digest.py) and
[test_store.py](../tests/test_store.py). CI runs on Python 3.11 and 3.12; see
[the workflow](../.github/workflows/ci.yml).

## Documentation site

The site is built from the files in `docs/`. It needs Node.

```sh
npm run docs:serve
npm run docs:build
npm run docs:preview
```

`make docs` is a shortcut for the build step. Output goes to `site/out/`.

## Building a release

Bump `version` in `pyproject.toml`, then run `make dist` to build the archives.
Remove generated files afterwards with `make clean`.
