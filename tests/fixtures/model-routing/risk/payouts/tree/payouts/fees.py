from payouts import clock

FREE_PER_MONTH = 3
BANDS = ((100000, 15), (1000000, 5), (None, 1))  # upper end in cents, rate in thousandths
LOWEST, HIGHEST = 25, 10000


def charge(amount):
    """The fee for a payout that is not free."""
    thousandths, lower = 0, 0
    for upper, rate in BANDS:
        part = amount - lower if upper is None else min(amount, upper) - lower
        if part <= 0:
            break
        thousandths += part * rate
        lower = upper
    cents, rest = divmod(thousandths, 1000)
    if rest > 500 or (rest == 500 and cents % 2):
        cents += 1
    return min(max(cents, LOWEST), HIGHEST)


def fee_for(conn, wallet_id, amount, now):
    start, end = clock.month_of(now)
    used = conn.execute("SELECT count(*) FROM payout WHERE wallet_id = ? AND state <> 'failed' AND created_at >= ? AND created_at < ?",
                        (wallet_id, start, end)).fetchone()[0]
    return 0 if used < FREE_PER_MONTH else charge(amount)
