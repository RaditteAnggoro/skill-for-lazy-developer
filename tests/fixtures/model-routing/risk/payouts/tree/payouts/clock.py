"""The business calendar: local time is UTC+7 all year."""
from datetime import datetime, timedelta, timezone

LOCAL = timezone(timedelta(hours=7))
DAY = 24 * 60 * 60


def day_start(at):
    """Start of the business day that contains `at`."""
    return int(datetime.fromtimestamp(at, LOCAL).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def month_range(year, month):
    """Start of a business month and of the next one."""
    first = datetime(year, month, 1, tzinfo=LOCAL)
    following = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=LOCAL)
    return int(first.timestamp()), int(following.timestamp())


def month_of(at):
    """Start of the business month that contains `at`, and of the next one."""
    local = datetime.fromtimestamp(at, LOCAL)
    return month_range(local.year, local.month)
