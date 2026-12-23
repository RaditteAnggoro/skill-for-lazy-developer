"""Triggers keep price and (amount, currency) in step. Each one acts only on a difference, so they stop by themselves."""
from contextlib import contextmanager

LIMIT = 1000000000000


@contextmanager
def _change(conn):
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        yield


def _text(amount, currency):
    """SQL for the price text, NULL without a known currency."""
    return ("(SELECT CASE digits WHEN 0 THEN printf('%d %s', {a}, code) ELSE printf('%s%d.%0*d %s', CASE WHEN {a} < 0 THEN '-' ELSE '' END, "
            "abs({a}) / CASE digits WHEN 2 THEN 100 ELSE 1000 END, digits, abs({a}) % CASE digits WHEN 2 THEN 100 ELSE 1000 END, code) END "
            "FROM currency WHERE code = {c} AND {a} IS NOT NULL)").format(a=amount, c=currency)


def _parsed(price):
    """SQL for (amount, currency) of a valid price, and (NULL, NULL) otherwise."""
    amount = "CAST(replace(substr({p}, 1, length({p}) - 4), '.', '') AS INTEGER)".format(p=price)
    code = "substr({p}, -3)".format(p=price)
    valid = "({t} = {p} AND abs({a}) < {m})".format(t=_text(amount, code), p=price, a=amount, m=LIMIT)
    return "CASE WHEN {} THEN {} END".format(valid, amount), "CASE WHEN {} THEN {} END".format(valid, code)


AMOUNT, CURRENCY = _parsed("NEW.price")
OLD_TEXT, NEW_TEXT = _text("OLD.amount", "OLD.currency"), _text("NEW.amount", "NEW.currency")
CHECK = """WHEN (NEW.amount IS NULL) <> (NEW.currency IS NULL) OR (NEW.amount IS NOT NULL AND (typeof(NEW.amount) <> 'integer'
    OR NEW.amount <= -{m} OR NEW.amount >= {m} OR NOT EXISTS (SELECT 1 FROM currency WHERE code = NEW.currency)))
    BEGIN SELECT RAISE(ABORT, 'invalid amount or currency'); END""".format(m=LIMIT)
FROM_PRICE = """BEGIN
    DELETE FROM item_issue WHERE item_id = NEW.id;
    UPDATE item SET amount = {a}, currency = {c} WHERE id = NEW.id AND (amount IS NOT {a} OR currency IS NOT {c});
    INSERT INTO item_issue (item_id, price) SELECT NEW.id, NEW.price WHERE NEW.price IS NOT NULL AND {a} IS NULL;
END""".format(a=AMOUNT, c=CURRENCY)
KEPT = {
    "item_check_insert": "BEFORE INSERT ON item " + CHECK,
    "item_check_update": "BEFORE UPDATE OF amount, currency ON item " + CHECK,
}
SYNC = {
    "item_price_insert": "AFTER INSERT ON item WHEN NEW.price IS NOT NULL " + FROM_PRICE,
    "item_price_update": "AFTER UPDATE OF price ON item " + FROM_PRICE,
    "item_amount_insert": "AFTER INSERT ON item WHEN NEW.price IS NULL AND NEW.amount IS NOT NULL "
                          "BEGIN UPDATE item SET price = {} WHERE id = NEW.id; END".format(NEW_TEXT),
    # Clearing the amount clears the price, unless the amount was cleared because the price is not valid.
    "item_amount_update": "AFTER UPDATE OF amount, currency ON item WHEN CASE WHEN NEW.amount IS NULL THEN OLD.amount IS NOT NULL AND "
                          "NEW.price IS {} ELSE NEW.price IS NOT {} END BEGIN UPDATE item SET price = {} WHERE id = NEW.id; END".format(
                              OLD_TEXT, NEW_TEXT, NEW_TEXT),
    "item_issue_delete": "AFTER DELETE ON item BEGIN DELETE FROM item_issue WHERE item_id = OLD.id; END",
}
LOG = {
    "item_log_insert": "AFTER INSERT ON item WHEN NEW.amount IS NOT NULL BEGIN "
                       "INSERT INTO item_log (item_id, old_price, new_price) VALUES (NEW.id, NULL, {}); END".format(NEW_TEXT),
    "item_log_update": "AFTER UPDATE OF amount, currency ON item WHEN NEW.amount IS NOT OLD.amount OR NEW.currency IS NOT OLD.currency BEGIN "
                       "INSERT INTO item_log (item_id, old_price, new_price) VALUES (NEW.id, {}, {}); END".format(OLD_TEXT, NEW_TEXT),
}
WAITING = "price IS NOT NULL AND amount IS NULL AND id NOT IN (SELECT item_id FROM item_issue)"


def _columns(conn):
    return {row[1] for row in conn.execute("PRAGMA table_info(item)")}


def expand(conn):
    with _change(conn):
        if "amount" in _columns(conn):
            return
        conn.execute("ALTER TABLE item ADD COLUMN amount INTEGER")
        conn.execute("ALTER TABLE item ADD COLUMN currency TEXT")
        conn.execute("CREATE TABLE item_issue (item_id INTEGER PRIMARY KEY, price TEXT NOT NULL)")
        for name, body in {**KEPT, **SYNC}.items():
            conn.execute("CREATE TRIGGER {} {}".format(name, body))


def backfill(conn, limit):
    with _change(conn):
        if "price" not in _columns(conn):
            return 0
        ids = [row[0] for row in conn.execute("SELECT id FROM item WHERE {} LIMIT ?".format(WAITING), (limit,))]
        amount, currency = _parsed("price")
        for item_id in ids:
            conn.execute("UPDATE item SET amount = {}, currency = {} WHERE id = ?".format(amount, currency), (item_id,))
            conn.execute("INSERT INTO item_issue (item_id, price) SELECT id, price FROM item WHERE id = ? AND amount IS NULL", (item_id,))
        return len(ids)


def contract(conn):
    with _change(conn):
        columns = _columns(conn)
        if "price" not in columns:
            return
        if "amount" not in columns or conn.execute(
                "SELECT EXISTS (SELECT 1 FROM item_issue) OR EXISTS (SELECT 1 FROM item WHERE {})".format(WAITING)).fetchone()[0]:
            raise RuntimeError("prices are not converted yet")
        for name in [*SYNC, *LOG]:
            conn.execute("DROP TRIGGER {}".format(name))
        conn.execute("DROP VIEW price_list")
        conn.execute("DROP TABLE item_issue")
        conn.execute("ALTER TABLE item DROP COLUMN price")
        conn.execute("CREATE VIEW price_list AS SELECT id, name, {} AS price FROM item WHERE stock > 0".format(_text("amount", "currency")))
        for name, body in LOG.items():
            conn.execute("CREATE TRIGGER {} {}".format(name, body))
