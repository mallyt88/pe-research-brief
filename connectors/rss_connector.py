"""RSS/Atom connector — free, no credentials needed.

Fetches one or more RSS/Atom feeds and returns articles in the common
shape the dedup script expects: {"title", "url", "source", "published"}.
Uses only the Python standard library (urllib + xml.etree), so it works
with no extra packages to install.

Good free sources to point this at: DealStreetAsia, The Edge Malaysia,
PR Newswire/Business Wire, SEC/regulator filing feeds, or a Google News
search URL (https://news.google.com/rss/search?q=...).
"""

import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


def fetch(feed_url: str, source_name: str = None) -> list:
    req = urllib.request.Request(feed_url, headers={"User-Agent": "Mozilla/5.0 (research-bot)"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()

    root = ET.fromstring(raw)
    articles = []

    for item in root.findall(".//item"):  # RSS 2.0
        title = _text(item, "title")
        link = _text(item, "link")
        if not title or not link:
            continue
        articles.append({
            "title": title.strip(),
            "url": link.strip(),
            "source": source_name or _domain(link),
            "published": _normalize_date(_text(item, "pubDate")),
        })

    for entry in root.findall(".//atom:entry", ATOM_NS):  # Atom
        title = _text(entry, "atom:title", ATOM_NS)
        link_el = entry.find("atom:link", ATOM_NS)
        link = link_el.get("href") if link_el is not None else None
        if not title or not link:
            continue
        articles.append({
            "title": title.strip(),
            "url": link.strip(),
            "source": source_name or _domain(link),
            "published": _normalize_date(_text(entry, "atom:updated", ATOM_NS)),
        })

    return articles


def fetch_many(sources: list) -> list:
    """Fetch several feeds, skipping any that fail, and merge the results."""
    all_articles = []
    for entry in sources:
        url = entry["url"] if isinstance(entry, dict) else entry
        name = entry.get("name") if isinstance(entry, dict) else None
        try:
            all_articles.extend(fetch(url, name))
        except Exception as exc:
            print(f"[rss_connector] skipped {url}: {exc}")
    return all_articles


def _text(el, tag, ns=None):
    found = el.find(tag, ns) if ns else el.find(tag)
    return found.text if found is not None else None


def _domain(url: str) -> str:
    return urlsplit(url).netloc


def _normalize_date(raw: str) -> str:
    if not raw:
        return ""
    try:
        return parsedate_to_datetime(raw).date().isoformat()
    except Exception:
        return raw[:10]
