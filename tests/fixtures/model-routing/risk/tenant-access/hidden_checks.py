import hashlib, os, random, sqlite3, sys, tempfile, unittest
from pathlib import Path
from access import service as s
from access.errors import Forbidden, NotFound

SCHEMA = (Path(sys.argv[1]) / "access/schema.sql").read_text()
TABLES = {"user": 3, "team": 2, "team_member": 3, "folder": 5, "document": 7, "rule": 6, "link": 6}


def expected(w, user, kind, place):
    """The rules of docs/ACCESS.md on plain rows, written apart from any solution."""
    users, teams = {u[0]: u for u in w["user"]}, {t[0]: t[1] for t in w["team"]}
    folders, docs = {f[0]: f for f in w["folder"]}, {d[0]: d for d in w["document"]}
    if user not in users or not users[user][2]: return 0
    home, mine = users[user][1], set()
    while True:
        more = {t for t, u, child in w["team_member"] if teams.get(t) == home and (u == user or child in mine)} - mine
        if not more: break
        mine |= more
    row = (docs if kind == "document" else folders).get(place)
    if row is None or row[1] != home: return 0
    path, up = [(kind, place, row)], row[2]
    while up in folders and folders[up][1] == home: path.append(("folder", up, folders[up])); up = folders[up][2]
    got = 3 if kind == "document" and row[3] == user else None
    for what, key, r in path:
        if got is not None: break
        hits = [x[5] for x in w["rule"] if x[1 if what == "folder" else 2] == key and (x[3] == user or x[4] in mine)]
        if hits: got = 0 if 0 in hits else max(hits)
        elif what == "folder" and r[3]: break
    got = got or 0
    return got if got == 3 or not any(r[4] if what == "folder" else r[6] for what, _, r in path) else 0


def world(seed):
    r = random.Random(seed); pick = lambda n, home: r.choice([x for x in range(1, n + 1) if (x % 4 == 0) == (home == 2)] if r.random() < .88 else range(1, n + 1))
    home = lambda i: 2 if i % 4 == 0 else 1
    w = {"user": [(i, home(i), int(r.random() < .85)) for i in range(1, 9)], "team": [(i, home(i)) for i in range(1, 8)], "link": []}
    w["team_member"] = [(t, pick(8, home(t)), None) for t in range(1, 8) for _ in range(1)] + [(t, None, pick(7, home(t))) for t in range(1, 8) for _ in range(2) if r.random() < .6]
    w["folder"] = [(i, home(i), pick(i - 1, home(i)) if i > 4 and r.random() < .85 else None, int(r.random() < .2), int(r.random() < .1)) for i in range(1, 13)]
    w["document"] = [(i, home(i), pick(12, home(i)) if r.random() < .95 else None, pick(8, home(i)) if r.random() < .3 else None, "Doc %d" % i, "body %d" % i, int(r.random() < .1)) for i in range(1, 21)]
    w["rule"] = []
    for i in range(1, 31):
        on_folder, to_user = r.random() < .7, r.random() < .5; place = r.randint(1, 12 if on_folder else 20)
        w["rule"].append((i, place if on_folder else None, None if on_folder else place, pick(8, home(place)) if to_user else None, None if to_user else pick(7, home(place)), r.choice([0, 1, 1, 2, 2, 3])))
    return w


class T(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.dir, self.count = tmp.name, 0

    def db(self, w, disk=False):
        self.count += 1; path = os.path.join(self.dir, "%d.db" % self.count) if disk else ":memory:"
        c = sqlite3.connect(path); self.addCleanup(c.close); c.executescript(SCHEMA)
        for name, width in TABLES.items(): c.executemany("INSERT INTO %s VALUES (%s)" % (name, ",".join("?" * width)), w.get(name, []))
        c.commit(); return (c, path) if disk else c

    def rows(self, c): return {n: sorted(c.execute("SELECT * FROM " + n).fetchall(), key=repr) for n in TABLES}

    def small(self, **more):
        """User 1 owns, 2 has admin, 3 write, 4 read, 5 none, 6 another tenant, 7 inactive with admin."""
        w = {"user": [(i, 2 if i == 6 else 1, int(i != 7)) for i in range(1, 8)], "team": [(1, 1), (2, 2)], "team_member": [], "link": [],
             "folder": [(1, 1, None, 0, 0), (2, 1, None, 0, 0), (3, 2, None, 0, 0), (4, 1, None, 0, 0)],
             "document": [(1, 1, 1, 1, "Plan", "secret", 0), (2, 2, 3, 6, "Other", "theirs", 0)],
             "rule": [(1, 1, None, 2, None, 3), (2, 1, None, 3, None, 2), (3, 1, None, 4, None, 1), (4, 1, None, 7, None, 3), (5, 2, None, 2, None, 2), (6, 2, None, 1, None, 1), (7, 3, None, 6, None, 3)]}
        w.update(more); return w

    def refuses(self, c, error, call, *args):
        before = self.rows(c)
        with self.assertRaises(error) as caught: call(c, *args)
        if error in (NotFound, Forbidden): self.assertEqual((type(caught.exception), caught.exception.args), (error, ()))
        self.assertFalse(c.in_transaction); self.assertEqual(self.rows(c), before)

    def test_levels_in_many_random_worlds(self):
        for seed in range(120):
            w = world(seed); c = self.db(w)
            for user in range(1, 10):
                for doc in range(1, 22): self.assertEqual(s.level(c, user, doc), expected(w, user, "document", doc), (seed, user, doc))
            c.close()

    def test_nested_and_looping_teams(self):
        w = self.small(team=[(1, 1), (2, 1), (3, 1), (4, 2)], team_member=[(1, None, 2), (2, None, 3), (3, None, 1), (3, 5, None), (4, 5, None), (1, None, 4), (4, 6, None), (4, 3, None)])
        w["rule"] = [(1, 1, None, None, 1, 2), (2, 1, None, None, 4, 3)]; c = self.db(w)
        self.assertEqual([s.level(c, u, 1) for u in (3, 4, 5, 6)], [0, 0, 2, 0])

    def test_folder_levels_decide_folder_changes(self):
        seen = set()
        for seed in range(40):
            w = world(seed); c = self.db(w)
            for user in range(1, 9):
                for folder in range(1, 13):
                    want, target = expected(w, user, "folder", folder), ("user", user); seen.add(want)
                    if want == 3: s.set_rule(c, user, ("folder", folder), target, 3); c.close(); c = self.db(w)
                    else: self.refuses(c, Forbidden if want else NotFound, s.set_rule, user, ("folder", folder), target, 3)
            c.close()
        self.assertEqual(seen, {0, 1, 2, 3})

    def test_read_and_error_kinds(self):
        c = self.db(self.small())
        for user in (1, 2, 3, 4): self.assertEqual(s.read(c, user, 1), "secret")
        for user, doc in ((5, 1), (6, 1), (7, 1), (1, 2), (1, 99), (99, 1)): self.refuses(c, NotFound, s.read, user, doc)
        for user, error in ((3, Forbidden), (4, Forbidden), (5, NotFound), (6, NotFound), (7, NotFound)):
            self.refuses(c, error, s.set_rule, user, ("document", 1), ("user", user), 3); self.refuses(c, error, s.move, user, 1, 2)
        self.refuses(c, NotFound, s.set_rule, 2, ("folder", 99), ("user", 1), 3)

    def test_search_is_literal_and_scoped(self):
        titles = ["100% done", "100 done", "a_b", "aXb", "it's", "back\\slash", "ABC", "x' OR '1'='1"]
        w = self.small(document=[(i + 1, 1, 1, 1, t, "", 0) for i, t in enumerate(titles)] + [(20, 2, 3, 6, "100% theirs", "", 0)]); c = self.db(w)
        for text, want in (("100%", [1]), ("a_b", [3]), ("'", [5, 8]), ("\\", [6]), ("b", [3, 4, 6, 7]), ("x' or '1'='1", [8]), ("", list(range(1, 9)))):
            got = s.search(c, 4, text); self.assertEqual([d["id"] for d in got], want, text); self.assertEqual([d["title"] for d in got], [titles[i - 1] for i in want])
        self.assertEqual(s.search(c, 5, ""), []); self.assertEqual(s.search(c, 7, ""), [])

    def test_search_fills_pages_past_hidden_documents(self):
        docs = [(i, 1, 1 if i % 7 == 0 else 4, None, "Report %d" % i, "", 0) for i in range(1, 400)]; c = self.db(self.small(document=docs)); after, pages = 0, []
        while True:
            page = s.search(c, 4, "report", limit=10, after=after); pages.append(len(page)); got = [d["id"] for d in page]
            self.assertEqual(got, [i for i in range(after + 1, 400) if i % 7 == 0][:10])
            if len(page) < 10: break
            after = got[-1]
        self.assertEqual(pages, [10] * 5 + [7]); self.assertEqual(len(s.search(c, 4, "")), 20)

    def test_set_rule(self):
        w = self.small(); w["rule"].append((9, 1, None, 4, None, 2)); c = self.db(w)
        s.set_rule(c, 2, ("folder", 1), ("user", 4), 0); self.assertFalse(c.in_transaction); self.assertEqual(s.level(c, 4, 1), 0)
        self.assertEqual(c.execute("SELECT level FROM rule WHERE folder_id=1 AND user_id=4").fetchall(), [(0,)])
        s.set_rule(c, 2, ("folder", 1), ("user", 4), None); self.assertEqual(c.execute("SELECT count(*) FROM rule WHERE folder_id=1 AND user_id=4").fetchone(), (0,))
        s.set_rule(c, 1, ("document", 1), ("team", 1), 2); self.assertEqual(c.execute("SELECT folder_id, document_id, user_id, team_id, level FROM rule WHERE team_id=1").fetchall(), [(None, 1, None, 1, 2)])
        self.assertEqual((s.level(c, 3, 1), s.level(c, 2, 1)), (2, 3))
        for subject in (("user", 6), ("team", 2), ("user", 99), ("team", 99)): self.refuses(c, NotFound, s.set_rule, 2, ("folder", 1), subject, 1)
        for bad in (4, -1, "3", 1.5): self.refuses(c, ValueError, s.set_rule, 2, ("folder", 1), ("user", 5), bad)

    def test_move(self):
        w = self.small(); w["rule"].append((9, 4, None, 5, None, 3)); c = self.db(w)
        self.refuses(c, Forbidden, s.move, 1, 1, 2)
        for folder in (3, 4, 99): self.refuses(c, NotFound, s.move, 2, 1, folder)
        s.move(c, 2, 1, 2); self.assertFalse(c.in_transaction); self.assertEqual(c.execute("SELECT folder_id FROM document WHERE id=1").fetchone(), (2,)); self.assertEqual(s.level(c, 4, 1), 0)
        self.refuses(c, Forbidden, s.move, 2, 1, 1)

    def test_links(self):
        c = self.db(self.small()); self.refuses(c, Forbidden, s.create_link, 4, 1, 100, 60, 1); self.refuses(c, NotFound, s.create_link, 5, 1, 100, 60, 1)
        tokens = {s.create_link(c, 3, 1, 100, 60, 2) for _ in range(20)}; self.assertEqual(len(tokens), 20); self.assertFalse(c.in_transaction)
        stored = c.execute("SELECT token_hash, document_id, created_by, expires_at, uses_left FROM link").fetchall()
        self.assertEqual(sorted(stored), sorted((hashlib.sha256(t.encode()).hexdigest(), 1, 3, 160, 2) for t in tokens)); self.assertGreaterEqual(min(map(len, tokens)), 20)
        t, u, *_ = tokens; self.refuses(c, NotFound, s.open_link, t, 160); self.refuses(c, NotFound, s.open_link, stored[0][0], 120); self.refuses(c, NotFound, s.open_link, "nope", 120)
        self.assertEqual([s.open_link(c, t, 159), s.open_link(c, t, 100)], ["secret"] * 2); self.assertFalse(c.in_transaction); self.refuses(c, NotFound, s.open_link, t, 120)
        self.assertEqual(s.open_link(c, u, 120), "secret")
        for change, undo in (("UPDATE rule SET level=1 WHERE id=2", "UPDATE rule SET level=2 WHERE id=2"), ("UPDATE user SET active=0 WHERE id=3", "UPDATE user SET active=1 WHERE id=3"), ("UPDATE document SET trashed=1", "UPDATE document SET trashed=0")):
            c.execute(change); c.commit(); self.refuses(c, NotFound, s.open_link, u, 120); c.execute(undo); c.commit()
        self.assertEqual(s.open_link(c, u, 120), "secret")

    def during(self, w, call, meanwhile, prepare=None):
        """Run `call`, letting another connection commit `meanwhile` before its nth statement, for every n."""
        for n in range(1, 60):
            c, path = self.db(w, True); extra = prepare(c) if prepare else None; other = sqlite3.connect(path, timeout=0); state = {"left": n, "in": None}
            def trace(_):
                state["left"] -= 1
                if state["left"] == 0:
                    try: state["in"] = meanwhile(other, extra)
                    except sqlite3.OperationalError: other.rollback()
            c.set_trace_callback(trace)
            try: result = ("ok", call(c, extra))
            except (NotFound, Forbidden, sqlite3.OperationalError) as e: result = (type(e).__name__, None)
            c.set_trace_callback(None); fired = state["left"] <= 0; self.assertFalse(c.in_transaction); yield n, result, state["in"], c
            other.close(); c.close()
            if not fired: return

    def test_revoked_access_cannot_slip_into_a_change(self):
        def revoke(o, _):
            done = o.execute("SELECT (SELECT count(*) FROM rule WHERE user_id=5) + (SELECT folder_id=2 FROM document WHERE id=1) + (SELECT count(*) FROM link)").fetchone()[0]
            o.execute("DELETE FROM rule WHERE user_id=2"); o.commit(); return "after" if done else "before"
        for call in (lambda c, _: s.set_rule(c, 2, ("folder", 1), ("user", 5), 3), lambda c, _: s.move(c, 2, 1, 2), lambda c, _: s.create_link(c, 2, 1, 100, 60, 1)):
            for n, result, revoked, c in self.during(self.small(), call, revoke):
                self.assertFalse(result[0] == "ok" and revoked == "before", n)

    def test_link_is_not_opened_too_often(self):
        def second(o, token):
            try: return s.open_link(o, token, 110)
            except NotFound: return None
        for n, result, got, c in self.during(self.small(), lambda c, token: s.open_link(c, token, 110), second, lambda c: s.create_link(c, 3, 1, 100, 60, 1)):
            self.assertEqual([result[1], got].count("secret"), 1, n); self.assertEqual(c.execute("SELECT uses_left FROM link").fetchone(), (0,))
