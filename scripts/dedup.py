"""
Dedup gate for the PE weekly research pipeline.

Runs BEFORE any Claude call. Takes a batch of freshly scraped articles,
filters out anything that's a duplicate of something already seen in a
previous run (or within the same batch), and writes only the genuinely
new articles to this week's output file. The advisor-analysis step
should only ever be pointed at that output file, never at raw scrape
results, so token spend is limited to content Claude hasn't seen before.

Usage:
    python dedup.py --firm TPG --week 2026-W44 --input raw/tpg_2026-W44.json

Input JSON: a list of objects with at least "title", "url", "source", "published".
Output: data/weekly/<firm>_<week>.json  (new, deduplicated articles only)
State:  data/seen_<firm>.json            (fingerprint history, grows over time)
"""

import argparse
import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
WEEKLY_DIR = DATA_DIR / "weekly"

TITLE_SIMILARITY_THRESHOLD = 0.88  # near-duplicate titles (syndicated wire stories)


def normalize_title(title: str) -> str:
    title = title.lower().strip()
    title = re.sub(r"[^a-z0-9\s]", "", title)
    title = re.sub(r"\s+", " ", title)
    return title


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc.lower(), path, "", ""))


def is_near_duplicate_title(a: str, b: str) -> bool:
    return SequenceMatcher(None, a, b).ratio() >= TITLE_SIMILARITY_THRESHOLD


def load_seen(firm: str) -> list:
    path = DATA_DIR / f"seen_{firm.lower()}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return []


def save_seen(firm: str, seen: list) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / f"seen_{firm.lower()}.json"
    path.write_text(json.dumps(seen, indent=2, ensure_ascii=False), encoding="utf-8")


def dedup(articles: list, seen: list) -> tuple:
    """Returns (new_articles, updated_seen_list)."""
    kept = []
    seen_urls = {s["url"] for s in seen}
    seen_titles = [s["norm_title"] for s in seen]

    for article in articles:
        url = canonical_url(article["url"])
        norm_title = normalize_title(article["title"])

        if url in seen_urls:
            continue

        if any(is_near_duplicate_title(norm_title, t) for t in seen_titles):
            continue

        if any(is_near_duplicate_title(norm_title, normalize_title(k["title"])) for k in kept):
            continue

        kept.append({**article, "url": url})
        seen_urls.add(url)
        seen_titles.append(norm_title)

    updated_seen = seen + [
        {"url": a["url"], "norm_title": normalize_title(a["title"]), "title": a["title"]}
        for a in kept
    ]
    return kept, updated_seen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--firm", required=True, help="Firm key, e.g. TPG")
    parser.add_argument("--week", required=True, help="ISO week label, e.g. 2026-W44")
    parser.add_argument("--input", required=True, help="Path to raw scraped JSON")
    args = parser.parse_args()

    raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    seen = load_seen(args.firm)

    new_articles, updated_seen = dedup(raw, seen)

    WEEKLY_DIR.mkdir(parents=True, exist_ok=True)
    out_path = WEEKLY_DIR / f"{args.firm.lower()}_{args.week}.json"
    out_path.write_text(json.dumps(new_articles, indent=2, ensure_ascii=False), encoding="utf-8")

    save_seen(args.firm, updated_seen)

    print(f"Input articles:      {len(raw)}")
    print(f"New after dedup:      {len(new_articles)}")
    print(f"Filtered as dupes:    {len(raw) - len(new_articles)}")
    print(f"Written to:           {out_path}")
    print(f"Seen-history size:    {len(updated_seen)}")


if __name__ == "__main__":
    main()
