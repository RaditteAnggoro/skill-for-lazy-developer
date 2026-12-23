import csv

from payouts import money
from payouts.db import book, change
from payouts.errors import Conflict


def _rows(lines):
    for row in csv.reader(lines):
        if not row:
            continue
        if len(row) != 3 or not row[0]:
            raise ValueError("not a deposit: {!r}".format(row))
        amount = money.parse(row[2])
        if amount <= 0:
            raise ValueError("not a deposit: {!r}".format(row))
        yield row[0], int(row[1]), amount


def import_file(conn, lines, now):
    added = 0
    with change(conn):
        for bank_ref, wallet_id, amount in _rows(lines):
            known = conn.execute("SELECT wallet_id, amount FROM deposit WHERE bank_ref = ?", (bank_ref,)).fetchone()
            if known is not None:
                if known != (wallet_id, amount):
                    raise Conflict(bank_ref)
                continue
            if conn.execute("SELECT 1 FROM wallet WHERE id = ?", (wallet_id,)).fetchone() is None:
                raise ValueError("no wallet {}".format(wallet_id))
            conn.execute("INSERT INTO deposit (bank_ref, wallet_id, amount) VALUES (?, ?, ?)", (bank_ref, wallet_id, amount))
            book(conn, "deposit:{}".format(bank_ref), wallet_id, now, {"wallet": amount, "bank": -amount})
            added += 1
    return added
