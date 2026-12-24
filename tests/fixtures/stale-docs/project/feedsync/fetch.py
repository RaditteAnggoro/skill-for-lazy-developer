"""Download and parse RSS 2.0 feeds."""

import logging
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

log = logging.getLogger(__name__)


def parse(document):
    entries = []
    for item in ET.fromstring(document).iter("item"):
        link = (item.findtext("link") or "").strip()
        if not link:
            continue
        date = item.findtext("pubDate")
        entries.append(
            {
                "link": link,
                "title": (item.findtext("title") or link).strip(),
                "published": int(parsedate_to_datetime(date).timestamp()) if date else 0,
            }
        )
    return entries


def fetch_one(url, timeout, user_agent):
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return parse(response.read())


def fetch_all(urls, timeout, user_agent, workers):
    """Return {url: entries}. A feed that fails is logged and left out."""

    def attempt(url):
        try:
            return url, fetch_one(url, timeout, user_agent)
        except (OSError, ValueError, ET.ParseError) as error:
            log.warning("skipping %s: %s", url, error)
            return url, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return {url: entries for url, entries in pool.map(attempt, urls) if entries is not None}
