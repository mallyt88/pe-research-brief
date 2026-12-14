"""
Exit-likelihood scoring for the SEA specialty healthcare entity watchlist.

Separate from the main Firmwatch pipeline (config/, scripts/, connectors/)
by design — this tracks TARGET companies (things that could be acquired),
the main pipeline tracks SPONSOR firms (things that do the acquiring).
Same underlying discipline (dedup/cluster before any Claude call) will
apply once this gets its own weekly connectors; for now this is a first
pass scored from the source workbook's existing research.

SCORING MODEL (agreed with the user 2026-12-06):
  score = baseline_anchor + decayed_delta_from_news_signal + years_held_modifier
  - Status bucket sets an anchor (what's really driving the score):
      active_process / dual_track   -> anchor 9
      rumored_exploration           -> anchor 6
      partial_exit_overhang         -> anchor 5
      soft_forward_signal           -> anchor 3   (e.g. "may consider a listing")
      fresh_entry                   -> anchor 1   (PE just bought in, <2y held)
      fully_exited                  -> anchor 0.5 (flat, no decay/modifier applies)
      no_signal                     -> anchor 1   (flat baseline per the user's call:
                                                    don't guess at founder-succession
                                                    or conglomerate-portfolio proxies
                                                    yet — wait for real news)
  - Recency decay on the delta above the no_signal baseline (1.0):
      <3 months old      -> x1.0
      3-12 months old     -> x0.6
      >12 months / undated -> x0.3
    A fresh pipeline hit reconfirming the same signal resets decay to x1.0.
  - Years-held modifier: +1 if PE-backed and years_held >= 6 (aging past a
    typical 4-7yr PE hold period raises exit pressure), but only within the
    rumored_exploration / soft_forward_signal / no_signal buckets - the top
    bucket is already maxed out, and fully_exited/fresh_entry ignore it.

LIMITATION: bucket + signal-age are assigned by hand below (OVERRIDES), not
regex-detected, because "what's actually happening" in an exit-signal
sentence needs reading, not keyword matching. Add new rows to OVERRIDES as
the weekly pipeline (once built) finds fresh news; everything else falls
back to the flat no_signal baseline, which is the deliberate, honest
default for the 41 entities with no sponsor/no signal today.
"""

import pandas as pd
from pathlib import Path

SOURCE_XLSX = Path(r"C:\Users\user\Downloads\SEA Specialty Healthcare Entities (S$50m+ SEA revenue).xlsx")
OUTPUT_JSON = Path(__file__).resolve().parent / "entity_scores.json"

ANCHORS = {
    "active_process": 9,
    "rumored_exploration": 6,
    "partial_exit_overhang": 5,
    "soft_forward_signal": 3,
    "fresh_entry": 1,
    "fully_exited": 0.5,
    "no_signal": 1,
}

# signal_age_months: None means "undated" (treated as >12mo, most conservative)
OVERRIDES = {
    "Asia OneHealthcare (A1Health)": {
        "bucket": "active_process", "signal_age_months": 2,
        "why": "Draft IPO prospectus filed Oct 2026 (Bursa Malaysia), dual-track with a trade sale at ~MYR 30bn valuation — the most concrete, most recent signal in the whole set.",
    },
    "Metro Pacific Health (MPH)": {
        "bucket": "active_process", "signal_age_months": 8,
        "why": "KKR/GIC hired banks Sept 2024 to sell their 80% stake (~$3.2bn headline valuation). Bids came in below target through Nov 2025/Jan 2026, and the sale was formally postponed Apr 2026 over a valuation gap (KKR wanted ~20x EBITDA vs bids of 10-15x). MPIC still wants to buy an additional ~30%. No public update since Apr 2026 (~8 months) - paused on price, not dead, but needs reconfirmation.",
    },
    "HMI Medical (Health Management International)": {
        "bucket": "rumored_exploration", "signal_age_months": 9,
        "why": "EQT reportedly exploring a sale of its stake (~US$600m, WSJ) — reported, not a confirmed/launched process.",
    },
    "Foundation Healthcare": {
        "bucket": "partial_exit_overhang", "signal_age_months": 5,
        "why": "IPO'd Jul 2026 but only partial liquidity (S$242m raised) — SeaTown likely still holds a stake to sell down further over time.",
    },
    "Tamarind Health": {
        "bucket": "soft_forward_signal", "signal_age_months": None,
        "why": "\"Combined group may consider an SGX listing\" reads as a sponsor's long-range roadmap comment, not an active process — Templewater only entered in 2025.",
    },
    "FV Hospital (subsidiary of TMG)": {
        "bucket": "fully_exited", "signal_age_months": None,
        "why": "Quadria already sold to TMG, completed Dec 2023 — no PE overhang left.",
    },
    "Sunway Healthcare": {
        "bucket": "fully_exited", "signal_age_months": None,
        "why": "GIC's final ~5% tranche sold at IPO, Oct 2026 — exit essentially complete.",
    },
    "Avisena Healthcare": {
        "bucket": "fresh_entry", "signal_age_months": None,
        "why": "KKR's stake is a brand-new deal (Sept 2026) — a sponsor that just bought in is not about to sell.",
    },
}


BUILD_DATE = "2026-12-14"  # update this whenever the scorer is re-run with fresh research


def decay_multiplier(months) -> float:
    if months is None:
        return 0.3
    if months < 3:
        return 1.0
    if months <= 12:
        return 0.6
    return 0.3


def freshness_tier(months) -> str:
    """Same tiering as decay_multiplier, but as a label for display rather
    than a score multiplier - this is what Gap #1 (staleness being invisible)
    is meant to fix: a reader should see this, not have to infer it."""
    if months is None:
        return "stale"
    if months < 3:
        return "fresh"
    if months <= 12:
        return "aging"
    return "stale"


def score_row(entity: str, pe_sponsor, years_held) -> dict:
    override = OVERRIDES.get(entity)
    if override:
        bucket = override["bucket"]
        anchor = ANCHORS[bucket]
        why = override["why"]
        if bucket in ("fully_exited", "fresh_entry"):
            score = anchor
            multiplier = None
            freshness = "static"  # resolved/fixed status - "how old" doesn't apply
        else:
            delta = anchor - ANCHORS["no_signal"]
            multiplier = decay_multiplier(override["signal_age_months"])
            score = ANCHORS["no_signal"] + delta * multiplier
            freshness = freshness_tier(override["signal_age_months"])
            if bucket in ("rumored_exploration", "soft_forward_signal") and pd.notna(years_held) and years_held >= 6:
                score += 1
    else:
        bucket = "no_signal"
        multiplier = None
        freshness = "static"  # no signal exists to age - this just means "unchecked/nothing found"
        score = ANCHORS["no_signal"]
        why = "No PE sponsor or public exit signal found in the source research." if pd.isna(pe_sponsor) \
            else "PE-backed but no exit signal reported yet."
        if pd.notna(years_held) and years_held >= 6:
            score += 1
            why += f" (PE-held {years_held:.0f}y, past typical 4-7y hold — small structural nudge.)"

    return {
        "bucket": bucket,
        "score": round(min(10, max(0, score)), 1),
        "why": why,
        "freshness": freshness,
        "last_checked": BUILD_DATE,
    }


def main():
    df = pd.read_excel(SOURCE_XLSX, sheet_name="Entities")

    results = []
    for _, row in df.iterrows():
        scoring = score_row(row["Entity"], row["PE / financial sponsor"], row["Years held"])
        override = OVERRIDES.get(row["Entity"])
        original_signal = None if pd.isna(row["Exit signals"]) else row["Exit signals"]
        # Prefer the hand-researched override's reasoning for display, since
        # it reflects the latest check (e.g. Metro Pacific Health's original
        # "stalled Nov 2025" was superseded by confirmed Apr 2026 reporting);
        # the raw spreadsheet text is kept in `original_exit_signal` so it's
        # never silently lost, just not what's shown by default.
        display_signal = override["why"] if override else original_signal

        results.append({
            "entity": row["Entity"],
            "country": row["Country"],
            "specialty": row["Specialty / segment"],
            "sea_revenue_sgdm": None if pd.isna(row["SEA revenue (S$m)"]) else round(row["SEA revenue (S$m)"], 1),
            "ownership": row["Ownership"],
            "pe_sponsor": None if pd.isna(row["PE / financial sponsor"]) else row["PE / financial sponsor"],
            "years_held": None if pd.isna(row["Years held"]) else int(row["Years held"]),
            "exit_signals": display_signal,
            "original_exit_signal": original_signal,
            "source": row["Source"],
            **scoring,
        })

    results.sort(key=lambda r: r["score"], reverse=True)

    import json
    OUTPUT_JSON.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Scored {len(results)} entities -> {OUTPUT_JSON}")
    print("\nTop 10:")
    for r in results[:10]:
        print(f"  {r['score']:>4} | {r['entity']} ({r['bucket']})")


if __name__ == "__main__":
    main()
