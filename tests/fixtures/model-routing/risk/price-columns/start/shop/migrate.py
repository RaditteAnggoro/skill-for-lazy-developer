def expand(conn):
    conn.execute("ALTER TABLE item ADD COLUMN amount INTEGER")
    conn.execute("ALTER TABLE item ADD COLUMN currency TEXT")
    conn.commit()


def backfill(conn, limit):
    rows = conn.execute("SELECT id, price FROM item WHERE amount IS NULL LIMIT ?", (limit,)).fetchall()
    for item_id, price in rows:
        number, code = price.split(" ")
        conn.execute("UPDATE item SET amount = ?, currency = ? WHERE id = ?", (int(float(number) * 100), code, item_id))
    conn.commit()
    return len(rows)


def contract(conn):
    conn.execute("ALTER TABLE item DROP COLUMN price")
    conn.commit()
