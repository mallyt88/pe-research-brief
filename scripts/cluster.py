"""
Event clustering + categorization — runs AFTER dedup.py, BEFORE Claude.

Why this exists: dedup.py only catches literal/near-literal duplicates
(the same wire text reprinted by several outlets). It will not catch two
genuinely different articles that cover the *same underlying deal* a day
apart with different wording — e.g. "IHH said to join race for TPG's
hospitals" (14 Oct) and "IHH eyes TPG's hospital assets for sale" (15
Oct). Those pass dedup.py as two distinct articles, which is correct for
dedup's job, but reads as redundant to a human on the page. This module
fixes that by grouping articles that mention the same tracked asset
*and* describe the same deal stage into one merged item with multiple
sources, instead of two near-identical cards.

It also tags every article/cluster with:
  - stage:  "acquisition" | "value_creation" | "exit" | "fundraising" | "uncategorized"
  - sector: from config/firms.json -> known_assets[].sector (fallback: null)
  - fund:   from config/firms.json -> known_assets[].fund   (fallback: null)

This is keyword-based, not NLP — it will miss nuance and should be
treated as a first pass. Tag an article manually (add a "stage",
"sector", or "fund" key directly on it before clustering) to override
the keyword guess for any article the heuristic gets wrong.

Usage (as a library, called from run_weekly.py):
    from scripts.cluster import classify_and_cluster
    clustered = classify_and_cluster(new_articles, firm_config)
"""

import re

STAGE_KEYWORDS = {
    # Checked in this order — "exit" is checked first because deal
    # coverage often contains the word "sale", which would otherwise
    # collide with less specific buy-side language.
    "exit": [
        "ipo", "prospectus", "listing", "bursa", "nasdaq", "nyse",
        "trade sale", "stake sale", "divest", "exit", "sell", "selling",
        "sale of", "for sale", "assets for sale", "bidders", "bidding",
        "race for", "join race", "buyer", "acquirer",
        "take private", "spin off", "spinoff",
    ],
    "acquisition": [
        "acquire", "acquisition", "acquires", "to buy", "agrees to buy",
        "buyout", "takes stake", "invests in", "stake in", "backs",
        "leads funding", "closes deal",
    ],
    "value_creation": [
        "expands", "expansion", "hires", "appoints", "launches",
        "follow-on", "platform", "partnership", "opens", "restructur",
        "refinanc", "operational", "names new", "senior hire",
    ],
    "fundraising": [
        # A new fund closing or raising capital — not a deal on a specific
        # asset, so it needs its own stage rather than forcing it into
        # acquisition/exit/value_creation (see the pipeline note this
        # produced in data/weekly/tpg_2026-W45_advisor_take.md).
        "closes debut", "closes new fund", "closes fund", "fund close",
        "first close", "second close", "final close", "raises $",
        "raises fund", "growth fund", "buyout fund", "credit fund",
        "debut fund", "capital commitments", "assets under management",
        "hard cap", "target fund",
    ],
}


def detect_stage(text: str) -> str:
    text_lower = text.lower()
    for stage, keywords in STAGE_KEYWORDS.items():
        if any(kw in text_lower for kw in keywords):
            return stage
    return "uncategorized"


def detect_asset(text: str, known_assets: list) -> dict:
    """Returns the matching known_assets entry, or None."""
    text_lower = text.lower()
    for asset in known_assets:
        if any(alias.lower() in text_lower for alias in asset.get("aliases", [asset["name"]])):
            return asset
    return None


def classify_article(article: dict, known_assets: list) -> dict:
    text = f"{article.get('title', '')} {article.get('summary', '')}"
    asset = detect_asset(text, known_assets)

    stage = article.get("stage") or detect_stage(text)
    sector = article.get("sector") or (asset["sector"] if asset else None)
    fund = article.get("fund") or (asset["fund"] if asset else None)
    asset_name = article.get("asset") or (asset["name"] if asset else None)

    return {**article, "stage": stage, "sector": sector, "fund": fund, "asset": asset_name}


def classify_and_cluster(articles: list, firm_config: dict) -> list:
    """
    1. Tags each article with stage/sector/fund/asset.
    2. Groups articles that share (asset, stage) into one item —
       the richest/most recent article becomes the primary text, the
       rest are listed as additional sources rather than separate cards.
    3. Articles with no matched known asset are left unclustered (we
       can't confidently say two untracked articles are the same event).

    Returns a list of items, each either a single tagged article or a
    merged cluster: {..., "sources": [{"source", "url", "published"}, ...]}.
    """
    known_assets = firm_config.get("known_assets", [])
    tagged = [classify_article(a, known_assets) for a in articles]

    clusters = {}
    standalone = []

    for article in tagged:
        if not article["asset"]:
            standalone.append(article)
            continue
        key = (article["asset"], article["stage"])
        clusters.setdefault(key, []).append(article)

    merged = []
    for group in clusters.values():
        # Most recently published article becomes the primary (richest
        # context is usually the latest report); others become extra
        # sources rather than their own card.
        group_sorted = sorted(group, key=lambda a: a.get("published", ""), reverse=True)
        primary, *rest = group_sorted
        primary = dict(primary)
        primary["sources"] = [
            {"source": a.get("source"), "url": a.get("url"), "published": a.get("published")}
            for a in group_sorted
        ]
        if rest:
            primary["merged_count"] = len(rest)
        merged.append(primary)

    for article in standalone:
        article = dict(article)
        article["sources"] = [
            {"source": article.get("source"), "url": article.get("url"), "published": article.get("published")}
        ]
        merged.append(article)

    return merged
