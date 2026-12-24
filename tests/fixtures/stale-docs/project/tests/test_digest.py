import json
import unittest

from feedsync import digest, fetch

ENTRY = {"feed": "Blog", "title": "A <b>", "link": "https://example.com/a", "published": 1}


class DigestTests(unittest.TestCase):
    def test_html_escapes_titles(self):
        self.assertIn("A &lt;b&gt;", digest.to_html([ENTRY]))

    def test_json_round_trips(self):
        self.assertEqual(json.loads(digest.to_json([ENTRY])), [ENTRY])

    def test_parse_skips_items_without_link(self):
        document = "<rss><channel><item><title>x</title></item></channel></rss>"
        self.assertEqual(fetch.parse(document), [])


if __name__ == "__main__":
    unittest.main()
