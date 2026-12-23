from payouts.db import book as book_entries
from payouts.db import change
from payouts.errors import Conflict


def book(conn, return_id, payout_id, amount, now):
    if type(amount) is not int or amount <= 0:
        raise ValueError("the amount must be a positive int")
    with change(conn):
        known = conn.execute("SELECT payout_id, amount FROM payout_return WHERE id = ?", (return_id,)).fetchone()
        if known is not None:
            if known != (payout_id, amount):
                raise Conflict(return_id)
            return
        payout = conn.execute("SELECT wallet_id, amount, fee FROM payout WHERE id = ? AND state = 'paid'", (payout_id,)).fetchone()
        if payout is None:
            raise ValueError("payout {} is not paid".format(payout_id))
        wallet_id, paid, fee = payout
        before = conn.execute("SELECT coalesce(sum(amount), 0) FROM payout_return WHERE payout_id = ?", (payout_id,)).fetchone()[0]
        if before + amount > paid:
            raise ValueError("more than payout {} paid".format(payout_id))
        complete = before + amount == paid
        conn.execute("INSERT INTO payout_return (id, payout_id, amount) VALUES (?, ?, ?)", (return_id, payout_id, amount))
        given_back = fee if complete else 0
        if complete:
            conn.execute("UPDATE payout SET state = 'returned' WHERE id = ?", (payout_id,))
        book_entries(conn, "return:{}".format(return_id), wallet_id, now,
                     {"provider": -amount, "wallet": amount + given_back, "fees": -given_back})
