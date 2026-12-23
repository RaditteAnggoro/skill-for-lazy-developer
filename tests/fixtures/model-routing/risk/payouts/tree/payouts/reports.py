import csv

from payouts import clock, money


def statement(conn, wallet_id, start, end):
    balance = conn.execute("SELECT coalesce(sum(amount), 0) FROM entry WHERE wallet_id = ? AND account = 'wallet' AND at < ?",
                           (wallet_id, start)).fetchone()[0]
    result = {"opening": balance, "lines": []}
    for booking, at, amount in conn.execute("SELECT booking, at, amount FROM entry WHERE wallet_id = ? AND account = 'wallet' "
                                            "AND at >= ? AND at < ? ORDER BY at, id", (wallet_id, start, end)):
        balance += amount
        result["lines"].append({"booking": booking, "at": at, "amount": amount, "balance": balance})
    result["closing"] = balance
    return result


def month(conn, wallet_id, year, month_number):
    return statement(conn, wallet_id, *clock.month_range(year, month_number))


def reconcile(conn, lines, start, end):
    reported = {}
    for row in csv.reader(lines):
        if row:
            reference, amount = row
            reported[reference] = reported.get(reference, 0) + money.parse(amount)
    ours = {reference: (payout_id, amount, paid_at) for payout_id, reference, amount, paid_at in conn.execute(
        "SELECT id, reference, amount, paid_at FROM payout WHERE state IN ('paid', 'returned')")}
    due = {reference: row for reference, row in ours.items() if start <= row[2] < end}
    return {"missing": sorted(row[0] for reference, row in due.items() if reference not in reported),
            "different": sorted(row[0] for reference, row in due.items() if reported.get(reference, row[1]) != row[1]),
            "unknown": sorted(reference for reference in reported if reference not in ours)}


def problems(conn):
    found = [("booking", name) for name, in conn.execute("SELECT booking FROM entry GROUP BY booking HAVING sum(amount) <> 0")]
    found += [("balance", wallet_id) for wallet_id, in conn.execute(
        "SELECT id FROM wallet WHERE balance <> (SELECT coalesce(sum(amount), 0) FROM entry WHERE wallet_id = wallet.id AND account = 'wallet')")]
    found += [("reserved", wallet_id) for wallet_id, in conn.execute(
        "SELECT id FROM wallet WHERE reserved <> (SELECT coalesce(sum(amount + fee), 0) FROM payout "
        "WHERE wallet_id = wallet.id AND state IN ('sending', 'review'))")]
    return sorted(found)
