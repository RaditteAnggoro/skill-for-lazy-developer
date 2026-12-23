from pathlib import Path
import sqlite3
import unittest

from access import service


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript((Path(__file__).parent / "schema.sql").read_text())
        self.conn.executescript("""
            INSERT INTO user (id, tenant_id) VALUES (1, 1), (2, 1);
            INSERT INTO folder (id, tenant_id) VALUES (1, 1);
            INSERT INTO document (id, tenant_id, folder_id, owner_id, title, body) VALUES (1, 1, 1, 1, 'Plan', 'text');
            INSERT INTO rule (folder_id, user_id, level) VALUES (1, 2, 1);
        """)

    def test_levels(self):
        self.assertEqual([service.level(self.conn, user, 1) for user in (1, 2, 3)], [3, 1, 0])

    def test_read_and_search(self):
        self.assertEqual(service.read(self.conn, 2, 1), "text")
        self.assertEqual(service.search(self.conn, 2, "pla"), [{"id": 1, "title": "Plan"}])

    def test_link(self):
        token = service.create_link(self.conn, 1, 1, 100, 60, 1)
        self.assertEqual(service.open_link(self.conn, token, 120), "text")
