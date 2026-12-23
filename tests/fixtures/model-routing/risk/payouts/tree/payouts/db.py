from contextlib import contextmanager


@contextmanager
def change(conn):
    """One write transaction; it takes the write lock before the first read."""
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def book(conn, booking, wallet_id, at, amounts):
    """Write one booking and move the wallet balance with it. The caller holds the transaction."""
    if sum(amounts.values()) != 0:
        raise AssertionError("booking {} does not add up".format(booking))
    for account, amount in amounts.items():
        if amount:
            conn.execute("INSERT INTO entry (booking, wallet_id, account, amount, at) VALUES (?, ?, ?, ?, ?)",
                         (booking, wallet_id, account, amount, at))
    conn.execute("UPDATE wallet SET balance = balance + ? WHERE id = ?", (amounts["wallet"], wallet_id))
