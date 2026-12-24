# Contributing

Thanks for helping out. Small, focused pull requests are easiest to review.

## Before you start

You need Python 3.9 or newer. Follow the
[setup steps](docs/development.md#setup), then create a branch:

```sh
git checkout -b fix/short-description
```

## Making changes

- Format with `make format` and check with `make lint`.
- Add a test under `tests/` for any change in behaviour.
- New settings belong in `feedsync/config.py`, `config/example.toml`, and the
  [configuration reference](docs/configuration.md#settings-file).
- New sub-commands go in [cli.py](feedsync/cli.py) and the
  [usage guide](docs/usage.md).

## Documentation changes

Run `npm run docs:lint` before you push, then `npm run docs:build` to confirm the
pages render.

## Opening the pull request

Run `make test` one last time and describe what you changed and why. We follow the
[Contributor Covenant](https://www.contributor-covenant.org/).
