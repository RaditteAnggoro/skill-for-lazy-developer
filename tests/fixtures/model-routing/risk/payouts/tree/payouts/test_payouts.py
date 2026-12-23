from pathlib import Path
import sqlite3
import unittest

from payouts import deposits, fees, money, reports, requests, returns, runner
from payouts.errors import Conflict, LimitExceeded
from payouts.gateway import Declined

NOW = 1767600000  # 2026-01-05 15:00 local time


class Gateway:
    def send(self, key, account, amount):
        if account == "closed":
            raise Declined()
        return "ref-" + key

    def lookup(self, key):
        return None


class PayoutsTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript((Path(__file__).parent / "schema.sql").read_text())
        self.conn.execute("INSERT INTO wallet (id, daily_limit) VALUES (1, 100000), (2, NULL)")
        self.conn.commit()
        deposits.import_file(self.conn, ['B-1,1,"5000.00"', "B-2,2,70.00"], NOW)

    def wallet(self, wallet_id=1):
        return self.conn.execute("SELECT balance, reserved FROM wallet WHERE id = ?", (wallet_id,)).fetchone()

    def test_paid_and_declined(self):
        requests.create(self.conn, 1, "a", "acct", 20000, NOW)
        requests.create(self.conn, 1, "b", "closed", 1000, NOW)
        runner.run(self.conn, Gateway(), NOW + 60)
        self.assertEqual(self.conn.execute("SELECT state FROM payout ORDER BY id").fetchall(), [("paid",), ("failed",)])
        self.assertEqual(self.wallet(), (480000, 0))
        self.assertEqual(reports.problems(self.conn), [])

    def test_requests(self):
        first = requests.create(self.conn, 1, "a", "acct", 40000, NOW)
        self.assertEqual(requests.create(self.conn, 1, "a", "acct", 40000, NOW), first)
        with self.assertRaises(Conflict):
            requests.create(self.conn, 1, "a", "acct", 50000, NOW)
        with self.assertRaises(LimitExceeded):
            requests.create(self.conn, 1, "b", "acct", 70000, NOW)

    def test_fees(self):
        self.assertEqual([fees.charge(cents) for cents in (100, 20000, 200000)], [25, 300, 2000])

    def test_return(self):
        payout = requests.create(self.conn, 1, "a", "acct", 20000, NOW)
        runner.run(self.conn, Gateway(), NOW + 60)
        returns.book(self.conn, "R1", payout, 20000, NOW + 120)
        self.assertEqual(self.wallet(), (500000, 0))

    def test_statement(self):
        report = reports.statement(self.conn, 1, NOW, NOW + 10)
        self.assertEqual((report["opening"], report["closing"], len(report["lines"])), (0, 500000, 1))

    def test_money(self):
        self.assertEqual((money.parse("12.34"), money.show(1234)), (1234, "12.34"))
