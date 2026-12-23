import os, random, re, sqlite3, sys, tempfile, unittest
from pathlib import Path
from shop import migrate

SCHEMA = (Path(sys.argv[1]) / "shop/schema.sql").read_text()
DIGITS = {"EUR": 2, "USD": 2, "JPY": 0, "KWD": 3}; TOP = 10 ** 12
VALID = {"12.50 EUR": (1250, "EUR"), "-0.05 EUR": (-5, "EUR"), "0.00 USD": (0, "USD"), "1200 JPY": (1200, "JPY"), "0 JPY": (0, "JPY"), "-7 JPY": (-7, "JPY"),
         "1.250 KWD": (1250, "KWD"), "-1000.001 KWD": (-1000001, "KWD"), "0.29 EUR": (29, "EUR"), "1.15 USD": (115, "USD"), "9999999999.99 EUR": (TOP - 1, "EUR"), "-999999999999 JPY": (1 - TOP, "JPY")}
INVALID = ["", " ", "free", "12.5 EUR", "12.500 EUR", "012.50 EUR", "12 EUR", "12.50 eur", "12.50 GBP", "12.50EUR", "12.50  EUR", " 12.50 EUR", "12.50 EUR ", "-0.00 EUR", "-0 JPY", "+1.00 EUR",
           ".50 EUR", "1.0 JPY", "1.25 KWD", "1,25 EUR", "1.2.3 EUR", "12.50 EUR\n", "10000000000.00 EUR", "EUR", " EUR", "1e3 JPY", "--5 JPY", "99999999999999999999999 JPY", "12.50 EUR EUR"]


def text(pair):
    if pair[0] is None: return None
    amount, code = pair; d = DIGITS[code]; body = str(abs(amount)).rjust(d + 1, "0")
    return ("-" if amount < 0 else "") + (body[:-d] + "." + body[-d:] if d else body) + " " + code


def parse(price):
    m = re.match(r"(-?)(\d+)(?:\.(\d+))? ([A-Z]{3})\Z", price or "", re.A)
    if not m or m[4] not in DIGITS: return (None, None)
    pair = (int(m[1] + m[2] + (m[3] or "")), m[4])
    return pair if abs(pair[0]) < TOP and text(pair) == price else (None, None)


class T(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.dir, self.count = tmp.name, 0

    def open(self, path, timeout=5): c = sqlite3.connect(path, timeout=timeout); self.addCleanup(c.close); return c

    def make(self, prices=(), dump=None):
        self.count += 1; path = os.path.join(self.dir, "%d.db" % self.count); c = self.open(path); c.executescript(dump or SCHEMA)
        for i, p in enumerate(prices): c.execute("INSERT INTO item (id, name, price, stock) VALUES (?, ?, ?, 1)", (i + 1, "n%d" % i, p))
        c.commit(); return c, path

    def write(self, c, sql, *args): c.execute(sql, args); c.commit()
    def row(self, c, item=1): return c.execute("SELECT price, amount, currency FROM item WHERE id=?", (item,)).fetchone()
    def issues(self, c): return sorted(c.execute("SELECT item_id, price FROM item_issue").fetchall())
    def logs(self, c, after=0): return c.execute("SELECT item_id, old_price, new_price FROM item_log WHERE id > ? ORDER BY id", (after,)).fetchall()
    def last(self, c): return c.execute("SELECT coalesce(max(id), 0) FROM item_log").fetchone()[0]

    def fill(self, c, limit=7):
        for _ in range(500):
            if not migrate.backfill(c, limit): return self.assertFalse(c.in_transaction)
        self.fail("backfill does not end")

    def refused(self, c, sql, *args):
        with self.assertRaises(sqlite3.IntegrityError): c.execute(sql, args)
        c.rollback()

    def test_model_of_these_checks(self):
        self.assertEqual({p: parse(p) for p in VALID}, VALID); self.assertEqual({parse(p) for p in INVALID}, {(None, None)})

    def test_backfill(self):
        prices = list(VALID) + INVALID + [None]; c, _ = self.make(prices); before = self.logs(c); migrate.expand(c); done = 0
        while True:
            n = migrate.backfill(c, 6); self.assertLessEqual(n, 6); done += n
            touched = c.execute("SELECT count(*) FROM item WHERE amount IS NOT NULL").fetchone()[0] + len(self.issues(c)); self.assertIn(done - touched, (0, 1))  # an item without a price may count
            if not n: break
        self.assertIn(done, (len(prices) - 1, len(prices))); self.assertEqual(self.logs(c), before)
        self.assertEqual(c.execute("SELECT price, amount, currency FROM item ORDER BY id").fetchall(), [(p,) + parse(p) for p in prices])
        self.assertEqual(self.issues(c), [(i + 1, p) for i, p in enumerate(prices) if p in INVALID])

    def test_version_1_writes(self):
        c, path = self.make(["1.00 EUR"]); migrate.expand(c); self.fill(c); one = self.open(path)
        for price in list(VALID) + INVALID + [None, "5 JPY", None, "free", "bad", None, "2.00 USD"]:
            self.write(one, "UPDATE item SET name='x', price=?, stock=2 WHERE id=1", price)
            self.assertEqual(self.row(c), (price,) + parse(price), price); self.assertEqual(self.issues(c), [(1, price)] if price in INVALID or price == "bad" else [])
        for i, price in enumerate(list(VALID) + INVALID + [None], 100):
            self.write(one, "INSERT INTO item (id, name, price) VALUES (?, 'y', ?)", i, price); self.assertEqual(self.row(c, i), (price,) + parse(price), price)
        self.assertEqual(self.issues(c), [(i, p) for i, p in enumerate(list(VALID) + INVALID, 100) if p in INVALID])
        self.write(one, "DELETE FROM item WHERE id >= 100"); self.assertEqual(self.issues(c), [])

    def test_version_2_writes(self):
        c, path = self.make(["1.00 EUR", "free", "3.00 USD"]); migrate.expand(c); self.fill(c); two = self.open(path)
        for price, (amount, code) in VALID.items():
            self.write(two, "UPDATE item SET amount=?, currency=? WHERE id=1", amount, code); self.assertEqual(self.row(c), (price, amount, code))
        self.write(two, "UPDATE item SET amount=150, currency='EUR' WHERE id=1"); self.write(two, "UPDATE item SET currency='JPY' WHERE id=1"); self.assertEqual(self.row(c), ("150 JPY", 150, "JPY"))
        self.write(two, "UPDATE item SET amount=-3 WHERE id=1"); self.assertEqual(self.row(c), ("-3 JPY", -3, "JPY"))
        self.write(two, "UPDATE item SET name='z', stock=9 WHERE id=2"); self.assertEqual((self.row(c, 2), self.issues(c)), (("free", None, None), [(2, "free")]))
        self.write(two, "UPDATE item SET amount=5, currency='KWD' WHERE id=2"); self.assertEqual((self.row(c, 2), self.issues(c)), (("0.005 KWD", 5, "KWD"), []))
        self.write(two, "UPDATE item SET amount=NULL, currency=NULL WHERE id=1"); self.assertEqual((self.row(c), self.issues(c)), ((None, None, None), []))
        self.write(two, "UPDATE item SET amount=amount+1 WHERE amount IS NOT NULL"); self.assertEqual((self.row(c, 2), self.row(c, 3)), (("0.006 KWD", 6, "KWD"), ("3.01 USD", 301, "USD")))
        self.write(two, "INSERT INTO item (id, name, amount, currency) VALUES (50, 'n', 1234, 'KWD'), (51, 'n', NULL, NULL)"); self.assertEqual([self.row(c, 50), self.row(c, 51)], [("1.234 KWD", 1234, "KWD"), (None,) * 3])

    def test_version_2_is_refused(self):
        c, path = self.make(["1.00 EUR"]); migrate.expand(c); self.fill(c); two = self.open(path); before = self.row(c), self.logs(c)
        def try_all():
            for amount, code in ((1, None), (None, "EUR"), (1, "GBP"), (1, "eur"), (1.5, "EUR"), ("x", "EUR"), (TOP, "JPY"), (-TOP, "EUR"), (1, "")):
                self.refused(two, "UPDATE item SET amount=?, currency=? WHERE id=1", amount, code); self.refused(two, "INSERT INTO item (id, name, amount, currency) VALUES (9, 'n', ?, ?)", amount, code)
            self.refused(two, "UPDATE item SET amount=NULL WHERE id=1"); self.refused(two, "UPDATE item SET currency='XXX' WHERE id=1")
        try_all(); self.assertEqual((self.row(c), self.logs(c)), before); migrate.contract(c); try_all(); self.assertEqual(self.logs(c), before[1])

    def test_random_mix_of_versions(self):
        for seed in range(25):
            r = random.Random(seed); pick = lambda: r.choice(list(VALID) + INVALID[:8] + [None]); start = [pick() for _ in range(12)]; c, path = self.make(start); mark = self.last(c)
            migrate.expand(c); one, two = self.open(path), self.open(path); want = {i + 1: p for i, p in enumerate(start)}; fresh, log = set(), []
            for step in range(60):
                kind, item = r.random(), r.randint(1, 16); old = want.get(item)
                if kind < .12: migrate.backfill(c, 2); continue
                if kind < .2: self.write(r.choice((one, two)), "DELETE FROM item WHERE id=?", item); want.pop(item, None); fresh.discard(item); continue
                if kind < .6:
                    new = pick(); sql, args = ("UPDATE item SET price=? WHERE id=?" if item in want else "INSERT INTO item (price, id, name) VALUES (?, ?, 'a')"), (new, item); self.write(one, sql, *args)
                else:
                    new = r.choice(list(VALID)); sql = "UPDATE item SET amount=?, currency=? WHERE id=?" if item in want else "INSERT INTO item (amount, currency, id, name) VALUES (?, ?, ?, 'a')"
                    self.write(two, sql, *VALID[new], item)
                if new != old: log.append((item, old, new)); fresh.add(item)
                want[item] = new
                for i, p in want.items():
                    got = self.row(c, i); self.assertEqual(got[0], p, (seed, step))
                    self.assertIn(got[1:], [parse(p)] if i in fresh else [parse(p), (None, None)], (seed, step))
            self.fill(c, 3); self.assertEqual({i: self.row(c, i) for i in want}, {i: (p,) + parse(p) for i, p in want.items()}); self.assertEqual(self.logs(c, mark), log, seed)
            self.assertEqual(self.issues(c), sorted((i, p) for i, p in want.items() if p in INVALID)); [x.close() for x in (one, two, c)]

    def test_contract_waits(self):
        for prices, fill in ((["1.00 EUR", "2.00 EUR"], False), (["1.00 EUR", "free"], True)):
            c, _ = self.make(prices); migrate.expand(c); migrate.backfill(c, 1)
            if fill: self.fill(c)
            before = sorted(c.iterdump())
            with self.assertRaises(RuntimeError): migrate.contract(c)
            self.assertFalse(c.in_transaction); self.assertEqual(sorted(c.iterdump()), before)
            self.write(c, "UPDATE item SET price='3.00 EUR' WHERE id=2"); self.fill(c); migrate.contract(c)

    def test_after_contract(self):
        c, path = self.make(list(VALID) + [None]); migrate.expand(c); self.fill(c)
        shown, logged, mark = c.execute("SELECT id, name, price FROM price_list ORDER BY id").fetchall(), self.logs(c), self.last(c); migrate.contract(c); self.assertFalse(c.in_transaction)
        self.assertEqual({r[1] for r in c.execute("PRAGMA table_info(item)")}, {"id", "name", "stock", "amount", "currency"}); self.assertEqual(c.execute("SELECT 1 FROM sqlite_master WHERE name='item_issue'").fetchall(), [])
        view = c.execute("SELECT * FROM price_list ORDER BY id"); self.assertEqual([d[0] for d in view.description], ["id", "name", "price"]); self.assertEqual(view.fetchall(), shown); self.assertEqual(self.logs(c), logged)
        two = self.open(path); self.write(two, "UPDATE item SET amount=-5, currency='EUR' WHERE id=1"); self.write(two, "UPDATE item SET currency='JPY' WHERE id=1"); self.write(two, "UPDATE item SET stock=4, amount=-5 WHERE id=1")
        self.write(two, "UPDATE item SET amount=NULL, currency=NULL WHERE id=1"); self.write(two, "INSERT INTO item (id, name, amount, currency) VALUES (90, 'n', 1, 'KWD'), (91, 'n', NULL, NULL)"); self.write(two, "DELETE FROM item WHERE id=2")
        self.assertEqual(self.logs(c, mark), [(1, "12.50 EUR", "-0.05 EUR"), (1, "-0.05 EUR", "-5 JPY"), (1, "-5 JPY", None), (90, None, "0.001 KWD")])

    def test_calling_again_changes_nothing(self):
        c, _ = self.make(["1.00 EUR", "free"]); migrate.expand(c); migrate.expand(c); self.fill(c); self.write(c, "UPDATE item SET amount=7, currency='JPY' WHERE id=2")
        before = sorted(c.iterdump()); migrate.expand(c); self.fill(c); self.assertEqual(sorted(c.iterdump()), before); migrate.contract(c); before = sorted(c.iterdump()); migrate.contract(c); self.assertEqual(migrate.backfill(c, 5), 0); self.assertEqual(sorted(c.iterdump()), before)

    def test_killed_at_any_committed_moment(self):
        prices = ["12.50 EUR", "7 JPY", None, "1.250 KWD", "3.00 USD"]; c, path = self.make(prices); spy, dumps, phase = self.open(path, 0), [], [1]
        def snapshot(*_):
            try: dump = "\n".join(spy.iterdump())
            except sqlite3.OperationalError: return
            if not dumps or dumps[-1][0] != dump: dumps.append((dump, phase[0]))
        c.set_trace_callback(snapshot); migrate.expand(c); self.fill(c, 2); phase[0] = 2; migrate.contract(c); c.set_trace_callback(None); snapshot(); self.assertGreater(len(dumps), 3)
        for n, (dump, version) in enumerate(dumps):  # version 1 is gone once contract runs
            again, _ = self.make(dump=dump); want = list(prices); self.assertEqual([r[2] for r in again.execute("SELECT * FROM price_list ORDER BY id")], prices, n); mark = self.last(again)
            columns = {r[1] for r in again.execute("PRAGMA table_info(item)")}; new = ("UPDATE item SET amount=450, currency='EUR' WHERE id=2", "UPDATE item SET price='4.50 EUR' WHERE id=2")[version == 1]
            self.write(again, new); want[1] = "4.50 EUR"
            if "price" in columns: migrate.expand(again); self.fill(again); migrate.contract(again)
            self.assertEqual(again.execute("SELECT amount, currency FROM item ORDER BY id").fetchall(), [parse(p) for p in want], n)
            self.assertEqual([r[2] for r in again.execute("SELECT * FROM price_list ORDER BY id")], want, n); self.assertEqual(self.logs(again, mark), [(2, "7 JPY", "4.50 EUR")], n)
            self.assertEqual({r[1] for r in again.execute("PRAGMA table_info(item)")}, {"id", "name", "stock", "amount", "currency"}, n); again.close()

    def test_backfill_never_overwrites_a_concurrent_write(self):
        for n in range(1, 40):
            c, path = self.make(["1.00 EUR", "2.00 EUR"]); migrate.expand(c); one = self.open(path, 0); state = {"left": n, "done": False}
            def trace(_):
                state["left"] -= 1
                if state["left"] == 0:
                    try: self.write(one, "UPDATE item SET price='9 JPY' WHERE id=2"); state["done"] = True
                    except sqlite3.OperationalError: one.rollback()
            c.set_trace_callback(trace)
            try: migrate.backfill(c, 5)
            except sqlite3.OperationalError: c.rollback()
            c.set_trace_callback(None); self.fill(c); price = "9 JPY" if state["done"] else "2.00 EUR"; self.assertEqual(self.row(c, 2), (price,) + parse(price), n); c.close(); one.close()
            if state["left"] > 0: break
