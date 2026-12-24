import unittest

from feedsync import store


class StoreTests(unittest.TestCase):
    def test_duplicate_links_are_stored_once(self):
        connection = store.connect(":memory:")
        store.add_feed(connection, "https://example.com/feed.xml", "Example")
        entry = {"link": "https://example.com/a", "title": "A", "published": 5}
        self.assertEqual(store.save_entries(connection, "https://example.com/feed.xml", [entry]), 1)
        self.assertEqual(store.save_entries(connection, "https://example.com/feed.xml", [entry]), 0)
        self.assertEqual(len(store.recent_entries(connection, 0, 10)), 1)
        connection.close()


if __name__ == "__main__":
    unittest.main()
