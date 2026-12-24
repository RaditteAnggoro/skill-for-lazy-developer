"""Command line entry point."""

import argparse
import json
import logging
import time

from feedsync import config, digest, fetch, store


def build_parser():
    parser = argparse.ArgumentParser(prog="feedsync", description=__doc__)
    parser.add_argument("--config", help="path to the TOML settings file")
    parser.add_argument("--verbose", action="store_true", help="log debug output")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="write a default settings file")
    init.add_argument("--force", action="store_true", help="overwrite an existing file")

    add = commands.add_parser("add", help="subscribe to a feed")
    add.add_argument("url")
    add.add_argument("--name", help="label shown in the digest")

    fetching = commands.add_parser("fetch", help="download new entries")
    fetching.add_argument("--workers", type=int, help="parallel downloads")
    fetching.add_argument("--timeout", type=int, help="seconds per request")

    digesting = commands.add_parser("digest", help="write a digest file")
    digesting.add_argument("--format", choices=sorted(digest.FORMATS), default="markdown")
    digesting.add_argument("--max-age", type=int, default=24, help="hours to include")
    digesting.add_argument("--output", help="write to this file")

    listing = commands.add_parser("list", help="show subscribed feeds")
    listing.add_argument("--json", action="store_true", help="print JSON")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)

    if args.command == "init":
        target = config.write_default(args.config or config.DEFAULT_PATH, args.force)
        print(f"wrote {target}")
        return 0

    settings = config.load(args.config)
    connection = store.connect(settings["database"])

    if args.command == "add":
        store.add_feed(connection, args.url, args.name)
    elif args.command == "list":
        feeds = store.list_feeds(connection)
        if args.json:
            print(json.dumps([{"url": url, "name": name} for url, name in feeds]))
        else:
            for url, name in feeds:
                print(f"{name}\t{url}")
    elif args.command == "fetch":
        urls = [url for url, _ in store.list_feeds(connection)]
        results = fetch.fetch_all(
            urls,
            args.timeout or settings["timeout"],
            settings["user_agent"],
            args.workers or settings["workers"],
        )
        added = sum(store.save_entries(connection, u, e) for u, e in results.items())
        print(f"{added} new entries from {len(results)} of {len(urls)} feeds")
    elif args.command == "digest":
        since = int(time.time()) - args.max_age * 3600
        entries = store.recent_entries(connection, since, settings["max_items"])
        print(digest.write(entries, args.format, settings["output_dir"], args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
