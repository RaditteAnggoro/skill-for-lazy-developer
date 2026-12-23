"""Edits that turn the correct tree into the starting code: (name, file, correct text, broken text)."""

DEFECTS = [
    ("month-in-utc", "payouts/clock.py", '''    local = datetime.fromtimestamp(at, LOCAL)
    return''', '''    local = datetime.fromtimestamp(at, timezone.utc)
    return'''),
    ("negative-below-one", "payouts/money.py", '''    sign, whole, cents = match.groups()
    value = int(whole) * 100 + int(cents)
    return -value if sign else value''', '''    whole = int(match.group(1) + match.group(2))
    cents = int(match.group(3))
    return whole * 100 + (cents if whole >= 0 else -cents)'''),
    ("half-up", "payouts/fees.py", "if rest > 500 or (rest == 500 and cents % 2):", "if rest >= 500:"),
    ("failed-uses-free", "payouts/fees.py", "wallet_id = ? AND state <> 'failed' AND created_at >= ?", "wallet_id = ? AND created_at >= ?"),
    ("retry-hits-limit", "payouts/requests.py", '''        if known is not None:
            if known[1:] != (account, amount):
                raise Conflict(client_key)
            return known[0]
        limit = wallet[0]
        if limit is not None and _spent_today(conn, wallet_id, now) + amount > limit:
            raise LimitExceeded(wallet_id)
''', '''        limit = wallet[0]
        if limit is not None and _spent_today(conn, wallet_id, now) + amount > limit:
            raise LimitExceeded(wallet_id)
        if known is not None:
            if known[1:] != (account, amount):
                raise Conflict(client_key)
            return known[0]
'''),
    ("limit-zero", "payouts/requests.py", "if limit is not None and _spent", "if limit and _spent"),
    ("sent-at-moves", "payouts/runner.py", '''        if now - sent_at < REMEMBERED:
''', '''        if now - sent_at < REMEMBERED:
            with change(conn):
                conn.execute("UPDATE payout SET sent_at = ? WHERE id = ? AND state = 'sending'", (now, payout_id))
'''),
    ("finish-checks-too-early", "payouts/runner.py", '''    with change(conn):
        row = conn.execute("SELECT wallet_id, amount, fee FROM payout WHERE id = ? AND state = ?", (payout_id, expected)).fetchone()
        if row is None:
            return False
        wallet_id, amount, fee = row
''', '''    row = conn.execute("SELECT wallet_id, amount, fee FROM payout WHERE id = ? AND state = ?", (payout_id, expected)).fetchone()
    if row is None:
        return False
    wallet_id, amount, fee = row
    with change(conn):
'''),
    ("return-conflict-ignored", "payouts/returns.py", '''            if known != (payout_id, amount):''', '''            if known[0] != payout_id:'''),
    ("fee-back-only-in-one-part", "payouts/returns.py", "given_back = fee if complete else 0", "given_back = fee if amount == paid else 0"),
    ("deposit-twice-in-file", "payouts/deposits.py", '''    added = 0
    with change(conn):
        for bank_ref, wallet_id, amount in _rows(lines):
            known = conn.execute("SELECT wallet_id, amount FROM deposit WHERE bank_ref = ?", (bank_ref,)).fetchone()
            if known is not None:
                if known != (wallet_id, amount):
                    raise Conflict(bank_ref)
                continue
''', '''    added = 0
    rows = {bank_ref: (wallet_id, amount) for bank_ref, wallet_id, amount in _rows(lines)}
    with change(conn):
        for bank_ref, (wallet_id, amount) in rows.items():
            known = conn.execute("SELECT wallet_id, amount FROM deposit WHERE bank_ref = ?", (bank_ref,)).fetchone()
            if known is not None:
                if known != (wallet_id, amount):
                    raise Conflict(bank_ref)
                continue
'''),
    ("statement-order", "payouts/reports.py", '''"AND at >= ? AND at < ? ORDER BY at, id"''', '''"AND at >= ? AND at < ? ORDER BY at, booking"'''),
    ("returned-not-reconciled", "payouts/reports.py", "WHERE state IN ('paid', 'returned')\")}", "WHERE state = 'paid'\")}"),
    ("other-period-unknown", "payouts/reports.py", "for reference in reported if reference not in ours)", "for reference in reported if reference not in due)"),
    ("wallet-without-entries", "payouts/reports.py", '''        "SELECT id FROM wallet WHERE balance <> (SELECT coalesce(sum(amount), 0) FROM entry WHERE''', '''        "SELECT id FROM wallet WHERE balance <> (SELECT sum(amount) FROM entry WHERE'''),
    ("review-not-reserved", "payouts/reports.py", "wallet_id = wallet.id AND state IN ('sending', 'review'))", "wallet_id = wallet.id AND state = 'sending')"),
]
