"""
News Feed - pulls fresh headlines so each post is about something real.

Uses public RSS/Atom feeds only (no keys). Any feed that fails is skipped;
if all fail, the post is written without headlines, as before.
"""

import logging
import random
import re
import xml.etree.ElementTree as ET
from html import unescape
from typing import List

import requests

from config import NEWS_FEEDS

logger = logging.getLogger(__name__)

ATOM = "{http://www.w3.org/2005/Atom}"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; signals-bot/1.0; RSS reader)"}


def _clean(text: str) -> str:
    text = unescape(re.sub(r"<[^>]+>", " ", unescape(text or "")))
    return re.sub(r"\s+", " ", text).strip()


def parse_feed(xml_text: str, limit: int = 15) -> List[str]:
    """Return headline titles from an RSS 2.0 or Atom document."""
    root = ET.fromstring(xml_text)
    titles = []
    for item in root.iter("item"):
        t = item.find("title")
        if t is not None and t.text:
            titles.append(t.text)
    for entry in root.iter(f"{ATOM}entry"):
        t = entry.find(f"{ATOM}title")
        if t is not None and t.text:
            titles.append(t.text)
    out = []
    for t in titles:
        t = _clean(t)
        # Google News appends " - Publisher"; keep the headline only
        t = re.sub(r"\s+-\s+[^-]{2,40}$", "", t)
        if 15 <= len(t) <= 200:
            out.append(t)
    return out[:limit]


def fetch_headlines(count: int = 10) -> List[str]:
    """Fetch a shuffled mix of headlines from all configured feeds."""
    pool: List[str] = []
    for url in NEWS_FEEDS:
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            r.raise_for_status()
            pool.extend(parse_feed(r.text))
        except Exception as e:
            logger.warning(f"Feed skipped ({url}): {e}")
    seen, unique = set(), []
    for h in pool:
        key = h.lower()
        if key not in seen:
            seen.add(key)
            unique.append(h)
    random.shuffle(unique)
    logger.info(f"Fetched {len(unique)} headlines from {len(NEWS_FEEDS)} feeds")
    return unique[:count]
