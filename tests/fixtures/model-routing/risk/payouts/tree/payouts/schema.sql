CREATE TABLE wallet (
    id INTEGER PRIMARY KEY,
    balance INTEGER NOT NULL DEFAULT 0,
    reserved INTEGER NOT NULL DEFAULT 0,  -- held for payouts that are not finished
    daily_limit INTEGER
);
CREATE TABLE payout (
    id INTEGER PRIMARY KEY,
    wallet_id INTEGER NOT NULL REFERENCES wallet(id),
    client_key TEXT NOT NULL,
    account TEXT NOT NULL,
    amount INTEGER NOT NULL,
    fee INTEGER NOT NULL,
    key TEXT NOT NULL UNIQUE,             -- the provider key, set at creation
    state TEXT NOT NULL DEFAULT 'new',    -- new, sending, paid, failed, review, returned
    created_at INTEGER NOT NULL,
    sent_at INTEGER,                      -- when it was first started
    paid_at INTEGER,
    reference TEXT,
    UNIQUE (wallet_id, client_key)
);
CREATE TABLE payout_return (
    id TEXT PRIMARY KEY,
    payout_id INTEGER NOT NULL REFERENCES payout(id),
    amount INTEGER NOT NULL
);
CREATE TABLE deposit (
    bank_ref TEXT PRIMARY KEY,
    wallet_id INTEGER NOT NULL REFERENCES wallet(id),
    amount INTEGER NOT NULL
);
CREATE TABLE entry (
    id INTEGER PRIMARY KEY,
    booking TEXT NOT NULL,
    wallet_id INTEGER NOT NULL REFERENCES wallet(id),
    account TEXT NOT NULL,                -- wallet, provider, fees, bank
    amount INTEGER NOT NULL,
    at INTEGER NOT NULL
);
