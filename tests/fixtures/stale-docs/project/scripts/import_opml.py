#!/usr/bin/env python3
"""Subscribe to every feed listed in an OPML file."""

import argparse
import xml.etree.ElementTree as ET

from feedsync import config, store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("opml", help="OPML file exported from another reader")
    parser.add_argument("--config", help="path to the TOML settings file")
    parser.add_argument("--dry-run", action="store_true", help="only print the feeds")
    args = parser.parse_args()

    connection = None
    if not args.dry_run:
        connection = store.connect(config.load(args.config)["database"])
    for outline in ET.parse(args.opml).iter("outline"):
        url = outline.get("xmlUrl")
        if not url:
            continue
        print(url)
        if connection:
            store.add_feed(connection, url, outline.get("title"))


if __name__ == "__main__":
    main()
