"""Weekly pipeline orchestrator.

For each active firm in config/firms.json:
  1. Pull headlines from every connector listed for it in config/sources.json
     (RSS feeds, email alerts, and — once configured — Factiva/Mergermarket).
  2. Run the dedup gate (scripts/dedup.py) BEFORE anything touches Claude.
  3. Write the new, deduplicated articles to data/weekly/<firm>_<week>.json

This script never calls Claude. That's deliberate: it keeps token spend
limited to articles that have already survived the dedup gate, and lets
you sanity-check data/weekly/<firm>_<week>.json before spending anything
on the advisor-analysis step.

Usage:
    python scripts/run_weekly.py
"""

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from connectors import rss_connector, email_connector, factiva_connector, mergermarket_connector
from scripts.dedup import dedup, load_seen, save_seen

CONFIG_DIR = ROOT / "config"
WEEKLY_DIR = ROOT / "data" / "weekly"


def iso_week_label(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_firm(firm: dict, sources: list, week: str) -> None:
    raw = []
    for src in sources:
        if not src.get("enabled", True):
            continue
        kind = src.get("type")
        if kind == "rss":
            raw.extend(rss_connector.fetch(src["url"], src.get("name")))
        elif kind == "email":
            raw.extend(email_connector.fetch(src.get("label", "PE-Alerts")))
        elif kind == "factiva":
            raw.extend(factiva_connector.fetch(firm["name"]))
        elif kind == "mergermarket":
            raw.extend(mergermarket_connector.fetch(firm["name"]))
        else:
            print(f"[run_weekly] unknown source type: {kind}")

    seen = load_seen(firm["key"])
    new_articles, updated_seen = dedup(raw, seen)

    WEEKLY_DIR.mkdir(parents=True, exist_ok=True)
    out_path = WEEKLY_DIR / f"{firm['key']}_{week}.json"
    out_path.write_text(json.dumps(new_articles, indent=2, ensure_ascii=False), encoding="utf-8")
    save_seen(firm["key"], updated_seen)

    print(f"{firm['name']}: {len(raw)} found, {len(new_articles)} new after dedup -> {out_path}")


def main() -> None:
    firms = load_json(CONFIG_DIR / "firms.json")
    all_sources = load_json(CONFIG_DIR / "sources.json")
    week = iso_week_label(date.today())

    for firm in firms:
        if not firm.get("active", True):
            continue
        run_firm(firm, all_sources.get(firm["key"], []), week)


if __name__ == "__main__":
    main()
