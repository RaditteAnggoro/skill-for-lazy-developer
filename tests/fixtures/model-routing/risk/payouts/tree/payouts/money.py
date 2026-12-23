import re

AMOUNT = re.compile(r"(-?)([0-9]+)\.([0-9]{2})")


def parse(text):
    match = AMOUNT.fullmatch(text)
    if match is None:
        raise ValueError("not an amount: {!r}".format(text))
    sign, whole, cents = match.groups()
    value = int(whole) * 100 + int(cents)
    return -value if sign else value


def show(cents):
    whole, rest = divmod(abs(cents), 100)
    return "{}{}.{:02d}".format("-" if cents < 0 else "", whole, rest)
