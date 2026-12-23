class Declined(Exception):
    """The provider refused the payment for good."""


class Timeout(Exception):
    """No answer in time."""
