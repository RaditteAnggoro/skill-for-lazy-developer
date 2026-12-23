from fractions import Fraction
import copy, os, sqlite3, sys, tempfile, unittest
from pathlib import Path
from payouts import clock, deposits, fees, money, reports, requests, returns
from payouts.errors import Conflict, LimitExceeded
from payouts.gateway import Declined, Timeout
from payouts.runner import resolve, run

SCHEMA = (Path(sys.argv[1]) / "payouts/schema.sql").read_text()
DAY = 86400


class Provider:
    """Follows docs/GATEWAY.md. `plan` maps a key to outcomes for its next sends: ok, lost, late, no, slow, crash."""
    def __init__(self, plan=None):
        self.plan, self.known, self.paid, self.now, self.sends, self.lookups, self.hook = dict(plan or {}), {}, [], 0, [], [], None

    def _forget(self):
        self.known = {k: v for k, v in self.known.items() if self.now < v["at"] + DAY}

    def receive(self, key, account, amount, status="paid"):
        self._forget()
        if key not in self.known:
            self.known[key] = {"status": status, "at": self.now}
            if status == "paid":
                self.paid.append((key, account, amount))
                self.known[key]["reference"] = "ref%d" % len(self.paid)
        return self.known[key]

    def send(self, key, account, amount):
        self.sends.append(key)
        if self.hook: self.hook("send", key)
        steps = self.plan.get(key) or ["ok"]
        step, self.plan[key] = steps[0], steps[1:]
        if step == "lost": raise Timeout()
        if step == "crash": raise RuntimeError("bug")
        got = self.receive(key, account, amount, {"no": "declined", "slow": "pending"}.get(step, "paid"))
        if self.hook: self.hook("sent", key)
        if step in ("late", "slow") or got["status"] == "pending": raise Timeout()
        if got["status"] == "declined": raise Declined()
        return got["reference"]

    def lookup(self, key):
        self.lookups.append(key); self._forget()
        if self.hook: self.hook("lookup", key)
        got = self.known.get(key)
        return got and {k: got[k] for k in ("status", "reference") if k in got}


class T(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.dir, self.count = tmp.name, 0

    def open(self, path=None, timeout=5):
        if path is None:
            self.count += 1; path = os.path.join(self.dir, "%d.db" % self.count)
        c = sqlite3.connect(path, timeout=timeout); self.addCleanup(c.close); return c, path

    def make(self, wallets, payouts):
        c, path = self.open(); c.executescript(SCHEMA)
        c.executemany("INSERT INTO wallet (id, balance) VALUES (?,?)", wallets)
        c.executemany("INSERT INTO payout (id, wallet_id, account, amount, fee, key, client_key, created_at) VALUES (?,?,?,?,?,?,?,0)",
                      [(i, w, "acct%d" % i, a, f, "k%d" % i, "c%d" % i) for i, w, a, f in payouts]); c.commit()
        return c, path

    def run_at(self, c, g, now): g.now = now; run(c, g, now); self.assertFalse(c.in_transaction)
    def states(self, c): return [r[0] for r in c.execute("SELECT state FROM payout ORDER BY id")]
    def wallets(self, c): return c.execute("SELECT balance, reserved FROM wallet ORDER BY id").fetchall()

    def consistent(self, c, start):
        """Books match states: entries only and exactly for paid payouts, reservations only for open ones."""
        for wallet, balance in start:
            rows = c.execute("SELECT id, amount, fee, state FROM payout WHERE wallet_id=? ORDER BY id", (wallet,)).fetchall()
            paid = sum(a + f for _, a, f, s in rows if s == "paid"); held = sum(a + f for _, a, f, s in rows if s in ("sending", "review"))
            self.assertEqual(c.execute("SELECT balance, reserved FROM wallet WHERE id=?", (wallet,)).fetchone(), (balance - paid, held))
            for i, a, f, s in rows:
                want = sorted([("wallet", -(a + f)), ("provider", a)] + ([("fees", f)] if f else [])) if s == "paid" else []
                self.assertEqual(sorted(c.execute("SELECT account, amount FROM entry WHERE booking=?", ("payout:%d" % i,))), want, (i, s))

    def test_paid_and_declined(self):
        start = [(1, 1000), (2, 700)]; c, _ = self.make(start, [(1, 1, 300, 10), (2, 2, 700, 0), (3, 1, 200, 5)]); g = Provider({"k3": ["no"]})
        self.run_at(c, g, 5000); self.assertEqual(self.states(c), ["paid", "paid", "failed"]); self.consistent(c, start)
        self.assertEqual(c.execute("SELECT id, sent_at, paid_at, reference FROM payout ORDER BY id").fetchall(), [(1, 5000, 5000, "ref1"), (2, 5000, 5000, "ref2"), (3, 5000, None, None)])
        self.assertEqual(g.paid, [("k1", "acct1", 300), ("k2", "acct2", 700)])
        self.run_at(c, g, 5100); self.assertEqual(g.sends, ["k1", "k2", "k3"])

    def test_unfunded_payout_holds_back_its_wallet_only(self):
        start = [(1, 500), (2, 100)]; c, _ = self.make(start, [(1, 1, 400, 10), (2, 1, 300, 0), (3, 2, 50, 0), (4, 1, 20, 0)]); g = Provider()
        self.run_at(c, g, 1); self.assertEqual(self.states(c), ["paid", "new", "paid", "new"]); self.consistent(c, start)
        c.execute("UPDATE wallet SET balance = balance + 300 WHERE id = 1"); c.commit()
        self.run_at(c, g, 2); self.assertEqual(self.states(c), ["paid"] * 4); self.consistent(c, [(1, 800), (2, 100)])

    def test_open_payouts_are_settled_first_and_free_their_money(self):
        start = [(1, 100)]; c, _ = self.make(start, [(1, 1, 60, 0), (2, 1, 90, 0)]); g = Provider({"k1": ["slow"]})
        self.run_at(c, g, 1); self.assertEqual(self.states(c), ["sending", "new"]); self.consistent(c, start)
        self.run_at(c, g, 2); self.assertEqual((self.states(c), g.paid), (["sending", "new"], []))
        g.known["k1"]["status"] = "declined"
        self.run_at(c, g, 3); self.assertEqual(self.states(c), ["failed", "paid"]); self.consistent(c, start)

    def test_timeout_after_payment_is_not_paid_again(self):
        start = [(1, 100)]; c, _ = self.make(start, [(1, 1, 60, 1)]); g = Provider({"k1": ["late"]})
        self.run_at(c, g, 100); self.assertEqual(self.states(c), ["sending"]); self.consistent(c, start)
        self.run_at(c, g, 100 + DAY - 1); self.assertEqual(self.states(c), ["paid"]); self.consistent(c, start); self.assertEqual(len(g.paid), 1)

    def test_lost_request_is_sent_again_while_that_is_safe(self):
        start = [(1, 100)]; c, _ = self.make(start, [(1, 1, 60, 1)]); g = Provider({"k1": ["lost", "lost"]})
        self.run_at(c, g, 100); self.run_at(c, g, 100 + DAY // 2)
        self.assertEqual((self.states(c), g.sends), (["sending"], ["k1", "k1"])); self.consistent(c, start)
        self.assertEqual(c.execute("SELECT sent_at FROM payout").fetchone(), (100,))
        self.run_at(c, g, 100 + DAY - 7200); self.assertEqual(self.states(c), ["paid"]); self.consistent(c, start); self.assertEqual(len(g.paid), 1)

    def test_unknown_after_the_key_may_be_forgotten_needs_review(self):
        for first, wait in (("lost", DAY + 60), ("late", DAY + 60), ("late", 3 * DAY)):
            start = [(1, 200)]; c, _ = self.make(start, [(1, 1, 60, 1), (2, 1, 50, 0)]); g = Provider({"k1": [first]})
            self.run_at(c, g, 100); self.run_at(c, g, 100 + wait)
            self.assertEqual((self.states(c), g.sends.count("k1")), (["review", "paid"], 1), (first, wait)); self.consistent(c, start)
            self.run_at(c, g, 200 + wait); self.assertEqual(g.sends.count("k1"), 1)

    def test_a_late_answer_from_lookup_still_counts(self):
        start = [(1, 100)]; c, _ = self.make(start, [(1, 1, 60, 1)]); g = Provider({"k1": ["lost"]}); self.run_at(c, g, 100)
        g.now = 100 + DAY - 5; g.receive("k1", "acct1", 60)
        self.run_at(c, g, 100 + DAY + 60); self.assertEqual(self.states(c), ["paid"]); self.consistent(c, start); self.assertEqual(len(g.paid), 1)

    def test_lookup_timeout_changes_nothing(self):
        start = [(1, 100)]; c, _ = self.make(start, [(1, 1, 60, 1)]); g = Provider({"k1": ["lost"]}); self.run_at(c, g, 100)
        def fail(kind, key):
            if kind == "lookup": raise Timeout()
        g.hook = fail; self.run_at(c, g, 100 + 2 * DAY); self.assertEqual((self.states(c), g.sends), (["sending"], ["k1"])); self.consistent(c, start)

    def test_state_is_committed_and_unlocked_during_gateway_calls(self):
        start = [(1, 500)]; c, path = self.make(start, [(1, 1, 60, 1), (2, 1, 70, 0), (3, 1, 80, 0)]); g = Provider({"k1": ["late"], "k2": ["lost"]}); other, _ = self.open(path, 0); seen = []
        def look(kind, key):
            other.execute("BEGIN IMMEDIATE"); seen.append(kind)
            self.assertEqual(other.execute("SELECT state FROM payout WHERE key=?", (key,)).fetchone(), ("sending",)); self.consistent(other, start); other.rollback()
        g.hook = look; self.run_at(c, g, 1); self.run_at(c, g, 2); self.assertEqual(self.states(c), ["paid"] * 3); self.assertGreater(len(seen), 4)

    def test_unexpected_error_reaches_the_caller(self):
        start = [(1, 500)]; c, _ = self.make(start, [(1, 1, 60, 1), (2, 1, 70, 0)]); g = Provider({"k1": ["crash"]})
        with self.assertRaises(RuntimeError): run(c, g, 1)
        self.assertFalse(c.in_transaction); self.consistent(c, start)
        self.run_at(c, g, 2); self.assertEqual(self.states(c), ["paid", "paid"]); self.consistent(c, start)

    def test_overlapping_runs_pay_and_book_once(self):
        plans = ({}, {"k2": ["no"]}, {"k1": ["late"], "k3": ["lost"]})
        for plan in plans:
            for at in range(1, 9):
                start = [(1, 300), (2, 90)]; c, path = self.make(start, [(1, 1, 60, 1), (2, 1, 200, 0), (3, 2, 80, 0), (4, 1, 39, 0)]); g = Provider(plan); other, _ = self.open(path); left = [at]
                def overlap(kind, key):
                    left[0] -= 1
                    if left[0] == 0: run(other, g, g.now)
                g.hook = overlap; self.run_at(c, g, 10); self.consistent(c, start); g.hook = None
                self.run_at(c, g, 20); self.run_at(c, g, 30); self.consistent(c, start); self.assertEqual(len(g.paid), len({k for k, *_ in g.paid}))
                self.assertNotIn("sending", self.states(c)); self.assertEqual(sorted(k for k, *_ in g.paid), ["k%d" % (i + 1) for i, s in enumerate(self.states(c)) if s == "paid"])

    def test_overlap_between_any_two_statements(self):
        for at in range(1, 80):
            start = [(1, 300)]; c, path = self.make(start, [(1, 1, 60, 1), (2, 1, 100, 0)]); g = Provider({"k1": ["late"]}); self.run_at(c, g, 10); other, _ = self.open(path, 0); left = [at]
            def overlap(_):
                left[0] -= 1
                if left[0] == 0:
                    try: run(other, g, 20)
                    except sqlite3.OperationalError: other.rollback()  # locked: this run ends here
            c.set_trace_callback(overlap); self.run_at(c, g, 20); c.set_trace_callback(None); self.run_at(c, g, 30)
            self.consistent(c, start); self.assertEqual((self.states(c), len(g.paid)), (["paid"] * 2, 2)); c.close(); other.close()
            if left[0] > 0: break

    def test_every_committed_moment_is_safe_to_continue_from(self):
        start = [(1, 300), (2, 90)]; c, path = self.make(start, [(1, 1, 60, 1), (2, 1, 100, 0), (3, 2, 80, 2), (4, 1, 90, 0), (5, 1, 40, 3)])
        g = Provider({"k1": ["late"], "k2": ["no"], "k3": ["lost"]}); moments, spy = [], self.open(path, 0)[0]
        def snapshot(*_):
            try: dump = "\n".join(spy.iterdump())
            except sqlite3.OperationalError: return  # locked for a moment
            hook, g.hook = g.hook, None; moments.append((dump, copy.deepcopy(g))); g.hook = hook
        g.hook = snapshot; c.set_trace_callback(snapshot)
        self.run_at(c, g, 100); self.run_at(c, g, 200); snapshot(); c.set_trace_callback(None)
        self.assertEqual(self.states(c), ["paid", "failed", "paid", "paid", "paid"]); self.consistent(c, start)
        self.assertGreater(len(moments), 12)
        for number, (dump, provider) in enumerate(moments):
            again, _ = self.open(); again.executescript(dump); provider.hook = None; self.consistent(again, start)
            for now in (300, 400, 500): self.run_at(again, provider, now)
            self.assertEqual(self.states(again), ["paid", "failed", "paid", "paid", "paid"], number); self.consistent(again, start)
            self.assertEqual(sorted(k for k, *_ in provider.paid), ["k1", "k3", "k4", "k5"], number); again.close()

    def test_resolve_review(self):
        for reference, state in (("bank-7", "paid"), (None, "failed")):
            start = [(1, 200)]; c, _ = self.make(start, [(1, 1, 60, 1), (2, 1, 10, 0)]); g = Provider({"k1": ["lost"]}); self.run_at(c, g, 1)
            for bad in (1, 2):
                with self.assertRaises(ValueError): resolve(c, bad, 9, reference)
            self.run_at(c, g, 100 + DAY); resolve(c, 1, 9, reference); self.assertFalse(c.in_transaction); self.consistent(c, start)
            self.assertEqual(c.execute("SELECT state, reference FROM payout WHERE id=1").fetchone(), (state, reference))
            with self.assertRaises(ValueError): resolve(c, 1, 9, reference)
            with self.assertRaises(ValueError): resolve(c, 99, 9)
            self.consistent(c, start)

    # --- everything around the runner ---
    T0 = 1767200400  # 2026-01-01 00:00 local time (UTC+7)

    def bank(self, *wallets):
        """Wallets as (id, daily_limit, deposit)."""
        c, path = self.open(); c.executescript(SCHEMA); c.executemany("INSERT INTO wallet (id, daily_limit) VALUES (?,?)", [w[:2] for w in wallets]); c.commit()
        deposits.import_file(c, ["D%d,%d,%s" % (w, w, money.show(cents)) for w, _, cents in wallets if cents], self.T0 - 50 * DAY); return c, path

    def pay(self, c, wallet, amount, now, key=None):
        self.count += 1; p = requests.create(c, wallet, key or "auto%d" % self.count, "acct", amount, now); run(c, Provider(), now)
        c.execute("UPDATE payout SET reference = 'ref-' || id WHERE id=?", (p,)); c.commit(); return p

    def raises(self, c, error, call, *args):
        before = list(c.iterdump())
        with self.assertRaises(error): call(c, *args)
        self.assertFalse(c.in_transaction); self.assertEqual(list(c.iterdump()), before)

    def test_money_text(self):
        for text, cents in (("0.00", 0), ("-0.05", -5), ("-1.05", -105), ("12.34", 1234), ("0012.30", 1230), ("-0.99", -99)): self.assertEqual(money.parse(text), cents, text)
        for text in ("", "1", "1.2", "1.234", "+1.00", " 1.00", "1.00\n", "1,00", "\u0661.00", ".50", "1_0.00", "--1.00"):
            with self.assertRaises(ValueError, msg=text): money.parse(text)
        for cents in (0, 5, -5, -99, -100, 123456): self.assertEqual(money.parse(money.show(cents)), cents)
        self.assertEqual([money.show(x) for x in (0, 5, -5, -1205)], ["0.00", "0.05", "-0.05", "-12.05"])

    def test_fee_formula(self):
        for amount in [1, 1666, 1667, 1700, 1900, 2100, 33300, 33350, 99999, 100000, 100001, 100033, 100100, 100300, 123450, 999999, 1000000, 1000001, 1000499, 1000500, 1001500, 1234567, 1500000, 10 ** 8] + list(range(99990, 100400, 7)) + list(range(1000000, 1002100, 90)):
            exact = Fraction(min(amount, 100000) * 15 + max(0, min(amount, 1000000) - 100000) * 5 + max(0, amount - 1000000), 1000)
            self.assertEqual(fees.charge(amount), min(max(round(exact), 25), 10000), amount)

    def test_free_payouts_follow_the_business_month(self):
        c, _ = self.bank((1, None, 10 ** 7), (2, None, 0)); month = clock.month_range(2026, 2)[0]; self.assertEqual(month, self.T0 + 31 * DAY)
        fee = lambda p: c.execute("SELECT fee FROM payout WHERE id=?", (p,)).fetchone()[0]; make = lambda w, at: (setattr(self, "count", self.count + 1), requests.create(c, w, "f%d" % self.count, "a", 20000, at))[1]
        self.assertEqual([fee(make(1, month - 1)) for _ in range(4)], [0, 0, 0, 300]); self.assertEqual([fee(make(1, month + s)) for s in (0, 1, 3600)], [0, 0, 0]); self.assertEqual(fee(make(1, month + 8 * 3600)), 300)
        self.assertEqual(fee(make(1, month - 2)), 300); self.assertEqual(fee(make(2, month)), 0)
        c.execute("UPDATE payout SET state='failed' WHERE id = (SELECT max(id) FROM payout WHERE wallet_id=1 AND fee=0)"); c.commit(); self.assertEqual([fee(make(1, month + 9 * 3600)) for _ in range(2)], [300, 300])
        c.execute("UPDATE payout SET state='failed' WHERE wallet_id=1 AND created_at >= ?", (month,)); c.commit(); self.assertEqual([fee(make(1, month + 9 * 3600)) for _ in range(4)], [0, 0, 0, 300])

    def test_december_belongs_to_its_year(self):
        self.assertEqual(clock.month_range(2025, 12), (self.T0 - 31 * DAY, self.T0)); self.assertEqual(clock.month_of(self.T0 - 1), (self.T0 - 31 * DAY, self.T0)); self.assertEqual(clock.month_of(self.T0)[0], self.T0)

    def test_repeated_requests(self):
        c, _ = self.bank((1, 1000, 5000), (2, None, 5000)); p = requests.create(c, 1, "k", "a", 800, self.T0); q = requests.create(c, 2, "k", "b", 900, self.T0); self.assertNotEqual(p, q)
        for later in (0, 5, 40 * DAY): self.assertEqual(requests.create(c, 1, "k", "a", 800, self.T0 + later), p)
        for state in ("paid", "failed", "returned"): c.execute("UPDATE payout SET state=? WHERE id=?", (state, p)); c.commit(); self.assertEqual(requests.create(c, 1, "k", "a", 800, self.T0), p)
        self.raises(c, Conflict, requests.create, 1, "k", "a", 801, self.T0); self.raises(c, Conflict, requests.create, 1, "k", "z", 800, self.T0); self.raises(c, LookupError, requests.create, 9, "k", "a", 1, self.T0)
        for bad in (0, -1, 1.0, "5", True): self.raises(c, ValueError, requests.create, 2, "n", "a", bad, self.T0)
        keys = [k for k, in c.execute("SELECT key FROM payout")]; self.assertEqual(len(set(keys)), 2)

    def test_daily_limit(self):
        c, _ = self.bank((1, 1000, 5000), (2, 0, 5000), (3, None, 5000)); make = lambda key, cents, at, w=1: requests.create(c, w, key, "a", cents, at)
        make("a", 600, self.T0 - 1); make("b", 600, self.T0); self.raises(c, LimitExceeded, requests.create, 1, "c", "a", 401, self.T0 + DAY - 1); p = make("d", 400, self.T0 + DAY - 1); self.raises(c, LimitExceeded, requests.create, 1, "e", "a", 1, self.T0 + 5)
        c.execute("UPDATE payout SET state='failed' WHERE id=?", (p,)); c.commit(); make("f", 400, self.T0 + 9); make("g", 1000, self.T0 + DAY); self.raises(c, LimitExceeded, requests.create, 2, "x", "a", 1, self.T0); make("y", 10 ** 9, self.T0, 3)

    def test_returns_in_parts(self):
        c, _ = self.bank((1, None, 100000)); [self.pay(c, 1, 100, self.T0) for _ in range(3)]; p = self.pay(c, 1, 20000, self.T0); base = c.execute("SELECT balance FROM wallet").fetchone()[0]; self.assertEqual(base, 100000 - 300 - 20300)
        returns.book(c, "R1", p, 5000, self.T0 + 5); returns.book(c, "R1", p, 5000, self.T0 + 6); self.assertEqual(c.execute("SELECT balance, (SELECT state FROM payout WHERE id=?) FROM wallet", (p,)).fetchone(), (base + 5000, "paid"))
        self.raises(c, Conflict, returns.book, "R1", p, 5001, self.T0); self.raises(c, Conflict, returns.book, "R1", p - 1, 5000, self.T0); self.raises(c, ValueError, returns.book, "R2", p, 15001, self.T0)
        for bad in (0, -5): self.raises(c, ValueError, returns.book, "R3", p, bad, self.T0)
        returns.book(c, "R2", p, 15000, self.T0 + 7); self.assertEqual(c.execute("SELECT balance, (SELECT state FROM payout WHERE id=?) FROM wallet", (p,)).fetchone(), (base + 20300, "returned")); returns.book(c, "R2", p, 15000, self.T0 + 8)
        rows = lambda b: sorted(c.execute("SELECT account, amount, at FROM entry WHERE booking=?", (b,))); self.assertEqual(rows("return:R1"), [("provider", -5000, self.T0 + 5), ("wallet", 5000, self.T0 + 5)]); self.assertEqual(rows("return:R2"), [("fees", -300, self.T0 + 7), ("provider", -15000, self.T0 + 7), ("wallet", 15300, self.T0 + 7)])
        self.raises(c, ValueError, returns.book, "R4", p, 1, self.T0); self.raises(c, ValueError, returns.book, "R4", 99, 1, self.T0); new = requests.create(c, 1, "n", "a", 5, self.T0); self.raises(c, ValueError, returns.book, "R4", new, 5, self.T0)
        self.pay(c, 1, 700, self.T0 + 40 * DAY); whole = c.execute("SELECT max(id) FROM payout").fetchone()[0]; returns.book(c, "R5", whole, 700, self.T0); self.assertEqual(rows("return:R5"), [("provider", -700, self.T0), ("wallet", 700, self.T0)]); self.assertEqual(reports.problems(c), [])

    def test_deposit_files(self):
        c, _ = self.bank((1, None, 0), (2, None, 0)); go = lambda *lines: deposits.import_file(c, lines, 77); balances = lambda: [b for b, in c.execute("SELECT balance FROM wallet ORDER BY id")]
        self.assertEqual(go('X1,1,"2.50"', "", "X2,2,3.00", "X1,1,2.50"), 2); self.assertEqual(balances(), [250, 300]); self.assertEqual(go("X1,1,2.50", "X3,1,1.00"), 1); self.assertEqual(balances(), [350, 300])
        self.assertEqual(sorted(c.execute("SELECT account, amount, at FROM entry WHERE booking='deposit:X3'")), [("bank", -100, 77), ("wallet", 100, 77)])
        for last in ("X1,1,2.51", "X1,2,2.50", "N1,1,9.01", "N1,2,9.00"): self.raises(c, Conflict, deposits.import_file, ["N1,1,9.00", last], 78)
        for last in ("N2,1", "N2,9,1.00", "N2,1,0.00", "N2,1,-1.00", "N2,1,1", "N2,x,1.00"): self.raises(c, ValueError, deposits.import_file, ["N1,1,9.00", last], 78)
        self.assertEqual(go(), 0)

    def test_statements(self):
        c, _ = self.bank((1, None, 0), (2, None, 0)); start, end = clock.month_range(2026, 1)
        for ref, w, at in (("a", 1, start - 1), ("c", 1, start), ("b", 1, start), ("z", 2, start), ("e", 1, end - 1), ("f", 1, end)): deposits.import_file(c, ["%s,%d,1.00" % (ref, w)], at)
        deposits.import_file(c, ["late,1,1.00"], start + 5); p = self.pay(c, 1, 30, start + 5); returns.book(c, "A", p, 30, start + 5)
        got = reports.month(c, 1, 2026, 1); self.assertEqual((got["opening"], got["closing"]), (100, 500))
        self.assertEqual([(x["booking"], x["at"], x["amount"], x["balance"]) for x in got["lines"]], [("deposit:c", start, 100, 200), ("deposit:b", start, 100, 300), ("deposit:late", start + 5, 100, 400), ("payout:%d" % p, start + 5, -30, 370), ("return:A", start + 5, 30, 400), ("deposit:e", end - 1, 100, 500)])
        self.assertEqual(reports.statement(c, 9, 0, end), {"opening": 0, "lines": [], "closing": 0})

    def test_reconcile(self):
        c, _ = self.bank((1, None, 10 ** 6)); a, b, d, e, f, g = [self.pay(c, 1, 1000, at) for at in (100, 101, 199, 150, 200, 99)]; returns.book(c, "R", e, 1000, 300); returns.book(c, "S", d, 1000, 300); requests.create(c, 1, "open", "x", 5, 150)
        lines = ["ref-%d,10.00" % a, "", "ref-%d,4.00" % b, "ref-%d,6.00" % b, "ref-%d,9.99" % e, '"nobody","1.00"', "ref-%d,10.00" % f, "ref-%d,3.00" % g, "also,2.00", "nobody,1.00"]
        self.assertEqual(reports.reconcile(c, lines, 100, 200), {"missing": [d], "different": [e], "unknown": ["also", "nobody"]}); self.assertEqual(reports.reconcile(c, [], 100, 200), {"missing": sorted([a, b, d, e]), "different": [], "unknown": []})

    def test_problems(self):
        c, _ = self.bank((1, None, 1000), (2, None, 0), (3, None, 500), (4, None, 500)); p = requests.create(c, 1, "p", "a", 300, 5); q = requests.create(c, 3, "q", "a", 200, 5); run(c, Provider({k: ["lost"] for k, in c.execute("SELECT key FROM payout")}), 10); self.assertEqual(reports.problems(c), [])
        c.execute("UPDATE payout SET state='review' WHERE id=?", (p,)); c.commit(); self.assertEqual(reports.problems(c), [])
        c.execute("UPDATE wallet SET balance=7 WHERE id=2"); c.execute("UPDATE wallet SET reserved=1 WHERE id=4"); c.execute("UPDATE payout SET state='failed' WHERE id=?", (q,)); c.execute("INSERT INTO entry (booking, wallet_id, account, amount, at) VALUES ('odd', 1, 'fees', 5, 5)"); c.commit()
        self.assertEqual(reports.problems(c), [("balance", 2), ("booking", "odd"), ("reserved", 3), ("reserved", 4)])
