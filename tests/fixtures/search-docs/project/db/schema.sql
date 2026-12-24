-- Core tables. Dates are stored as ISO-8601 text, money as decimal text.
CREATE TABLE patron (
    id          INTEGER PRIMARY KEY,
    email       TEXT NOT NULL UNIQUE,
    tier        TEXT NOT NULL,
    guardian_id INTEGER REFERENCES patron(id),
    valid_until TEXT NOT NULL,
    status      TEXT NOT NULL
);

CREATE TABLE copy (
    id         INTEGER PRIMARY KEY,
    title_id   INTEGER NOT NULL,
    format     TEXT NOT NULL,
    list_price TEXT NOT NULL,
    status     TEXT NOT NULL
);

CREATE TABLE circulation_record (
    id         INTEGER PRIMARY KEY,
    patron_id  INTEGER NOT NULL REFERENCES patron(id),
    copy_id    INTEGER NOT NULL REFERENCES copy(id),
    opened_on  TEXT NOT NULL,
    due_on     TEXT NOT NULL,
    extensions INTEGER NOT NULL DEFAULT 0,
    status     TEXT NOT NULL
);

CREATE TABLE queue_entry (
    id         INTEGER PRIMARY KEY,
    patron_id  INTEGER NOT NULL REFERENCES patron(id),
    title_id   INTEGER NOT NULL,
    created_on TEXT NOT NULL,
    ready_on   TEXT,
    status     TEXT NOT NULL
);

CREATE TABLE ledger_entry (
    id        INTEGER PRIMARY KEY,
    patron_id INTEGER NOT NULL REFERENCES patron(id),
    record_id INTEGER REFERENCES circulation_record(id),
    kind      TEXT NOT NULL,
    amount    TEXT NOT NULL,
    status    TEXT NOT NULL
);
