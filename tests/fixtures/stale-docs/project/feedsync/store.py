"""SQLite storage for subscriptions and entries."""

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS feeds (
    url TEXT PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
    link TEXT PRIMARY KEY,
    feed_url TEXT NOT NULL REFERENCES feeds(url),
    title TEXT NOT NULL,
    published INTEGER NOT NULL
);
"""


def connect(path):
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    return connection


def add_feed(connection, url, name=None):
    with connection:
        connection.execute(
            "INSERT OR REPLACE INTO feeds (url, name) VALUES (?, ?)", (url, name or url)
        )


def list_feeds(connection):
    return connection.execute("SELECT url, name FROM feeds ORDER BY name").fetchall()


def save_entries(connection, feed_url, entries):
    """Insert entries, skipping links already stored. Return how many were new."""
    before = connection.total_changes
    with connection:
        connection.executemany(
            "INSERT OR IGNORE INTO entries VALUES (?, ?, ?, ?)",
            [(e["link"], feed_url, e["title"], e["published"]) for e in entries],
        )
    return connection.total_changes - before


def recent_entries(connection, since, limit):
    rows = connection.execute(
        "SELECT feeds.name, entries.title, entries.link, entries.published "
        "FROM entries JOIN feeds ON feeds.url = entries.feed_url "
        "WHERE entries.published >= ? ORDER BY entries.published DESC LIMIT ?",
        (since, limit),
    ).fetchall()
    keys = ("feed", "title", "link", "published")
    return [dict(zip(keys, row)) for row in rows]
