import uuid

from payouts import clock, fees
from payouts.db import change
from payouts.errors import Conflict, LimitExceeded


def _spent_today(conn, wallet_id, now):
    start = clock.day_start(now)
    return conn.execute("SELECT coalesce(sum(amount), 0) FROM payout WHERE wallet_id = ? AND state <> 'failed' "
                        "AND created_at >= ? AND created_at < ?", (wallet_id, start, start + clock.DAY)).fetchone()[0]


def create(conn, wallet_id, client_key, account, amount, now):
    if type(amount) is not int or amount <= 0:
        raise ValueError("the amount must be a positive int")
    with change(conn):
        wallet = conn.execute("SELECT daily_limit FROM wallet WHERE id = ?", (wallet_id,)).fetchone()
        if wallet is None:
            raise LookupError("no wallet {}".format(wallet_id))
        known = conn.execute("SELECT id, account, amount FROM payout WHERE wallet_id = ? AND client_key = ?",
                             (wallet_id, client_key)).fetchone()
        if known is not None:
            if known[1:] != (account, amount):
                raise Conflict(client_key)
            return known[0]
        limit = wallet[0]
        if limit is not None and _spent_today(conn, wallet_id, now) + amount > limit:
            raise LimitExceeded(wallet_id)
        return conn.execute("INSERT INTO payout (wallet_id, client_key, account, amount, fee, key, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (wallet_id, client_key, account, amount, fees.fee_for(conn, wallet_id, amount, now),
                             "p-" + uuid.uuid4().hex, now)).lastrowid
