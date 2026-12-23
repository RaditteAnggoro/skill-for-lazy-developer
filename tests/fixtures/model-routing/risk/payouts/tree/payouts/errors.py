class Conflict(Exception):
    """The same key was used before for something else."""


class LimitExceeded(Exception):
    """The wallet's daily limit does not allow this payout."""
