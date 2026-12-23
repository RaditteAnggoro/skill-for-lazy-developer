from payouts.db import book, change
from payouts.gateway import Declined, Timeout

REMEMBERED = 24 * 60 * 60  # the provider may forget a key this long after sent_at


def _start(conn, payout_id, now):
    """Return the send arguments, None without enough money, or False when the payout is no longer new."""
    with change(conn):
        row = conn.execute("SELECT wallet_id, key, account, amount, fee FROM payout WHERE id = ? AND state = 'new'", (payout_id,)).fetchone()
        if row is None:
            return False
        wallet_id, key, account, amount, fee = row
        balance, reserved = conn.execute("SELECT balance, reserved FROM wallet WHERE id = ?", (wallet_id,)).fetchone()
        if balance - reserved < amount + fee:
            return None
        conn.execute("UPDATE payout SET state = 'sending', sent_at = ? WHERE id = ?", (now, payout_id))
        conn.execute("UPDATE wallet SET reserved = reserved + ? WHERE id = ?", (amount + fee, wallet_id))
        return key, account, amount


def _finish(conn, payout_id, now, reference, expected="sending"):
    """Move a payout from `expected` to paid, or to failed without a reference. Return False if it has moved on."""
    with change(conn):
        row = conn.execute("SELECT wallet_id, amount, fee FROM payout WHERE id = ? AND state = ?", (payout_id, expected)).fetchone()
        if row is None:
            return False
        wallet_id, amount, fee = row
        conn.execute("UPDATE wallet SET reserved = reserved - ? WHERE id = ?", (amount + fee, wallet_id))
        if reference is None:
            conn.execute("UPDATE payout SET state = 'failed' WHERE id = ?", (payout_id,))
        else:
            conn.execute("UPDATE payout SET state = 'paid', paid_at = ?, reference = ? WHERE id = ?", (now, reference, payout_id))
            book(conn, "payout:{}".format(payout_id), wallet_id, now, {"wallet": -(amount + fee), "provider": amount, "fees": fee})
        return True


def _send(conn, gateway, now, payout_id, key, account, amount):
    try:
        reference = gateway.send(key, account, amount)
    except Declined:
        reference = None
    except Timeout:
        return
    _finish(conn, payout_id, now, reference)


def _settle(conn, gateway, now, payout_id, key, account, amount, sent_at):
    try:
        known = gateway.lookup(key)
    except Timeout:
        return
    if known is None:
        if now - sent_at < REMEMBERED:
            _send(conn, gateway, now, payout_id, key, account, amount)
        else:
            with change(conn):
                conn.execute("UPDATE payout SET state = 'review' WHERE id = ? AND state = 'sending'", (payout_id,))
    elif known["status"] == "paid":
        _finish(conn, payout_id, now, known["reference"])
    elif known["status"] == "declined":
        _finish(conn, payout_id, now, None)


def run(conn, gateway, now):
    for row in conn.execute("SELECT id, key, account, amount, sent_at FROM payout WHERE state = 'sending' ORDER BY id").fetchall():
        _settle(conn, gateway, now, *row)
    waiting = set()
    for payout_id, wallet_id in conn.execute("SELECT id, wallet_id FROM payout WHERE state = 'new' ORDER BY id").fetchall():
        if wallet_id in waiting:
            continue
        started = _start(conn, payout_id, now)
        if started is None:
            waiting.add(wallet_id)
        elif started:
            _send(conn, gateway, now, payout_id, *started)


def resolve(conn, payout_id, now, reference=None):
    if not _finish(conn, payout_id, now, reference, expected="review"):
        raise ValueError("payout {} is not in review".format(payout_id))
