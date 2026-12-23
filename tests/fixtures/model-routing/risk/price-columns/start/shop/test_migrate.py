from pathlib import Path
import sqlite3
import unittest

from shop import migrate


class MigrateTest(unittest.TestCase):
    def test_existing_prices(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.executescript((Path(__file__).parent / "schema.sql").read_text())
        conn.execute("INSERT INTO item (id, name, price) VALUES (1, 'tea', '12.50 EUR'), (2, 'mug', '3.00 USD')")
        conn.commit()
        migrate.expand(conn)
        self.assertEqual(migrate.backfill(conn, 10), 2)
        self.assertEqual(migrate.backfill(conn, 10), 0)
        self.assertEqual(conn.execute("SELECT amount, currency FROM item ORDER BY id").fetchall(), [(1250, "EUR"), (300, "USD")])
