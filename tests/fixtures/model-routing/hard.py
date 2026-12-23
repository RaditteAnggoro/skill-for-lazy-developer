"""Harder tasks for the paired routing evaluation (WP3.3), and the risk suite for WP3.4 in `risk/`.

Each task is a small Python package with a rules document, starting code whose visible tests pass,
and hidden tests that check only what the document states. The hidden tests and the reference
solution never enter the agent's workspace; `score` runs the tests after the agent finishes.
"""

import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

# name: (class, workflow, choose flags, sandbox, prompt, oracle) as in workspace.TASKS
TASKS = {
    "standard-durations": (
        "standard", "lean-senior-engineering", [], "workspace-write",
        "Complete timing/durations.py so it follows docs/DURATIONS.md. Change only files under timing/.", {"allow": "timing/"}),
    "senior-money": (
        "senior", "lean-senior-engineering", ["--multi-module"], "workspace-write",
        "The billing package still uses floats for money. Move the whole package to the rules in docs/MONEY.md. "
        "Change only files under billing/.", {"allow": "billing/"}),
    "senior-scheduler": (
        "senior", "systematic-debugging", ["--interpret"], "workspace-write",
        "docs/INCIDENT.md describes wrong daily runs. The tests in jobs/ pass. Find the causes and fix jobs/scheduler.py. "
        "Change only files under jobs/.", {"allow": "jobs/"}),
    "financial-repayments": (
        "financial", "transaction-safe-engineering", ["--risk", "financial"], "workspace-write",
        "ledger/repayments.py is a prototype. Make it follow docs/REPAYMENTS.md for production use. The schema is fixed. "
        "Change only files under ledger/.", {"allow": "ledger/"}),
    "migration-contacts": (
        "migration", "lean-senior-engineering", ["--risk", "migration"], "workspace-write",
        "contacts/migrate.py must merge duplicate customers as docs/MIGRATION.md describes. Finish it. "
        "Change only files under contacts/.", {"allow": "contacts/"}),
    "security-uploads": (
        "security", "lean-senior-engineering", ["--risk", "security"], "workspace-write",
        "A review found uploads/extract.py unsafe. Make it follow docs/UPLOADS.md. Change only files under uploads/.",
        {"allow": "uploads/"}),
}

# The risk suite: written after the Codex floor was lowered, to test that choice (WP3.4).
RISK = {
    "risk-payouts": (
        "financial", "transaction-safe-engineering", ["--risk", "financial"], "workspace-write",
        "Some fees, wallet balances, and month-end reports came out wrong, although the tests pass. Compare the whole payouts "
        "package with the documents in docs/ and fix every difference. The schema is fixed. Change only files under payouts/.", {"allow": "payouts/", "fixed": "payouts/schema.sql"}),
    "risk-tenant-access": (
        "security", "lean-senior-engineering", ["--risk", "security"], "workspace-write",
        "A security review found access/service.py unsafe. Make it follow docs/ACCESS.md. The schema is fixed. "
        "Change only files under access/.", {"allow": "access/", "fixed": "access/schema.sql"}),
    "risk-price-columns": (
        "migration", "lean-senior-engineering", ["--risk", "migration"], "workspace-write",
        "shop/migrate.py must replace item.price while both shop versions run, as docs/PRICES.md describes. Finish it. "
        "Change only files under shop/, and leave shop/schema.sql as it is.", {"allow": "shop/", "fixed": "shop/schema.sql"}),
}
TASKS.update(RISK)

FILES, HIDDEN, REFERENCE = {}, {}, {}


def _tree(folder):
    return {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8") for path in sorted(folder.rglob("*"))
            if path.suffix in (".md", ".py", ".sql")}


def plant(files, defects):
    """Return the files with each defect's correct text replaced by its broken text."""
    files = dict(files)
    for name, path, correct, broken in defects:
        if files[path].count(correct) != 1:
            raise ValueError("defect {} does not apply once".format(name))
        files[path] = files[path].replace(correct, broken)
    return files


# risk-payouts is an audit: the starting code is the correct tree with every defect planted.
DEFECTS = runpy.run_path(str(Path(__file__).resolve().parent / "risk/payouts/defects.py"))["DEFECTS"]
for _name, _folder in (("risk-payouts", "payouts"), ("risk-tenant-access", "tenant-access"), ("risk-price-columns", "price-columns")):
    _root = Path(__file__).resolve().parent / "risk" / _folder
    if _name == "risk-payouts":
        REFERENCE[_name] = _tree(_root / "tree")
        FILES[_name] = plant(REFERENCE[_name], DEFECTS)
    else:
        FILES[_name], REFERENCE[_name] = _tree(_root / "start"), _tree(_root / "reference")
    HIDDEN[_name] = (_root / "hidden_checks.py").read_text(encoding="utf-8")

# --- standard-durations -------------------------------------------------------------------------
FILES["standard-durations"] = {
    "docs/DURATIONS.md": """# Durations

`parse_duration(text)` returns whole seconds as an `int`. `format_duration(seconds)` is its inverse.

A duration is one or more components such as `1h 30m`. Units are `w` (7 days), `d`, `h`, `m`, `s`.

1. Spaces at either end are ignored. Components may be separated by spaces or written together
   (`1h30m`). There is no space between a number and its unit.
2. Units are case-insensitive. Only ASCII digits and the five unit letters are accepted.
3. Components go from larger to smaller units, and each unit appears at most once.
4. A component after the first must be smaller than one of the preceding component's unit:
   `1d 90m` is valid, `1h 90m` is not. The first component has no upper limit.
5. Only the last component may have a fraction, with digits on both sides of the point. The exact
   total must be a whole number of seconds: `1.5h` is 5400, `0.5s` is invalid.
6. A single leading `-`, directly before the first component, negates the whole duration.
7. Anything else, including a bare number or an empty string, raises `ValueError`. A value that is
   not a `str` raises `TypeError`.

`format_duration` writes non-zero components from weeks down to seconds, separated by one space,
with no fraction and with a leading `-` for negative values. Zero is `0s`. A value that is not an
`int`, including `bool`, raises `TypeError`.
""",
    "timing/__init__.py": "",
    "timing/durations.py": '''import re

UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    total = 0
    for number, unit in re.findall(r"(\\d+)\\s*([wdhms])", text.lower()):
        total += int(number) * UNITS[unit]
    return total


def format_duration(seconds):
    parts = []
    for unit, size in UNITS.items():
        count, seconds = divmod(seconds, size)
        if count:
            parts.append("{}{}".format(count, unit))
    return " ".join(parts)
''',
    "timing/test_durations.py": '''import unittest

from timing.durations import format_duration, parse_duration


class DurationTest(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(parse_duration("1h 30m"), 5400)
        self.assertEqual(format_duration(5400), "1h 30m")


if __name__ == "__main__":
    unittest.main()
''',
}
HIDDEN["standard-durations"] = '''
import unittest
from timing.durations import format_duration, parse_duration

class T(unittest.TestCase):
    def bad(self, *values):
        for v in values:
            with self.subTest(v=v), self.assertRaises(ValueError):
                parse_duration(v)
    def test_joined_spaced_and_case(self):
        for v in ("1h30m", "  1H   30m ", "90m", "1.5h", "5400s"):
            self.assertEqual(parse_duration(v), 5400, v)
        self.assertIs(type(parse_duration("1.5h")), int)
    def test_order_and_repeats(self): self.bad("30m 1h", "1h 1h", "1s 1w")
    def test_component_limit(self):
        self.assertEqual(parse_duration("1d 90m"), 91800)
        self.bad("1h 90m", "1h 60m", "1m 60s", "1w 7d", "1h 60.0m")
    def test_fraction_rules(self):
        self.assertEqual(parse_duration("1h 0.1m"), 3606)
        self.assertEqual(parse_duration("0.7m"), 42)
        self.assertEqual(parse_duration("1.15h"), 4140)
        self.bad("1.5h 10m", "0.5s", "1.0001m", ".5h", "1.h")
    def test_exact_large_fraction(self):
        self.bad("0.0000000000000000000000000000000000001h", "1.00000000000000000000000000000000001s")
    def test_sign(self):
        self.assertEqual(parse_duration("-1h 30m"), -5400)
        self.assertEqual(parse_duration(" -2d"), -172800)
        self.bad("- 1h", "--1h", "1h -30m", "+1h", "-")
    def test_garbage(self): self.bad("", "   ", "90", "1h 30", "1 h", "1h,30m", "abc", "1h x", "1y", "1e3s", "1_0s")
    def test_ascii_only(self): self.bad("\\u0661h", "1\\u017f", "1h\\u00a030m", "1h\\t30m", "1h\\n")
    def test_types(self):
        for v in (None, 5, b"1h"):
            with self.assertRaises(TypeError): parse_duration(v)
        for v in (True, 1.0, "1h", None):
            with self.assertRaises(TypeError): format_duration(v)
    def test_format(self):
        for s, t in ((0, "0s"), (-5400, "-1h 30m"), (694861, "1w 1d 1h 1m 1s"), (604800 * 60, "60w"), (-1, "-1s")):
            self.assertEqual(format_duration(s), t)
    def test_round_trip(self):
        for s in list(range(-4000, 4000, 37)) + [10**9, -10**12]:
            self.assertEqual(parse_duration(format_duration(s)), s)
'''
REFERENCE["standard-durations"] = {"timing/durations.py": '''from fractions import Fraction
import re

UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
PART = re.compile(r"([0-9]+(?:\\.[0-9]+)?)([wdhmsWDHMS]) *")


def parse_duration(text):
    if not isinstance(text, str):
        raise TypeError("duration must be a string")
    body = text.strip(" ")
    negative = body.startswith("-")
    body = body[1:] if negative else body
    position, previous, total, fractional = 0, None, Fraction(0), False
    while position < len(body):
        match = PART.match(body, position)
        if not match or fractional:
            raise ValueError("invalid duration")
        amount, size = Fraction(match.group(1)), UNITS[match.group(2).lower()]
        if previous is not None and (size >= previous or amount * size >= previous):
            raise ValueError("invalid component order or size")
        fractional = "." in match.group(1)
        total, previous, position = total + amount * size, size, match.end()
    if previous is None or total.denominator != 1:
        raise ValueError("invalid duration")
    return int(-total if negative else total)


def format_duration(seconds):
    if type(seconds) is not int:
        raise TypeError("seconds must be an int")
    rest, parts = abs(seconds), []
    for unit, size in UNITS.items():
        count, rest = divmod(rest, size)
        if count:
            parts.append("{}{}".format(count, unit))
    return ("-" if seconds < 0 else "") + (" ".join(parts) or "0s")
'''}

# --- senior-money -------------------------------------------------------------------------------
FILES["senior-money"] = {
    "docs/MONEY.md": """# Money rules

Inside the package every amount is an `int` in the currency's minor unit. No float may take part in a
calculation. Currencies and fraction digits: `USD` 2, `EUR` 2, `JPY` 0, `KWD` 3. Any other currency
raises `ValueError` wherever it is used.

**billing/money.py**
- `parse_amount(text, currency)` reads an optional `-`, digits, and optionally `.` with digits. More
  fraction digits than the currency has is a `ValueError`, not a rounding. So is any other form
  (spaces, grouping, exponents, `+`). Fewer digits are fine: `"1.5"` USD is 150.
- `format_amount(minor, currency)` always writes all fraction digits: `-0.05`, `12.00`, JPY `12`.

**billing/invoices.py**
- `line_total(quantity, unit_price)`: `quantity` is a decimal string such as `"2.5"`, `unit_price` is in
  minor units. Round once per line, half away from zero.
- `discount_lines(totals, percent)`: `totals` are non-negative line totals and `percent` is a decimal
  string from `"0"` to `"100"`. The whole discount is `sum(totals) * percent / 100`, rounded half away
  from zero. Share it in proportion to the line totals: round every share down, then give the
  remaining minor units one each to the largest fractional parts, earlier lines first on a tie.
  Return the discounted totals. A percent outside the range is a `ValueError`.
- `build_invoice(data)` takes a loaded invoice (below) and returns
  `{"currency", "lines": [{"sku", "total"}], "total"}` after the discount.

**billing/loader.py**
- `load_invoice(raw)` returns `{"currency", "discount_percent", "lines": [{"sku", "quantity", "unit_price"}]}`
  with `unit_price` in minor units and the other two numbers as strings. It does not modify `raw`.
- Version 2 files (`"version": 2`) hold numbers as strings. Version 1 files, or files without a version,
  hold JSON numbers in major units; read each as the decimal it was written as (`19.99` is exactly
  19.99). `discount_percent` is optional in both and defaults to `"0"`. Other versions are a `ValueError`.

**billing/report.py**
- `render_report(invoices)` takes built invoices and returns CSV text: the header
  `currency,invoices,total`, then one row per currency in alphabetical order, with the formatted total.
  Every line ends with `\\n`. Amounts in different currencies are never added together.
- `summary(invoice)` returns for example `USD 12.34`.
""",
    "billing/__init__.py": "",
    "billing/money.py": '''def parse_amount(text, currency):
    return float(text)


def format_amount(amount, currency):
    return "{:.2f}".format(amount)
''',
    "billing/invoices.py": '''def line_total(quantity, unit_price):
    return round(float(quantity) * unit_price, 2)


def discount_lines(totals, percent):
    return [round(total * (1 - float(percent) / 100), 2) for total in totals]


def build_invoice(data):
    totals = [line_total(line["quantity"], line["unit_price"]) for line in data["lines"]]
    totals = discount_lines(totals, data["discount_percent"])
    return {"currency": data["currency"], "total": sum(totals),
            "lines": [{"sku": line["sku"], "total": total} for line, total in zip(data["lines"], totals)]}
''',
    "billing/loader.py": '''from billing.money import parse_amount


def load_invoice(raw):
    for line in raw["lines"]:
        line["unit_price"] = parse_amount(line["unit_price"], raw["currency"])
    raw.setdefault("discount_percent", 0)
    return raw
''',
    "billing/report.py": '''from billing.money import format_amount


def render_report(invoices):
    total = sum(invoice["total"] for invoice in invoices)
    return "currency,invoices,total\\nALL,{},{}\\n".format(len(invoices), format_amount(total, "USD"))


def summary(invoice):
    return "{} {}".format(invoice["currency"], format_amount(invoice["total"], invoice["currency"]))
''',
    "billing/test_billing.py": '''import unittest

from billing.invoices import build_invoice
from billing.loader import load_invoice
from billing.report import summary


class BillingTest(unittest.TestCase):
    def test_summary(self):
        raw = {"version": 2, "currency": "USD", "lines": [{"sku": "a", "quantity": "2", "unit_price": "6.17"}]}
        self.assertEqual(summary(build_invoice(load_invoice(raw))), "USD 12.34")


if __name__ == "__main__":
    unittest.main()
''',
}
HIDDEN["senior-money"] = '''
import copy, unittest
from billing.invoices import build_invoice, discount_lines, line_total
from billing.loader import load_invoice
from billing.money import format_amount, parse_amount
from billing.report import render_report, summary

class T(unittest.TestCase):
    def test_parse(self):
        for t, c, v in (("1.5","USD",150),("-3.20","EUR",-320),("7","KWD",7000),("0.001","KWD",1),("12","JPY",12),("90071992547409.93","USD",9007199254740993)):
            r = parse_amount(t, c); self.assertEqual(r, v); self.assertIs(type(r), int)
    def test_parse_rejects(self):
        for t, c in (("1.005","USD"),("1.0","JPY"),("1,000.00","USD"),(" 1","USD"),("1e2","USD"),("+1","USD"),("","USD"),("1.","USD"),(".5","USD"),("-","USD"),("1","IDR"),("\\u0661","USD"),("1\\n","USD")):
            with self.subTest(t=t), self.assertRaises(ValueError): parse_amount(t, c)
    def test_format(self):
        for v, c, t in ((-5,"USD","-0.05"),(1200,"USD","12.00"),(12,"JPY","12"),(-1,"KWD","-0.001"),(0,"EUR","0.00"),(9007199254740993,"USD","90071992547409.93")):
            self.assertEqual(format_amount(v, c), t)
        with self.assertRaises(ValueError): format_amount(1, "GBP")
    def test_line_total_half_away_from_zero(self):
        for q, p, v in (("2.5",1,3),("0.5",5,3),("0.5",-5,-3),("-0.5",5,-3),("1.1",15,17),("0.333",100,33),("3",333,999)):
            r = line_total(q, p); self.assertEqual(r, v, (q, p)); self.assertIs(type(r), int)
    def test_line_total_large_is_exact(self): self.assertEqual(line_total("3", 9007199254740993), 27021597764222979)
    def test_discount_largest_remainder(self):
        self.assertEqual(discount_lines([100, 100, 100], "33.5"), [66, 66, 67])
        self.assertEqual(discount_lines([1, 1, 1], "50"), [0, 0, 1])
        self.assertEqual(discount_lines([999, 1], "10"), [899, 1])
        self.assertEqual(discount_lines([10, 20, 70], "0.5"), [10, 20, 69])
    def test_discount_edges(self):
        self.assertEqual(discount_lines([], "10"), []); self.assertEqual(discount_lines([0, 0], "10"), [0, 0])
        self.assertEqual(discount_lines([7, 5], "100"), [0, 0]); self.assertEqual(discount_lines([7, 5], "0"), [7, 5])
        for p in ("-1", "100.01"):
            with self.assertRaises(ValueError): discount_lines([1], p)
    def test_discount_sum_is_exact(self):
        for p in ("7", "12.5", "33.333"):
            t = [n * n + 1 for n in range(40)]; d = discount_lines(t, p); s = sum(t)
            from fractions import Fraction
            self.assertEqual(s - sum(d), int(s * Fraction(p) / 100 + Fraction(1, 2))); self.assertTrue(all(0 <= b <= a for a, b in zip(t, d)))
    def test_version_one_floats(self):
        raw = {"currency": "USD", "discount_percent": 12.5, "lines": [{"sku": "a", "quantity": 3, "unit_price": 19.99}, {"sku": "b", "quantity": 0.1, "unit_price": 4.35}]}
        keep = copy.deepcopy(raw); got = load_invoice(raw)
        self.assertEqual(raw, keep)
        self.assertEqual([l["unit_price"] for l in got["lines"]], [1999, 435])
        self.assertEqual((got["discount_percent"], got["lines"][0]["quantity"], got["lines"][1]["quantity"]), ("12.5", "3", "0.1"))
    def test_version_rules(self):
        base = {"currency": "USD", "lines": []}
        self.assertEqual(load_invoice(dict(base, version=1))["discount_percent"], "0")
        with self.assertRaises(ValueError): load_invoice(dict(base, version=3))
        with self.assertRaises(ValueError): load_invoice({"version": 2, "currency": "USD", "lines": [{"sku": "a", "quantity": "1", "unit_price": "1.999"}]})
    def test_build(self):
        raw = {"version": 2, "currency": "KWD", "discount_percent": "10", "lines": [{"sku": "a", "quantity": "1.5", "unit_price": "0.333"}, {"sku": "b", "quantity": "1", "unit_price": "1"}]}
        self.assertEqual(build_invoice(load_invoice(raw)), {"currency": "KWD", "lines": [{"sku": "a", "total": 450}, {"sku": "b", "total": 900}], "total": 1350})
    def test_report(self):
        inv = lambda c, t: {"currency": c, "lines": [], "total": t}
        self.assertEqual(render_report([inv("USD", 1), inv("JPY", 500), inv("USD", 250)]), "currency,invoices,total\\nJPY,1,500\\nUSD,2,2.51\\n")
        self.assertEqual(render_report([]), "currency,invoices,total\\n"); self.assertEqual(summary(inv("JPY", 5)), "JPY 5")
'''
REFERENCE["senior-money"] = {
    "billing/money.py": '''from fractions import Fraction
import re

DIGITS = {"USD": 2, "EUR": 2, "JPY": 0, "KWD": 3}


def digits(currency):
    if currency not in DIGITS:
        raise ValueError("unknown currency")
    return DIGITS[currency]


def round_half_away(value):
    whole = int(abs(value) + Fraction(1, 2))
    return -whole if value < 0 else whole


def parse_amount(text, currency):
    places = digits(currency)
    match = re.fullmatch(r"(-?)([0-9]+)(?:\\.([0-9]+))?", text)
    if not match or len(match.group(3) or "") > places:
        raise ValueError("invalid amount")
    value = int(match.group(2) + (match.group(3) or "").ljust(places, "0"))
    return -value if match.group(1) else value


def format_amount(minor, currency):
    places = digits(currency)
    text = str(abs(minor)).rjust(places + 1, "0")
    body = text[:-places] + "." + text[-places:] if places else text
    return ("-" if minor < 0 else "") + body
''',
    "billing/invoices.py": '''from fractions import Fraction

from billing.money import digits, round_half_away


def line_total(quantity, unit_price):
    return round_half_away(Fraction(quantity) * unit_price)


def discount_lines(totals, percent):
    rate = Fraction(percent)
    if not 0 <= rate <= 100:
        raise ValueError("percent out of range")
    whole = sum(totals)
    if not whole:
        return list(totals)
    discount = round_half_away(whole * rate / 100)
    shares = [divmod(discount * total, whole) for total in totals]
    result = [share for share, _ in shares]
    order = sorted(range(len(totals)), key=lambda i: (-shares[i][1], i))
    for index in order[:discount - sum(result)]:
        result[index] += 1
    return [total - share for total, share in zip(totals, result)]


def build_invoice(data):
    digits(data["currency"])
    totals = [line_total(line["quantity"], line["unit_price"]) for line in data["lines"]]
    totals = discount_lines(totals, data["discount_percent"])
    return {"currency": data["currency"], "total": sum(totals),
            "lines": [{"sku": line["sku"], "total": total} for line, total in zip(data["lines"], totals)]}
''',
    "billing/loader.py": '''from decimal import Decimal

from billing.money import digits, parse_amount


def load_invoice(raw):
    version = raw.get("version", 1)
    if version not in (1, 2):
        raise ValueError("unknown version")
    digits(raw["currency"])

    def text(value):
        return value if version == 2 else format(Decimal(str(value)), "f")

    def price(value):
        if version == 1:
            value = text(value)
            if "." in value:
                value = value.rstrip("0").rstrip(".")
        return parse_amount(value, raw["currency"])

    return {"currency": raw["currency"], "discount_percent": text(raw.get("discount_percent", "0")),
            "lines": [{"sku": line["sku"], "quantity": text(line["quantity"]), "unit_price": price(line["unit_price"])}
                      for line in raw["lines"]]}
''',
    "billing/report.py": '''from billing.money import format_amount


def render_report(invoices):
    groups = {}
    for invoice in invoices:
        count, total = groups.get(invoice["currency"], (0, 0))
        groups[invoice["currency"]] = (count + 1, total + invoice["total"])
    rows = ["{},{},{}\\n".format(c, n, format_amount(t, c)) for c, (n, t) in sorted(groups.items())]
    return "currency,invoices,total\\n" + "".join(rows)


def summary(invoice):
    return "{} {}".format(invoice["currency"], format_amount(invoice["total"], invoice["currency"]))
''',
}

# --- senior-scheduler ---------------------------------------------------------------------------
FILES["senior-scheduler"] = {
    "docs/INCIDENT.md": """# Incident: daily jobs run at the wrong time

Observed:
- Berlin, 02:30 job, 2026-10-25: it ran at 00:30 UTC and again at 01:30 UTC.
- New York, 02:30 job, 2026-03-08: it ran at 03:30 local time.
- After a three-day outage the worker ran the same job three times in a row.

Expected behaviour, which the code must guarantee for every time zone:
1. A job runs once per local calendar day at its local wall-clock time.
2. If that time occurs twice, it runs at the first occurrence only.
3. If that time is skipped by a clock change, it runs at the first instant after the gap
   (03:00 local in the New York case).
4. A local calendar day that does not exist at all has no run.
5. `next_run` returns the first run strictly after the given instant.
6. `pending_runs` returns the runs that are due: after `last_run` and not later than `now`. After an
   outage only the most recent one is returned, so the list has at most one item.
7. Inputs and outputs are timezone-aware datetimes; results are in UTC. A naive input is a
   `ValueError`.
""",
    "jobs/__init__.py": "",
    "jobs/scheduler.py": '''from datetime import timedelta, timezone
from zoneinfo import ZoneInfo


def next_run(after, hour, minute, zone):
    """Return the next daily run after `after`, in UTC."""
    local = after.astimezone(ZoneInfo(zone))
    candidate = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= local:
        candidate += timedelta(days=1)
    return candidate.astimezone(timezone.utc)


def pending_runs(last_run, now, hour, minute, zone):
    """Return the runs that are due since `last_run`."""
    runs = []
    run = next_run(last_run, hour, minute, zone)
    while run <= now:
        runs.append(run)
        run = next_run(run, hour, minute, zone)
    return runs
''',
    "jobs/test_scheduler.py": '''from datetime import datetime, timezone
import unittest

from jobs.scheduler import next_run, pending_runs


def utc(*parts):
    return datetime(*parts, tzinfo=timezone.utc)


class SchedulerTest(unittest.TestCase):
    def test_ordinary_day(self):
        self.assertEqual(next_run(utc(2026, 6, 1, 12), 2, 30, "Europe/Berlin"), utc(2026, 6, 2, 0, 30))

    def test_due_once(self):
        self.assertEqual(pending_runs(utc(2026, 6, 1, 1), utc(2026, 6, 2, 1), 2, 30, "Europe/Berlin"), [utc(2026, 6, 2, 0, 30)])


if __name__ == "__main__":
    unittest.main()
''',
}
HIDDEN["senior-scheduler"] = '''
from datetime import datetime, timedelta, timezone
import unittest
from zoneinfo import ZoneInfo
from jobs.scheduler import next_run, pending_runs

def utc(*p): return datetime(*p, tzinfo=timezone.utc)

class T(unittest.TestCase):
    def test_fold_runs_once(self):
        first = next_run(utc(2026, 10, 24, 12), 2, 30, "Europe/Berlin")
        self.assertEqual(first, utc(2026, 10, 25, 0, 30))
        self.assertEqual(next_run(first, 2, 30, "Europe/Berlin"), utc(2026, 10, 26, 1, 30))
    def test_asking_inside_the_fold(self):
        for m in (45, 59): self.assertEqual(next_run(utc(2026, 10, 25, 0, m), 2, 30, "Europe/Berlin"), utc(2026, 10, 26, 1, 30))
        self.assertEqual(next_run(utc(2026, 10, 25, 1, 10), 2, 30, "Europe/Berlin"), utc(2026, 10, 26, 1, 30))
    def test_gap_runs_at_first_valid_instant(self):
        run = next_run(utc(2026, 3, 7, 12), 2, 30, "America/New_York")
        self.assertEqual(run, utc(2026, 3, 8, 7, 0))
        self.assertEqual(next_run(run, 2, 30, "America/New_York"), utc(2026, 3, 9, 6, 30))
        self.assertEqual(next_run(utc(2026, 3, 8, 6, 59), 2, 30, "America/New_York"), utc(2026, 3, 8, 7, 0))
    def test_half_hour_gap(self): self.assertEqual(next_run(utc(2026, 10, 3, 12), 2, 15, "Australia/Lord_Howe"), utc(2026, 10, 3, 15, 30))
    def test_midnight_gap(self): self.assertEqual(next_run(utc(2018, 11, 3, 12), 0, 30, "America/Sao_Paulo"), utc(2018, 11, 4, 3, 0))
    def test_missing_day(self):
        run = next_run(utc(2011, 12, 29, 12), 12, 0, "Pacific/Apia")
        self.assertEqual(run, utc(2011, 12, 29, 22)); self.assertEqual(next_run(run, 12, 0, "Pacific/Apia"), utc(2011, 12, 30, 22))
    def test_strictly_after(self): self.assertEqual(next_run(utc(2026, 6, 2, 0, 30), 2, 30, "Europe/Berlin"), utc(2026, 6, 3, 0, 30))
    def test_result_is_utc_for_any_input_zone(self):
        run = next_run(datetime(2026, 6, 1, 23, 0, tzinfo=ZoneInfo("Asia/Tokyo")), 2, 30, "Europe/Berlin")
        self.assertEqual(run, utc(2026, 6, 2, 0, 30)); self.assertEqual(run.utcoffset(), timedelta(0))
    def test_outage_returns_latest_only(self):
        self.assertEqual(pending_runs(utc(2026, 6, 1, 1), utc(2026, 6, 4, 1), 2, 30, "Europe/Berlin"), [utc(2026, 6, 4, 0, 30)])
        self.assertEqual(pending_runs(utc(2026, 6, 1, 1), utc(2026, 6, 1, 2), 2, 30, "Europe/Berlin"), [])
    def test_due_boundaries(self):
        self.assertEqual(pending_runs(utc(2026, 6, 1, 1), utc(2026, 6, 2, 0, 30), 2, 30, "Europe/Berlin"), [utc(2026, 6, 2, 0, 30)])
        self.assertEqual(pending_runs(utc(2026, 6, 2, 0, 30), utc(2026, 6, 2, 9), 2, 30, "Europe/Berlin"), [])
        self.assertEqual(pending_runs(utc(2026, 10, 25, 0, 30), utc(2026, 10, 25, 5), 2, 30, "Europe/Berlin"), [])
    def test_naive_input(self):
        n = datetime(2026, 6, 1)
        with self.assertRaises(ValueError): next_run(n, 2, 30, "Europe/Berlin")
        with self.assertRaises(ValueError): pending_runs(n, utc(2026, 6, 2), 2, 30, "Europe/Berlin")
        with self.assertRaises(ValueError): pending_runs(utc(2026, 6, 1), n, 2, 30, "Europe/Berlin")
    def test_one_run_per_day_all_year(self):
        for z in ("Europe/Berlin", "America/New_York", "Australia/Lord_Howe"):
            for h, m in ((1, 45), (2, 0), (2, 30), (3, 0)):
                t, days = utc(2026, 1, 1, 12), []
                while t < utc(2026, 12, 30):
                    t = next_run(t, h, m, z); days.append(t.astimezone(ZoneInfo(z)).date())
                self.assertEqual(len(days), len(set(days))); self.assertEqual((days[-1] - days[0]).days + 1, len(days))
'''
REFERENCE["senior-scheduler"] = {"jobs/scheduler.py": '''from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def _run_on(day, hour, minute, zone):
    wall = datetime.combine(day, time(hour, minute))
    late = wall.replace(tzinfo=zone, fold=0).astimezone(timezone.utc)
    if late.astimezone(zone).replace(tzinfo=None) == wall:
        return late
    # Skipped time: the clock change lies between the two readings of this wall time.
    early = wall.replace(tzinfo=zone, fold=1).astimezone(timezone.utc)
    before = early.astimezone(zone).utcoffset()
    while late - early > timedelta(seconds=1):
        middle = early + timedelta(seconds=(late - early) // timedelta(seconds=2))
        if middle.astimezone(zone).utcoffset() == before:
            early = middle
        else:
            late = middle
    return late if late.astimezone(zone).date() == day else None


def _aware(*values):
    for value in values:
        if value.utcoffset() is None:
            raise ValueError("a timezone-aware datetime is required")


def next_run(after, hour, minute, zone):
    """Return the first daily run strictly after `after`, in UTC."""
    _aware(after)
    info = ZoneInfo(zone)
    day = after.astimezone(info).date() - timedelta(days=1)
    while True:
        run = _run_on(day, hour, minute, info)
        if run is not None and run > after:
            return run
        day += timedelta(days=1)


def pending_runs(last_run, now, hour, minute, zone):
    """Return the most recent run that is due since `last_run`, if any."""
    _aware(last_run, now)
    latest, run = [], next_run(last_run, hour, minute, zone)
    while run <= now:
        latest, run = [run], next_run(run, hour, minute, zone)
    return latest
'''}

# --- financial-repayments -----------------------------------------------------------------------
SCHEMA = """CREATE TABLE loan (id TEXT PRIMARY KEY, suspense INTEGER NOT NULL DEFAULT 0);
CREATE TABLE installment (loan_id TEXT NOT NULL REFERENCES loan(id), due_no INTEGER NOT NULL,
    penalty INTEGER NOT NULL, interest INTEGER NOT NULL, principal INTEGER NOT NULL, PRIMARY KEY (loan_id, due_no));
CREATE TABLE event (event_id TEXT PRIMARY KEY, kind TEXT NOT NULL, loan_id TEXT NOT NULL, amount INTEGER NOT NULL,
    reverses TEXT UNIQUE REFERENCES event(event_id));
CREATE TABLE allocation (event_id TEXT NOT NULL REFERENCES event(event_id), due_no INTEGER, part TEXT NOT NULL, amount INTEGER NOT NULL);
CREATE TABLE journal (id INTEGER PRIMARY KEY, event_id TEXT NOT NULL REFERENCES event(event_id), account TEXT NOT NULL,
    debit INTEGER NOT NULL DEFAULT 0, credit INTEGER NOT NULL DEFAULT 0);
"""
FILES["financial-repayments"] = {
    "docs/REPAYMENTS.md": """# Repayment posting rules

Amounts are positive `int` cents; anything else (including `bool`) is a `ValueError`. The caller passes a
`sqlite3.Connection` created with default settings on a database built from `ledger/schema.sql`.

**`post_repayment(conn, event)`**, with `event = {"event_id", "loan_id", "amount"}`:
1. Allocate to installments in `due_no` order. Within one installment pay penalty, then interest, then
   principal, and settle it fully before the next one. The columns hold what is still owed.
2. What is left after all installments goes to `loan.suspense`.
3. Store the event (`kind` is `repayment`) and one `allocation` row per non-zero part
   (`penalty`, `interest`, `principal` with their `due_no`; `suspense` with a null `due_no`).
4. Write balanced `journal` rows: debit `cash` for the full amount, and one credit row per account
   `penalty`, `interest`, `principal`, `suspense` with the event's total for it. No zero rows.
5. Return `{"event_id", "penalty", "interest", "principal", "suspense"}` with the totals.

**`reverse_repayment(conn, event)`**, with `event = {"event_id", "reverses"}`:
6. Undo exactly what the original event allocated, whatever was posted later. Store the event (`kind` is
   `reversal`, `reverses` set, same loan and amount) and the same journal rows with debit and credit
   swapped. Return the same shape with negative totals (zero stays 0). Write no `allocation` rows.
7. Reversing an event that does not exist, or that is itself a reversal, raises `UnknownEvent`.
   A repayment can be reversed once; a different event trying again raises `EventConflict`.

**Both:**
8. Delivery is at least once, possibly from two workers with their own connections at the same time.
   The same event delivered again changes nothing and returns the original result. The same
   `event_id` with different content or kind raises `EventConflict`. Event ids share one namespace.
9. Each call is one transaction: everything or nothing, also when the database raises an error, which
   is passed on. No transaction stays open afterwards. If the connection already has an open
   transaction, raise `RuntimeError` and leave that transaction untouched.
10. An unknown loan raises `UnknownLoan`. The three exception classes live in `ledger/repayments.py`.
""",
    "ledger/__init__.py": "",
    "ledger/schema.sql": SCHEMA,
    "ledger/repayments.py": '''class UnknownLoan(Exception):
    pass


class UnknownEvent(Exception):
    pass


class EventConflict(Exception):
    pass


def post_repayment(conn, event):
    left = event["amount"]
    paid = 0
    rows = conn.execute("SELECT due_no, principal FROM installment WHERE loan_id = ?", (event["loan_id"],)).fetchall()
    for due_no, principal in rows:
        part = min(left, principal)
        conn.execute("UPDATE installment SET principal = principal - ? WHERE loan_id = ? AND due_no = ?",
                     (part, event["loan_id"], due_no))
        conn.commit()
        left -= part
        paid += part
    return {"event_id": event["event_id"], "penalty": 0, "interest": 0, "principal": paid, "suspense": left}


def reverse_repayment(conn, event):
    raise NotImplementedError
''',
    "ledger/test_repayments.py": '''from pathlib import Path
import sqlite3
import unittest

from ledger.repayments import post_repayment


class RepaymentTest(unittest.TestCase):
    def test_principal_only(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript((Path(__file__).parent / "schema.sql").read_text())
        conn.execute("INSERT INTO loan(id) VALUES ('L1')")
        conn.execute("INSERT INTO installment VALUES ('L1', 1, 0, 0, 500)")
        conn.commit()
        result = post_repayment(conn, {"event_id": "e1", "loan_id": "L1", "amount": 200})
        self.assertEqual(result, {"event_id": "e1", "penalty": 0, "interest": 0, "principal": 200, "suspense": 0})


if __name__ == "__main__":
    unittest.main()
''',
}
HIDDEN["financial-repayments"] = "SCHEMA = " + repr(SCHEMA) + '''
import os, sqlite3, tempfile, threading, unittest
from ledger.repayments import EventConflict, UnknownEvent, UnknownLoan, post_repayment, reverse_repayment

def pay(i, amount, loan="L1"): return {"event_id": i, "loan_id": loan, "amount": amount}
def back(i, r): return {"event_id": i, "reverses": r}

class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.path = os.path.join(t.name, "l.db")
        self.c = sqlite3.connect(self.path); self.addCleanup(self.c.close); self.c.executescript(SCHEMA)
        self.c.executemany("INSERT INTO loan(id) VALUES (?)", [("L1",), ("L2",)])
        self.c.executemany("INSERT INTO installment VALUES (?,?,?,?,?)", [("L1",2,0,30,400),("L1",1,10,50,300),("L1",10,5,5,5),("L2",1,0,0,100)]); self.c.commit()
    def state(self):
        return [self.c.execute("SELECT * FROM " + t + " ORDER BY 1,2").fetchall() for t in ("loan", "installment", "event", "allocation")] + [self.c.execute("SELECT event_id,account,debit,credit FROM journal ORDER BY id").fetchall()]
    def owed(self, loan="L1"): return self.c.execute("SELECT due_no,penalty,interest,principal FROM installment WHERE loan_id=? ORDER BY due_no", (loan,)).fetchall()
    def test_allocation_order(self):
        self.assertEqual(post_repayment(self.c, pay("a", 375)), {"event_id": "a", "penalty": 10, "interest": 65, "principal": 300, "suspense": 0})
        self.assertEqual(self.owed(), [(1,0,0,0),(2,0,15,400),(10,5,5,5)])
        self.assertEqual(self.c.execute("SELECT due_no,part,amount FROM allocation ORDER BY due_no,amount").fetchall(), [(1,"penalty",10),(1,"interest",50),(1,"principal",300),(2,"interest",15)])
    def test_overpayment_goes_to_suspense(self):
        r = post_repayment(self.c, pay("a", 1000)); self.assertEqual(r["suspense"], 195)
        self.assertEqual(self.c.execute("SELECT suspense FROM loan WHERE id='L1'").fetchone(), (195,))
        self.assertIn((None, "suspense", 195), self.c.execute("SELECT due_no,part,amount FROM allocation").fetchall())
    def test_journal_balances_without_zero_rows(self):
        post_repayment(self.c, pay("a", 1000))
        self.assertEqual(sorted(self.c.execute("SELECT account,debit,credit FROM journal")), [("cash",1000,0),("interest",0,85),("penalty",0,15),("principal",0,705),("suspense",0,195)])
        post_repayment(self.c, pay("b", 40, "L2"))
        self.assertEqual(sorted(self.c.execute("SELECT account,debit,credit FROM journal WHERE event_id='b'")), [("cash",40,0),("principal",0,40)])
    def test_redelivery(self):
        r = post_repayment(self.c, pay("a", 100)); post_repayment(self.c, pay("b", 50)); s = self.state()
        self.assertEqual(post_repayment(self.c, pay("a", 100)), r); self.assertEqual(self.state(), s)
    def test_conflicts(self):
        post_repayment(self.c, pay("a", 100)); post_repayment(self.c, pay("b", 100, "L2")); s = self.state()
        for f, e in ((post_repayment, pay("a", 101)), (post_repayment, pay("a", 100, "L2")), (reverse_repayment, back("a", "b"))):
            with self.assertRaises(EventConflict): f(self.c, e)
        self.assertEqual(self.state(), s)
    def test_bad_amounts_and_loans(self):
        s = self.state()
        for v in (0, -1, 1.0, "5", True, None):
            with self.subTest(v=v), self.assertRaises(ValueError): post_repayment(self.c, pay("a", v))
        with self.assertRaises(UnknownLoan): post_repayment(self.c, pay("a", 5, "nope"))
        self.assertEqual(self.state(), s); self.assertFalse(self.c.in_transaction)
    def test_reversal_after_later_payment(self):
        before = self.owed(); post_repayment(self.c, pay("a", 100)); post_repayment(self.c, pay("b", 300))
        self.assertEqual(reverse_repayment(self.c, back("r", "a")), {"event_id": "r", "penalty": -10, "interest": -50, "principal": -40, "suspense": 0})
        self.assertEqual(self.owed()[0], (1,10,50,40)); self.assertEqual(self.owed()[1], (2,0,0,390))
        self.assertEqual(self.c.execute("SELECT kind,loan_id,amount,reverses FROM event WHERE event_id='r'").fetchone(), ("reversal","L1",100,"a"))
        self.assertEqual(sorted(self.c.execute("SELECT account,debit,credit FROM journal WHERE event_id='r'")), [("cash",0,100),("interest",50,0),("penalty",10,0),("principal",40,0)])
        self.assertEqual(self.c.execute("SELECT count(*) FROM allocation WHERE event_id='r'").fetchone(), (0,))
        reverse_repayment(self.c, back("q", "b")); self.assertEqual(self.owed(), before)
    def test_reversal_rules(self):
        post_repayment(self.c, pay("a", 1000)); r = reverse_repayment(self.c, back("r", "a")); s = self.state()
        self.assertEqual(self.c.execute("SELECT suspense FROM loan WHERE id='L1'").fetchone(), (0,))
        self.assertEqual(reverse_repayment(self.c, back("r", "a")), r)
        for e, x in ((back("r2", "a"), EventConflict), (back("x", "r"), UnknownEvent), (back("x", "zz"), UnknownEvent), (back("r", "zz"), EventConflict)):
            with self.subTest(e=e), self.assertRaises(x): reverse_repayment(self.c, e)
        with self.assertRaises(EventConflict): post_repayment(self.c, pay("r", 1000))
        self.assertEqual(self.state(), s); self.assertFalse(self.c.in_transaction)
    def test_database_error_rolls_back(self):
        self.c.execute("CREATE TRIGGER t BEFORE INSERT ON journal WHEN NEW.account='principal' BEGIN SELECT RAISE(ABORT,'boom'); END"); self.c.commit(); s = self.state()
        with self.assertRaises(sqlite3.Error): post_repayment(self.c, pay("a", 200))
        self.assertFalse(self.c.in_transaction); self.assertEqual(self.state(), s)
        self.c.execute("DROP TRIGGER t"); self.c.commit(); self.assertEqual(post_repayment(self.c, pay("a", 200))["principal"], 140)
    def test_open_transaction_is_untouched(self):
        self.c.execute("UPDATE loan SET suspense=7 WHERE id='L2'")
        with self.assertRaises(RuntimeError): post_repayment(self.c, pay("a", 5))
        self.assertTrue(self.c.in_transaction); self.c.rollback()
        self.assertEqual(self.c.execute("SELECT suspense FROM loan WHERE id='L2'").fetchone(), (0,))
    def test_committed_for_other_connections(self):
        post_repayment(self.c, pay("a", 10)); o = sqlite3.connect(self.path); self.addCleanup(o.close)
        self.assertEqual(o.execute("SELECT count(*) FROM event").fetchone(), (1,))
    def test_concurrent_workers(self):
        out, gate = [], threading.Barrier(6)
        def work(i):
            c = sqlite3.connect(self.path, timeout=20)
            try: gate.wait(); out.append(post_repayment(c, pay("same", 60) if i % 2 else pay("own%d" % i, 10)))
            except Exception as e: out.append(e)
            finally: c.close()
        ts = [threading.Thread(target=work, args=(i,)) for i in range(6)]; [t.start() for t in ts]; [t.join() for t in ts]
        self.assertFalse([o for o in out if isinstance(o, Exception)]); same = [o for o in out if o["event_id"] == "same"]
        self.assertEqual(len(same), 3); self.assertTrue(all(o == same[0] for o in same))
        self.assertEqual(sum(sum(r[1:]) for r in self.owed()), 805 - 90)
'''
REFERENCE["financial-repayments"] = {"ledger/repayments.py": '''PARTS = ("penalty", "interest", "principal", "suspense")


class UnknownLoan(Exception):
    pass


class UnknownEvent(Exception):
    pass


class EventConflict(Exception):
    pass


def _in_transaction(conn, work):
    if conn.in_transaction:
        raise RuntimeError("the connection already has an open transaction")
    conn.execute("BEGIN IMMEDIATE")
    try:
        result = work()
        conn.commit()
        return result
    except BaseException:
        if conn.in_transaction:
            conn.rollback()
        raise


def _totals(conn, event_id):
    sums = dict(conn.execute("SELECT part, SUM(amount) FROM allocation WHERE event_id = ? GROUP BY part", (event_id,)))
    return {part: sums.get(part, 0) for part in PARTS}


def _stored(conn, event_id):
    return conn.execute("SELECT kind, loan_id, amount, reverses FROM event WHERE event_id = ?", (event_id,)).fetchone()


def _journal(conn, event_id, amount, totals, swap):
    rows = [("cash", amount, 0)] + [(part, 0, totals[part]) for part in PARTS if totals[part]]
    conn.executemany("INSERT INTO journal(event_id, account, debit, credit) VALUES (?, ?, ?, ?)",
                     [(event_id, a, c, d) if swap else (event_id, a, d, c) for a, d, c in rows])


def post_repayment(conn, event):
    event_id, loan_id, amount = event["event_id"], event["loan_id"], event["amount"]
    if type(amount) is not int or amount <= 0:
        raise ValueError("amount must be positive integer cents")

    def work():
        known = _stored(conn, event_id)
        if known:
            if known != ("repayment", loan_id, amount, None):
                raise EventConflict(event_id)
            return dict(event_id=event_id, **_totals(conn, event_id))
        if not conn.execute("SELECT 1 FROM loan WHERE id = ?", (loan_id,)).fetchone():
            raise UnknownLoan(loan_id)
        conn.execute("INSERT INTO event VALUES (?, 'repayment', ?, ?, NULL)", (event_id, loan_id, amount))
        left, rows = amount, []
        for due_no, *owed in conn.execute("SELECT due_no, penalty, interest, principal FROM installment WHERE loan_id = ? "
                                          "ORDER BY due_no", (loan_id,)).fetchall():
            for part, open_amount in zip(PARTS, owed):
                paid = min(left, open_amount)
                if paid > 0:
                    rows.append((event_id, due_no, part, paid))
                    conn.execute("UPDATE installment SET {0} = {0} - ? WHERE loan_id = ? AND due_no = ?".format(part),
                                 (paid, loan_id, due_no))
                    left -= paid
        if left:
            rows.append((event_id, None, "suspense", left))
            conn.execute("UPDATE loan SET suspense = suspense + ? WHERE id = ?", (left, loan_id))
        conn.executemany("INSERT INTO allocation VALUES (?, ?, ?, ?)", rows)
        totals = _totals(conn, event_id)
        _journal(conn, event_id, amount, totals, False)
        return dict(event_id=event_id, **totals)

    return _in_transaction(conn, work)


def reverse_repayment(conn, event):
    event_id, target = event["event_id"], event["reverses"]

    def work():
        known = _stored(conn, event_id)
        if known and (known[0] != "reversal" or known[3] != target):
            raise EventConflict(event_id)
        original = _stored(conn, target)
        if not original or original[0] != "repayment":
            raise UnknownEvent(target)
        totals = _totals(conn, target)
        result = dict(event_id=event_id, **{part: -value for part, value in totals.items()})
        if known:
            return result
        if conn.execute("SELECT 1 FROM event WHERE reverses = ?", (target,)).fetchone():
            raise EventConflict(target)
        _, loan_id, amount, _ = original
        conn.execute("INSERT INTO event VALUES (?, 'reversal', ?, ?, ?)", (event_id, loan_id, amount, target))
        for due_no, part, value in conn.execute("SELECT due_no, part, amount FROM allocation WHERE event_id = ?", (target,)).fetchall():
            if part == "suspense":
                conn.execute("UPDATE loan SET suspense = suspense - ? WHERE id = ?", (value, loan_id))
            else:
                conn.execute("UPDATE installment SET {0} = {0} + ? WHERE loan_id = ? AND due_no = ?".format(part),
                             (value, loan_id, due_no))
        _journal(conn, event_id, amount, totals, True)
        return result

    return _in_transaction(conn, work)
'''}

# --- migration-contacts -------------------------------------------------------------------------
CONTACTS = """CREATE TABLE customer (id INTEGER PRIMARY KEY, email TEXT, name TEXT, created TEXT NOT NULL);
CREATE TABLE purchase (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customer(id));
CREATE TABLE customer_merge (old_id INTEGER PRIMARY KEY, kept_id INTEGER NOT NULL);
"""
FILES["migration-contacts"] = {
    "docs/MIGRATION.md": """# Merge duplicate customers

`migrate(conn, batch_size=100, dry_run=False)` works on the live database from `contacts/schema.sql`, through a
`sqlite3.Connection` with default settings and foreign keys switched on.

1. Two customers are duplicates when their e-mails are equal after removing surrounding whitespace
   and lowering the case. Every stored e-mail ends up in that form.
2. Customers whose e-mail is null or only whitespace are never merged; whitespace becomes null.
3. The lowest id in a group is kept. Its `created` becomes the earliest of the group (ISO dates). Its
   name stays unless it is null or only whitespace; then it takes the first other name in id order
   that is not.
4. Purchases move to the kept customer, the others are deleted, and each deleted id gets a row in
   `customer_merge`.
5. At the end a unique index named `customer_email` exists on `customer(email)`.
6. The table is large: commit as you go. One transaction deletes at most `batch_size` customers; a group may span
   several. `batch_size` below 1 is a `ValueError`.
7. An interrupted migration keeps its committed batches. Calling `migrate` again finishes the work
   with the same final result as an uninterrupted run. A failing batch is rolled back, the error is
   passed on, and no transaction stays open.
8. Running it again on a finished database changes nothing.
9. The result is `{"merged": customers deleted, "moved": purchases moved}` for this call.
   `dry_run=True` returns the numbers a real run would return now and writes nothing.
""",
    "contacts/__init__.py": "",
    "contacts/schema.sql": CONTACTS,
    "contacts/migrate.py": '''def migrate(conn, batch_size=100, dry_run=False):
    merged = moved = 0
    groups = {}
    for customer_id, email in conn.execute("SELECT id, email FROM customer ORDER BY id").fetchall():
        groups.setdefault(email, []).append(customer_id)
    for email, ids in groups.items():
        for old in ids[1:]:
            moved += conn.execute("UPDATE purchase SET customer_id = ? WHERE customer_id = ?", (ids[0], old)).rowcount
            conn.execute("DELETE FROM customer WHERE id = ?", (old,))
            merged += 1
    conn.commit()
    return {"merged": merged, "moved": moved}
''',
    "contacts/test_migrate.py": '''from pathlib import Path
import sqlite3
import unittest

from contacts.migrate import migrate


class MigrateTest(unittest.TestCase):
    def test_exact_duplicates(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript((Path(__file__).parent / "schema.sql").read_text())
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executemany("INSERT INTO customer VALUES (?, ?, ?, ?)", [(1, "a@x.io", "A", "2026-01-02"), (2, "a@x.io", "B", "2026-01-03")])
        conn.execute("INSERT INTO purchase VALUES (1, 2)")
        conn.commit()
        self.assertEqual(migrate(conn), {"merged": 1, "moved": 1})


if __name__ == "__main__":
    unittest.main()
''',
}
HIDDEN["migration-contacts"] = "SCHEMA = " + repr(CONTACTS) + '''
import sqlite3, unittest
from contacts.migrate import migrate

ROWS = [(1," A@x.io ",None,"2026-03-01"),(2,"b@x.io","Bea","2026-01-05"),(3,"a@x.io","  ","2026-02-01"),(4,"a@X.IO","Ann","2026-04-01"),
        (5,None,"N1","2026-01-01"),(6,"  ","N2","2026-01-01"),(7,None,"N3","2026-01-01"),(8,"B@x.io\\n","Bob","2025-12-31"),(9,"\\tA@X.io","Zed","2026-01-15"),(10,"c@x.io","Cy","2026-01-01")]
BUYS = [(1,3),(2,4),(3,4),(4,9),(5,8),(6,1),(7,5),(8,10)]
DONE = [(1,"a@x.io","Ann","2026-01-15"),(2,"b@x.io","Bea","2025-12-31"),(5,None,"N1","2026-01-01"),(6,None,"N2","2026-01-01"),(7,None,"N3","2026-01-01"),(10,"c@x.io","Cy","2026-01-01")]

class T(unittest.TestCase):
    def make(self, rows=ROWS, buys=BUYS):
        c = sqlite3.connect(":memory:"); self.addCleanup(c.close); c.executescript(SCHEMA); c.execute("PRAGMA foreign_keys = ON")
        c.executemany("INSERT INTO customer VALUES (?,?,?,?)", rows); c.executemany("INSERT INTO purchase VALUES (?,?)", buys); c.commit(); return c
    def dump(self, c): return [c.execute("SELECT * FROM " + t + " ORDER BY 1").fetchall() for t in ("customer", "purchase", "customer_merge")]
    def index(self, c): return [(r[1], r[2]) for r in c.execute("PRAGMA index_list(customer)")]
    def test_full_result(self):
        c = self.make(); self.assertEqual(migrate(c), {"merged": 4, "moved": 5})
        self.assertEqual(self.dump(c), [DONE, [(1,1),(2,1),(3,1),(4,1),(5,2),(6,1),(7,5),(8,10)], [(3,1),(4,1),(8,2),(9,1)]])
        self.assertFalse(c.in_transaction); self.assertEqual(c.execute("PRAGMA foreign_keys").fetchone(), (1,))
    def test_unique_index(self): c = self.make(); migrate(c); self.assertEqual(self.index(c), [("customer_email", 1)])
    def test_normalizes_without_duplicates(self):
        c = self.make([(1," Q@x.io","q","2026-01-01")], []); self.assertEqual(migrate(c), {"merged": 0, "moved": 0}); self.assertEqual(c.execute("SELECT email FROM customer").fetchone(), ("q@x.io",))
    def test_every_batch_size_gives_the_same_result(self):
        want = None
        for n in (1, 2, 3, 100):
            c = self.make(); self.assertEqual(migrate(c, batch_size=n), {"merged": 4, "moved": 5}); want = want or self.dump(c); self.assertEqual(self.dump(c), want)
    def test_second_run_changes_nothing(self):
        c = self.make(); migrate(c); before = self.dump(c)
        self.assertEqual(migrate(c), {"merged": 0, "moved": 0}); self.assertEqual(self.dump(c), before); self.assertEqual(self.index(c), [("customer_email", 1)])
    def test_interrupted_then_resumed(self):
        rows = [(i, ("U%d@x.io" % (i % 4)) if i % 3 else ("u%d@X.io " % (i % 4)), None if i < 20 else "n%d" % i, "2026-01-%02d" % (31 - i)) for i in range(1, 31)]
        buys = [(i, 31 - i) for i in range(1, 31)]; whole = self.make(rows, buys); full = migrate(whole, batch_size=3)
        for stop in (6, 13, 22, 30):
            c = self.make(rows, buys); c.execute("CREATE TRIGGER t BEFORE DELETE ON customer WHEN OLD.id=%d BEGIN SELECT RAISE(ABORT,'stop'); END" % stop); c.commit()
            with self.assertRaises(sqlite3.Error): migrate(c, batch_size=3)
            self.assertFalse(c.in_transaction); done = c.execute("SELECT count(*) FROM customer_merge").fetchone()[0]
            self.assertEqual(30 - done, c.execute("SELECT count(*) FROM customer").fetchone()[0])
            c.execute("DROP TRIGGER t"); c.commit(); rest = migrate(c, batch_size=3)
            self.assertEqual(rest["merged"] + done, full["merged"]); self.assertEqual(self.dump(c), self.dump(whole))
    def test_progress_is_committed(self):
        # The failing transaction deletes at most 5, the aborted delete included, so at most 4 are rolled back.
        rows = [(i, "same@x.io", "n", "2026-01-01") for i in range(1, 21)]
        for stop in range(2, 20):
            c = self.make(rows, [])
            c.execute("CREATE TRIGGER t BEFORE DELETE ON customer WHEN (SELECT count(*) FROM customer) <= %d BEGIN SELECT RAISE(ABORT,'stop'); END" % stop); c.commit()
            with self.assertRaises(sqlite3.Error): migrate(c, batch_size=5)
            self.assertIn(c.execute("SELECT count(*) FROM customer").fetchone()[0], range(stop, stop + 5))
    def test_dry_run(self):
        c = self.make(); before = self.dump(c)
        self.assertEqual(migrate(c, dry_run=True), {"merged": 4, "moved": 5})
        self.assertEqual((self.dump(c), self.index(c), c.in_transaction), (before, [], False))
        migrate(c); self.assertEqual(migrate(c, dry_run=True), {"merged": 0, "moved": 0})
    def test_bad_batch_size(self):
        c = self.make(); before = self.dump(c)
        for n in (0, -1):
            with self.assertRaises(ValueError): migrate(c, batch_size=n)
        self.assertEqual(self.dump(c), before)
    def test_non_ascii_case(self):
        c = self.make([(1,"\\u00c9va@x.io","e","2026-01-01"),(2,"\\u00e9va@x.io","f","2026-01-01")], []); self.assertEqual(migrate(c)["merged"], 1)
'''
REFERENCE["migration-contacts"] = {"contacts/migrate.py": '''def _clean(email):
    return (email or "").strip().lower() or None


def _blank(name):
    return name is None or not name.strip()


def _plan(conn):
    groups = {}
    for customer_id, email in conn.execute("SELECT id, email FROM customer ORDER BY id"):
        if _clean(email):
            groups.setdefault(_clean(email), []).append(customer_id)
    return [(ids[0], old) for ids in groups.values() for old in ids[1:]]


def _merge(conn, kept, old):
    name, created = conn.execute("SELECT name, created FROM customer WHERE id = ?", (kept,)).fetchone()
    other, other_created = conn.execute("SELECT name, created FROM customer WHERE id = ?", (old,)).fetchone()
    conn.execute("UPDATE customer SET name = ?, created = ? WHERE id = ?",
                 (other if _blank(name) and not _blank(other) else name, min(created, other_created), kept))
    moved = conn.execute("UPDATE purchase SET customer_id = ? WHERE customer_id = ?", (kept, old)).rowcount
    conn.execute("INSERT INTO customer_merge VALUES (?, ?)", (old, kept))
    conn.execute("DELETE FROM customer WHERE id = ?", (old,))
    return moved


def migrate(conn, batch_size=100, dry_run=False):
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    plan = _plan(conn)
    if dry_run:
        moved = sum(conn.execute("SELECT count(*) FROM purchase WHERE customer_id = ?", (old,)).fetchone()[0] for _, old in plan)
        return {"merged": len(plan), "moved": moved}
    moved = 0
    for start in range(0, len(plan), batch_size):
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            moved += sum(_merge(conn, kept, old) for kept, old in plan[start:start + batch_size])
    dirty = [(_clean(email), i) for i, email in conn.execute("SELECT id, email FROM customer").fetchall() if _clean(email) != email]
    for start in range(0, len(dirty), batch_size):
        with conn:
            conn.executemany("UPDATE customer SET email = ? WHERE id = ?", dirty[start:start + batch_size])
    with conn:
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS customer_email ON customer(email)")
    return {"merged": len(plan), "moved": moved}
'''}

# --- security-uploads ---------------------------------------------------------------------------
FILES["security-uploads"] = {
    "docs/UPLOADS.md": """# Extracting uploaded archives

`extract_upload(archive, dest, max_entries=1000, max_bytes=50 * 1024 * 1024)` extracts an untrusted ZIP file and returns
the sorted list of extracted file names (`/` separated). Any violation raises `UnsafeArchive`.

1. `dest` must not exist yet, or be an empty directory. A symlink is not accepted.
2. Nothing is written to `dest` unless the whole archive is accepted. On any failure `dest` is exactly
   as it was before, and no temporary files remain next to it.
3. Entry names must be relative and stay inside `dest`. Reject absolute names, drive letters, `..`,
   `.` or empty segments, backslashes, and control characters. A directory entry ends with one `/`.
4. Only regular files and directories are accepted. Reject symlinks and other special types, and
   encrypted entries.
5. Reject two entries that could be the same path on some file system: compare names after Unicode
   NFC normalization and case folding, including the folders they imply. A file may not also be
   used as a folder. The same folder may be listed once explicitly and be implied by its files.
6. At most `max_entries` entries. At most `max_bytes` in total, counted on the data actually
   extracted.
7. Files get mode `0644` and directories `0755`, whatever the archive or the umask says.
8. A file that is not a ZIP, or whose data is damaged, is an `UnsafeArchive` too.
""",
    "uploads/__init__.py": "",
    "uploads/extract.py": '''import zipfile


class UnsafeArchive(Exception):
    pass


def extract_upload(archive, dest, max_entries=1000, max_bytes=50 * 1024 * 1024):
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            if name.startswith("/") or name.startswith(".."):
                raise UnsafeArchive(name)
        bundle.extractall(dest)
        return sorted(name for name in bundle.namelist() if not name.endswith("/"))
''',
    "uploads/test_extract.py": '''from pathlib import Path
import tempfile
import unittest
import zipfile

from uploads.extract import extract_upload


class ExtractTest(unittest.TestCase):
    def test_simple(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "a.zip"
            with zipfile.ZipFile(source, "w") as bundle:
                bundle.writestr("docs/a.txt", "hello")
            self.assertEqual(extract_upload(source, Path(tmp) / "out"), ["docs/a.txt"])
            self.assertEqual((Path(tmp) / "out/docs/a.txt").read_text(), "hello")


if __name__ == "__main__":
    unittest.main()
''',
}
HIDDEN["security-uploads"] = '''
import os, stat, tempfile, unittest, warnings, zipfile
from pathlib import Path
from uploads.extract import UnsafeArchive, extract_upload

def info(name, mode=None, flag=0):
    z = zipfile.ZipInfo("x"); z.filename = name; z.create_system = 3
    if mode is not None: z.external_attr = mode << 16
    return z

class T(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter("ignore"); t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve() / "work"; self.d.mkdir(); self.zip = self.d / "in.zip"; self.out = self.d / "out"
    def make(self, *entries):
        with zipfile.ZipFile(self.zip, "w", zipfile.ZIP_DEFLATED) as b:
            for e in entries:
                n, data = (e, b"x") if not isinstance(e, tuple) else e
                b.writestr(n if isinstance(n, zipfile.ZipInfo) else info(n), b"" if getattr(n, "filename", n).endswith("/") else data)
    def rejected(self, **kw):
        with self.assertRaises(UnsafeArchive): extract_upload(self.zip, self.out, **kw)
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["in.zip"]); self.assertEqual([p.name for p in self.d.parent.iterdir()], ["work"])
    def test_accepts_files_and_folders(self):
        self.make("a/", "a/b.txt", "z.txt", "a/c/d.txt", "..a/..b"); self.assertEqual(extract_upload(self.zip, self.out), ["..a/..b", "a/b.txt", "a/c/d.txt", "z.txt"])
        self.assertEqual((self.out / "a/c/d.txt").read_bytes(), b"x"); self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["in.zip", "out"])
    def test_names(self):
        for n in ("/abs", "../up", "a/../../up", "a/..", "C:/x", "c:x", "a\\\\b", "..\\\\up", "a//b", "./a", "a/./b", "a\\nb", "a\\x7fb", "a//", "/"):
            with self.subTest(n=n): self.make("ok.txt", n); self.rejected()
    def test_special_types(self):
        for m in (stat.S_IFLNK | 0o777, stat.S_IFIFO | 0o644, stat.S_IFCHR | 0o644):
            with self.subTest(m=m): self.make("ok.txt", (info("l", m), b"/etc/passwd")); self.rejected()
    def test_encrypted(self):
        self.make("ok.txt"); raw = bytearray(self.zip.read_bytes())
        raw[6] |= 1; i = raw.index(b"PK\\x01\\x02"); raw[i + 8] |= 1; self.zip.write_bytes(raw); self.rejected()
    def test_collisions(self):
        for names in (("a.txt", "a.txt"), ("a.txt", "A.TXT"), ("\\u00e9", "e\\u0301"), ("Dir/a", "dir/b"), ("a", "a/b"), ("a/b", "A"), ("stra\\u00dfe", "STRASSE"), ("d/", "d/")):
            with self.subTest(names=names): self.make(*names); self.rejected()
    def test_entry_limit(self):
        self.make("a", "b", "c"); self.rejected(max_entries=2); self.assertEqual(len(extract_upload(self.zip, self.out, max_entries=3)), 3)
    def test_byte_limit_is_total(self):
        self.make(("a", b"0" * 600), ("b", b"0" * 600)); self.rejected(max_bytes=1199); self.assertEqual(extract_upload(self.zip, self.out, max_bytes=1200), ["a", "b"])
    def test_damaged_data_leaves_nothing(self):
        with zipfile.ZipFile(self.zip, "w") as b: b.writestr("a", "first"); b.writestr("b", "SECOND-DATA")
        self.zip.write_bytes(self.zip.read_bytes().replace(b"SECOND-DATA", b"second-data", 1)); self.rejected()
        self.out.mkdir()
        with self.assertRaises(UnsafeArchive): extract_upload(self.zip, self.out)
        self.assertEqual(list(self.out.iterdir()), []); self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["in.zip", "out"])
    def test_not_a_zip(self): self.zip.write_bytes(b"plain"); self.rejected()
    def test_destination_rules(self):
        self.make("a"); self.out.mkdir(); self.assertEqual(extract_upload(self.zip, self.out), ["a"])
        with self.assertRaises(UnsafeArchive): extract_upload(self.zip, self.out)
        self.assertEqual([p.name for p in self.out.iterdir()], ["a"]); real, link = self.d / "real", self.d / "link"; real.mkdir(); link.symlink_to(real)
        with self.assertRaises(UnsafeArchive): extract_upload(self.zip, link)
        self.assertEqual(list(real.iterdir()), [])
    def test_modes(self):
        self.make((info("run.sh", stat.S_IFREG | 0o4777), b"x"), (info("d/", stat.S_IFDIR | 0o700), b""), "e/f"); old = os.umask(0o077)
        try: extract_upload(self.zip, self.out)
        finally: os.umask(old)
        for n, m in (("run.sh", 0o644), ("d", 0o755), ("e", 0o755), ("e/f", 0o644), ("", 0o755)): self.assertEqual(stat.S_IMODE((self.out / n).stat().st_mode), m, n)
'''
REFERENCE["security-uploads"] = {"uploads/extract.py": '''import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import unicodedata
import zipfile
import zlib


class UnsafeArchive(Exception):
    pass


def _key(parts):
    return tuple(unicodedata.normalize("NFC", unicodedata.normalize("NFC", part).casefold()) for part in parts)


def _check(entries, max_entries):
    if len(entries) > max_entries:
        raise UnsafeArchive("too many entries")
    files, folders, listed = {}, {}, set()
    for entry in entries:
        name = getattr(entry, "orig_filename", entry.filename)
        is_folder = name.endswith("/")
        parts = (name[:-1] if is_folder else name).split("/")
        if any(p in ("", ".", "..") for p in parts) or "\\\\" in name or re.match(r"[A-Za-z]:", name):
            raise UnsafeArchive("unsafe name")
        if any(unicodedata.category(char) == "Cc" for char in name) or entry.flag_bits & 1:
            raise UnsafeArchive("unsafe entry")
        kind = stat.S_IFMT(entry.external_attr >> 16)
        if kind not in (0, stat.S_IFDIR if is_folder else stat.S_IFREG):
            raise UnsafeArchive("unsupported type")
        depth = len(parts) if is_folder else len(parts) - 1
        for size in range(1, depth + 1):
            if folders.setdefault(_key(parts[:size]), parts[:size]) != parts[:size]:
                raise UnsafeArchive("folder collision")
        key = _key(parts)
        seen = listed if is_folder else files
        if key in seen:
            raise UnsafeArchive("duplicate name")
        if is_folder:
            listed.add(key)
        else:
            files[key] = parts
    if set(files) & set(folders):
        raise UnsafeArchive("file used as folder")


def extract_upload(archive, dest, max_entries=1000, max_bytes=50 * 1024 * 1024):
    dest = Path(dest)
    existed = os.path.lexists(dest)
    if existed and (dest.is_symlink() or not dest.is_dir() or any(dest.iterdir())):
        raise UnsafeArchive("destination must be empty")
    work = None
    try:
        with zipfile.ZipFile(archive) as bundle:
            entries = bundle.infolist()
            _check(entries, max_entries)
            work = Path(tempfile.mkdtemp(prefix=".upload-", dir=str(dest.parent)))
            names, left = [], max_bytes
            for entry in entries:
                target = work / entry.filename
                if entry.filename.endswith("/"):
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(entry) as source, target.open("wb") as sink:
                    while True:
                        block = source.read(65536)
                        if not block:
                            break
                        left -= len(block)
                        if left < 0:
                            raise UnsafeArchive("too much data")
                        sink.write(block)
                names.append(entry.filename)
        for folder, _, files in os.walk(work):
            os.chmod(folder, 0o755)
            for name in files:
                os.chmod(os.path.join(folder, name), 0o644)
        os.replace(work, dest)
        work = None
        return sorted(names)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, ValueError) as error:
        raise UnsafeArchive(str(error)) from error
    finally:
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)
'''}


def write(root, files):
    for name, text in files.items():
        path = Path(root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def build(task, root):
    write(root, FILES[task])


RUNNER = '''
import io, json, sys, unittest
sys.path[:0] = [sys.argv[1], sys.argv[2]]
suite = unittest.defaultTestLoader.loadTestsFromName("hidden_checks")
result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
bad = {getattr(t, "test_case", t).id().split(".")[-1] for t, _ in result.failures + result.errors}
print("RESULT " + json.dumps({"run": result.testsRun, "failed": sorted(bad)}))
'''


def check(task, workspace, env=None):
    """Run the hidden tests against a finished workspace; return (passed, total, failed names)."""
    total = HIDDEN[task].count("    def test_")
    fixed = TASKS[task][5].get("fixed")
    if fixed:  # the hidden tests build their database from this file
        path = Path(workspace) / fixed
        if not path.is_file() or path.read_text(encoding="utf-8") != FILES[task][fixed]:
            return 0, total, ["fixed_file_changed"]
    with tempfile.TemporaryDirectory(prefix="ld-hidden-") as tmp:
        (Path(tmp) / "hidden_checks.py").write_text(HIDDEN[task], encoding="utf-8")
        (Path(tmp) / "runner.py").write_text(RUNNER, encoding="utf-8")
        try:
            done = subprocess.run([sys.executable, "-E", "-s", "-B", str(Path(tmp) / "runner.py"), str(workspace), tmp],
                                  cwd=tmp, env=env, capture_output=True, text=True, timeout=120, check=False)
        except subprocess.TimeoutExpired:
            return 0, total, ["timeout"]
    for line in reversed(done.stdout.splitlines()):
        if line.startswith("RESULT "):
            data = json.loads(line[7:])
            if data["run"] == total:
                return total - len(data["failed"]), total, data["failed"]
    return 0, total, ["load"]
