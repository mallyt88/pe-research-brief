"""
Builds docs/healthcare.html ("Industries" in the site nav) from
healthcare/entity_scores.json, healthcare/trends.json and
healthcare/matrix_data.json.

Site IA (as of the Sponsors/Industries split): docs/index.html owns
everything sponsor-centric (weekly brief, Approaching Year 5, and the
Sponsor Holdings tab - moved here from this file). This page owns
everything industry-centric, in two tabs:
  - "Targets": who might get sold - the ranked entity table + Top 5 +
    the Hold Age x Deal Size matrix, all answering the same question.
  - "Trends": why it's happening, what's next - the 6 trend clusters,
    regression drivers, next-5-to-watch.

Note: the "Approaching Year 5 (2022 Entries)" cross-sector hold-period
radar (healthcare/year5_watch.json) was tried here first, then moved to
docs/index.html, since that data is cross-sector, not healthcare-specific.
The "Private Equity Sponsors" view was tried here too, then moved to
docs/index.html for the same reason (Dec 2026 IA restructure).

Run after healthcare/score_entities.py (which produces entity_scores.json).

Usage:
    python healthcare/score_entities.py
    python healthcare/build_page.py
"""

import html
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCORES_JSON = Path(__file__).resolve().parent / "entity_scores.json"
TRENDS_JSON = Path(__file__).resolve().parent / "trends.json"
MATRIX_JSON = Path(__file__).resolve().parent / "matrix_data.json"
OUTPUT_HTML = ROOT / "docs" / "healthcare.html"

BUCKET_LABELS = {
    "active_process": "Active / Dual-Track",
    "rumored_exploration": "Rumored Exploration",
    "partial_exit_overhang": "Partial Exit, Overhang",
    "soft_forward_signal": "Soft Forward Signal",
    "fresh_entry": "Fresh PE Entry",
    "fully_exited": "Fully Exited",
    "no_signal": "No Signal",
}


FRESHNESS_LABELS = {
    "fresh": "Fresh",
    "aging": "Aging",
    "stale": "Stale",
    "static": "Unchanged",
}

# Sponsors that are also tracked on the main PE weekly brief (docs/index.html),
# mapped to that page's anchor id - lets the two pages cross-link (Gap #3).
FIRMWATCH_FIRMS = {
    "TPG": "tpg",
    "EQT": "eqt",
    "SeaTown": "seatown",
}


def sponsor_root(name: str) -> str:
    """Normalize 'KKR (with GIC)' / 'KKR (minority, ~20-25%)' / 'KKR' -> 'KKR'."""
    return re.sub(r"\s*\(.*$", "", name).strip()


def sponsor_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def trend_badge_html(entity_name: str, entity_tags: dict, clusters_by_id: dict) -> str:
    cluster_id = entity_tags.get(entity_name)
    if not cluster_id:
        return ""
    cluster = clusters_by_id.get(cluster_id)
    if not cluster:
        return ""
    return f'<a href="#trend-{esc(cluster_id)}" class="trend-badge">{esc(cluster["name"])}</a>'


def trend_cluster_html(cluster: dict, entity_tags: dict) -> str:
    examples = "".join(
        f'<li>{esc(ex["text"])} '
        + (f'<a href="{esc(ex["source"])}" target="_blank" rel="noopener">source →</a>' if ex.get("source") else "")
        + "</li>"
        for ex in cluster.get("examples", [])
    )
    tagged_entities = [name for name, cid in entity_tags.items() if cid == cluster["id"]]
    tracked = (
        '<div class="last-checked" style="margin-top:10px;">Tracked entities in this cluster: '
        + ", ".join(esc(n) for n in tagged_entities) + "</div>"
        if tagged_entities else
        '<div class="last-checked" style="margin-top:10px;">Geography/macro theme - not mapped to a single tracked entity.</div>'
    )
    rank_note = f'<span class="tag tag-meta">{esc(cluster["rank_note"])}</span>' if cluster.get("rank_note") else ""
    return f"""
      <div class="card" id="trend-{esc(cluster['id'])}">
        <div class="tags">{rank_note}</div>
        <h3>{esc(cluster['name'])}</h3>
        <p>{esc(cluster['summary'])}</p>
        <ul style="font-size: 14px; line-height: 1.6; color: var(--body-text); margin: 0 0 10px 0; padding-left: 18px;">{examples}</ul>
        {tracked}
      </div>"""


def freshness_badge_html(r: dict) -> str:
    tier = r.get("freshness", "static")
    label = FRESHNESS_LABELS.get(tier, tier)
    return f'<span class="freshness-badge {tier}">{label}</span>'


def score_color(score: float) -> str:
    if score >= 7:
        return "#1E1C18"
    if score >= 4:
        return "#8A5A2B"
    return "#B8AC96"


def esc(value) -> str:
    return html.escape(str(value)) if value is not None else ""


def build_matrix_svg(matrix: dict) -> str:
    """Hold-age (x) x deal-size (y, log scale) scatter, as plain inline SVG -
    no charting library, consistent with this project's zero-dependency
    pages. Filled dots = reported deal size; hollow dots = estimated."""
    plot_x0, plot_x1 = 90, 660
    plot_y0, plot_y1 = 30, 400
    x_max_years = 8
    y_min, y_max = 70, 1500  # USD millions, log scale

    def x_px(years):
        return plot_x0 + (years / x_max_years) * (plot_x1 - plot_x0)

    def y_px(deal_size_m):
        frac = (math.log10(deal_size_m) - math.log10(y_min)) / (math.log10(y_max) - math.log10(y_min))
        return plot_y1 - frac * (plot_y1 - plot_y0)

    aged_x = x_px(matrix["aged_threshold_years"])
    size_y = y_px(matrix["size_threshold_usd_m"])

    parts = [
        f'<svg viewBox="0 0 740 460" xmlns="http://www.w3.org/2000/svg" style="width:100%; height:auto; font-family: \'Source Sans 3\', sans-serif;">',
        # Quadrant tints
        f'<rect x="{aged_x}" y="{plot_y0}" width="{plot_x1-aged_x}" height="{size_y-plot_y0}" fill="#F0EBDB" opacity="0.6"/>',
        # Axes
        f'<line x1="{plot_x0}" y1="{plot_y0}" x2="{plot_x0}" y2="{plot_y1}" stroke="#1E1C18" stroke-width="1.5"/>',
        f'<line x1="{plot_x0}" y1="{plot_y1}" x2="{plot_x1}" y2="{plot_y1}" stroke="#1E1C18" stroke-width="1.5"/>',
        # Quadrant divider lines
        f'<line x1="{aged_x}" y1="{plot_y0}" x2="{aged_x}" y2="{plot_y1}" stroke="#B8AC96" stroke-width="1" stroke-dasharray="4 3"/>',
        f'<line x1="{plot_x0}" y1="{size_y}" x2="{plot_x1}" y2="{size_y}" stroke="#B8AC96" stroke-width="1" stroke-dasharray="4 3"/>',
    ]

    # X-axis ticks (years)
    for yr in range(0, x_max_years + 1, 2):
        xp = x_px(yr)
        parts.append(f'<line x1="{xp}" y1="{plot_y1}" x2="{xp}" y2="{plot_y1+5}" stroke="#1E1C18"/>')
        parts.append(f'<text x="{xp}" y="{plot_y1+20}" font-size="11" fill="#847C6C" text-anchor="middle">{yr}y</text>')
    parts.append(f'<text x="{(plot_x0+plot_x1)/2}" y="{plot_y1+42}" font-size="12" fill="#3A362E" text-anchor="middle" font-weight="600">Years held by PE sponsor</text>')

    # Y-axis ticks (deal size, log)
    for val in [100, 300, 1000]:
        yp = y_px(val)
        parts.append(f'<line x1="{plot_x0-5}" y1="{yp}" x2="{plot_x0}" y2="{yp}" stroke="#1E1C18"/>')
        parts.append(f'<text x="{plot_x0-10}" y="{yp+4}" font-size="11" fill="#847C6C" text-anchor="end">${val}m</text>')
    parts.append(f'<text x="18" y="{(plot_y0+plot_y1)/2}" font-size="12" fill="#3A362E" text-anchor="middle" font-weight="600" transform="rotate(-90 18 {(plot_y0+plot_y1)/2})">Deal size (log scale)</text>')

    # Quadrant labels
    parts.append(f'<text x="{(aged_x+plot_x1)/2}" y="{plot_y0+16}" font-size="11" fill="#8A5A2B" text-anchor="middle" font-weight="700">PRIME EXIT CANDIDATES</text>')
    parts.append(f'<text x="{(plot_x0+aged_x)/2}" y="{plot_y0+16}" font-size="11" fill="#B8AC96" text-anchor="middle" font-weight="700">RECENT LARGE BETS</text>')
    parts.append(f'<text x="{(aged_x+plot_x1)/2}" y="{plot_y1-8}" font-size="11" fill="#B8AC96" text-anchor="middle" font-weight="700">AGED, LOWER PRIORITY</text>')
    parts.append(f'<text x="{(plot_x0+aged_x)/2}" y="{plot_y1-8}" font-size="11" fill="#B8AC96" text-anchor="middle" font-weight="700">NEW / LOW PRIORITY</text>')

    # Points
    for p in matrix["points"]:
        px, py = x_px(p["years_held"]), y_px(p["deal_size_usd_m"])
        if p["confidence"] == "reported":
            parts.append(f'<circle cx="{px}" cy="{py}" r="8" fill="#8A5A2B" stroke="#fff" stroke-width="1.5"/>')
        else:
            parts.append(f'<circle cx="{px}" cy="{py}" r="8" fill="#F4F2ED" stroke="#8A5A2B" stroke-width="2" stroke-dasharray="2 1.5"/>')
        short_name = p["entity"].split(" (")[0]
        parts.append(f'<text x="{px+11}" y="{py+4}" font-size="11" fill="#1E1C18">{esc(short_name)}</text>')

    parts.append("</svg>")
    return "".join(parts)


def entity_row_html(r: dict, entity_tags: dict, clusters_by_id: dict) -> str:
    sig = esc(r["exit_signals"]) if r["exit_signals"] else '<span style="color:#B8AC96;">—</span>'
    sponsor = esc(r["pe_sponsor"]) if r["pe_sponsor"] else '<span style="color:#B8AC96;">—</span>'
    source = f'<a href="{esc(r["source"])}" target="_blank" rel="noopener">source →</a>' if r.get("source") else ""
    firmwatch_anchor = FIRMWATCH_FIRMS.get(sponsor_root(r["pe_sponsor"])) if r["pe_sponsor"] else None
    if firmwatch_anchor:
        source += f' <a href="index.html#{firmwatch_anchor}">brief →</a>'
    trend = trend_badge_html(r["entity"], entity_tags, clusters_by_id)
    return f"""
        <tr id="entity-{sponsor_slug(r['entity'])}">
          <td class="score-cell" style="color:{score_color(r['score'])};">{r['score']}</td>
          <td>{esc(r['entity'])}</td>
          <td>{esc(r['country'])}</td>
          <td><span class="bucket-tag">{BUCKET_LABELS.get(r['bucket'], r['bucket'])}</span>{f'<br>{trend}' if trend else ''}</td>
          <td>{freshness_badge_html(r)}<div class="last-checked">Checked {esc(r['last_checked'])}</div></td>
          <td>{sponsor}</td>
          <td>{sig} {source}</td>
        </tr>"""


def short_reason(text: str, limit: int = 150) -> str:
    if not text:
        return ""
    first_sentence = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
    if len(first_sentence) <= limit:
        return first_sentence
    return first_sentence[: limit - 1].rsplit(" ", 1)[0] + "…"


def top5_card_html(rank: int, r: dict, entity_tags: dict, clusters_by_id: dict) -> str:
    trend = trend_badge_html(r["entity"], entity_tags, clusters_by_id)
    return f"""
        <div class="rank-card">
          <div class="rank-num">{rank}</div>
          <div class="rank-body">
            <div class="rank-head">
              <h3>{esc(r['entity'])}</h3>
              <div class="rank-score" style="color:{score_color(r['score'])};">{r['score']}<span class="rank-score-of">/10</span></div>
            </div>
            <div class="rank-meta">{esc(r['country'])} &middot; <span class="bucket-tag">{BUCKET_LABELS.get(r['bucket'], r['bucket'])}</span>{f" &middot; Sponsor: {esc(r['pe_sponsor'])}" if r['pe_sponsor'] else ""} &middot; {freshness_badge_html(r)} <span class="last-checked">checked {esc(r['last_checked'])}</span>{f' &middot; {trend}' if trend else ''}</div>
            <p class="rank-reason">{esc(short_reason(r['exit_signals']))}</p>
          </div>
        </div>"""


def sponsor_card_html(sponsor: str, rows: list) -> str:
    rows_sorted = sorted(rows, key=lambda r: r["score"], reverse=True)
    holdings = "".join(
        f'<div class="kv"><span><a href="healthcare.html#entity-{sponsor_slug(r["entity"])}">{esc(r["entity"])}</a> ({esc(r["country"])})</span>'
        f'<span style="color:{score_color(r["score"])}; font-weight:600;">{r["score"]}/10</span></div>'
        for r in rows_sorted
    )
    top_score = max(r["score"] for r in rows)
    firmwatch_anchor = FIRMWATCH_FIRMS.get(sponsor)
    cross_link = (
        f'<div class="cross-link"><a href="#{firmwatch_anchor}">'
        f'→ This week\'s news on {esc(sponsor)}</a></div>'
        if firmwatch_anchor else ""
    )
    return f"""
      <div class="card" id="sponsor-{sponsor_slug(sponsor)}">
        <div class="tags">
          <span class="tag tag-meta">{len(rows)} SEA healthcare holding{"s" if len(rows) != 1 else ""}</span>
          <span class="tag tag-meta">Highest score: {top_score}/10</span>
        </div>
        <h3>{esc(sponsor)}</h3>
        <div style="margin-top: 10px;">{holdings}</div>
        {cross_link}
      </div>"""


def main():
    results = json.loads(SCORES_JSON.read_text(encoding="utf-8"))
    results_sorted = sorted(results, key=lambda r: r["score"], reverse=True)

    trends = json.loads(TRENDS_JSON.read_text(encoding="utf-8"))
    entity_tags = trends["entity_tags"]
    clusters_by_id = {c["id"]: c for c in trends["clusters"]}

    top5 = results_sorted[:5]
    top5_html = "".join(top5_card_html(i + 1, r, entity_tags, clusters_by_id) for i, r in enumerate(top5))

    entity_rows = "".join(entity_row_html(r, entity_tags, clusters_by_id) for r in results_sorted)

    # Note: sponsor_card_html() is still used, but only by the throwaway script
    # that regenerates docs/index.html's Sponsor Holdings tab content - not
    # called here anymore now that view belongs to the Sponsors page.

    active_count = sum(1 for r in results if r["bucket"] not in ("no_signal", "fully_exited"))

    trend_clusters_html = "".join(trend_cluster_html(c, entity_tags) for c in trends["clusters"])
    drivers_rows = "".join(
        f"<tr><td>{esc(d['driver'])}</td><td style=\"text-align:center;\">{'&uarr;' if d['direction']=='up' else '&darr;'}</td><td>{esc(d['evidence'])}</td></tr>"
        for d in trends["drivers"]
    )
    next_trends_html = "".join(f"<li style='margin-bottom:8px;'>{esc(t)}</li>" for t in trends["next_trends"])

    matrix = json.loads(MATRIX_JSON.read_text(encoding="utf-8"))
    matrix_svg = build_matrix_svg(matrix)
    matrix_no_data_html = "".join(
        f'<li>{esc(e["entity"])}: {esc(e["why"])}</li>' for e in matrix.get("no_data", [])
    )
    matrix_excluded_html = "".join(
        f'<li>{esc(e["entity"])}: {esc(e["why"])}</li>' for e in matrix.get("excluded", [])
    )

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Firmwatch — SEA Healthcare Exit Watch</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&family=Source+Sans+3:wght@400;600;700&display=swap" rel="stylesheet">
<style>
  :root {{
    --bg: #F4F2ED; --ink: #1E1C18; --accent: #8A5A2B; --accent-dark: #5F3C18;
    --card-border: #E3DDCC; --muted: #847C6C; --body-text: #3A362E;
    --card-tint: #F7F3E8; --tag-bg: #F0EBDB; --tag-text: #6B5A3A; --gold: #C9A876; --quiet: #D8CFBE;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: 'Source Sans 3', system-ui, sans-serif; background: var(--bg); color: var(--ink); }}
  a {{ color: var(--accent); text-decoration: none; }}
  a:hover {{ color: var(--accent-dark); text-decoration: underline; }}
  h1, h2, h3 {{ font-family: 'Source Serif 4', Georgia, serif; margin: 0; }}
  .wrap {{ width: 100%; max-width: 1200px; margin: 0 auto; box-sizing: border-box; padding: 0 20px; }}
  .topbar {{ width: 100%; background: var(--ink); }}
  .topbar-inner {{ max-width: 1200px; margin: 0 auto; padding: 14px 20px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }}
  .brand {{ display: flex; align-items: baseline; gap: 10px; }}
  .brand-name {{ font-family: 'Source Serif 4', Georgia, serif; font-size: 20px; color: var(--bg); letter-spacing: 0.3px; }}
  .brand-sub {{ font-size: 13px; color: var(--gold); }}
  .nav {{ display: flex; gap: 24px; font-size: 14px; }}
  .nav a {{ color: var(--quiet); }}
  .nav a.nav-active {{ color: var(--gold); font-weight: 700; border-bottom: 2px solid var(--gold); padding-bottom: 2px; }}
  .masthead {{ padding: 40px 0 28px 0; }}
  .masthead-row {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 16px; border-bottom: 2px solid var(--ink); padding-bottom: 20px; }}
  .eyebrow {{ font-size: 13px; letter-spacing: 1.5px; text-transform: uppercase; color: var(--accent); margin-bottom: 8px; }}
  h1 {{ font-size: 36px; }}
  .meta {{ text-align: right; font-size: 14px; color: #5B564C; }}
  .callout {{ background: var(--ink); border-radius: 4px; padding: 26px; margin: 28px 0; }}
  .callout-label {{ font-size: 12px; letter-spacing: 1px; text-transform: uppercase; color: var(--gold); margin-bottom: 10px; }}
  .callout p {{ font-size: 15px; line-height: 1.7; color: #EDE8DC; margin: 0 0 14px 0; }}
  .callout p:last-child {{ margin-bottom: 0; }}
  .top5-section {{ margin: 32px 0 40px 0; }}
  .top5-heading {{ display: flex; align-items: baseline; justify-content: space-between; gap: 12px; border-bottom: 2px solid var(--ink); padding-bottom: 10px; margin-bottom: 18px; }}
  .top5-heading h2 {{ font-size: 24px; }}
  .top5-heading span {{ font-size: 13px; color: var(--muted); }}
  .rank-card {{ display: flex; gap: 18px; background: #fff; border: 1px solid var(--card-border); border-radius: 4px; padding: 20px 22px; margin-bottom: 12px; transition: box-shadow 0.15s ease, border-color 0.15s ease; }}
  .rank-card:hover {{ box-shadow: 0 2px 10px rgba(30,28,24,0.08); border-color: var(--gold); }}
  .card {{ transition: box-shadow 0.15s ease; }}
  tbody tr:hover td {{ background: var(--card-tint); }}
  .rank-num {{ font-family: 'Source Serif 4', Georgia, serif; font-size: 28px; font-weight: 600; color: var(--quiet); width: 34px; flex: none; }}
  .rank-body {{ flex: 1; min-width: 0; }}
  .rank-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 10px; }}
  .rank-head h3 {{ font-size: 19px; }}
  .rank-score {{ font-family: 'Source Serif 4', Georgia, serif; font-size: 24px; font-weight: 700; white-space: nowrap; }}
  .rank-score-of {{ font-size: 14px; font-weight: 400; color: var(--muted); }}
  .rank-meta {{ font-size: 13px; color: var(--muted); margin: 4px 0 8px 0; }}
  .rank-reason {{ font-size: 14px; line-height: 1.5; color: var(--body-text); margin: 0; }}
  .methodology-section {{ margin-top: 20px; }}
  .tabs {{ display: flex; gap: 10px; margin-bottom: 24px; }}
  .tab-btn {{ font-family: 'Source Sans 3', sans-serif; font-size: 14px; font-weight: 600; padding: 10px 18px; border-radius: 4px; border: 1px solid var(--card-border); background: #fff; color: var(--body-text); cursor: pointer; transition: border-color 0.15s ease, background 0.15s ease; }}
  .tab-btn:hover {{ border-color: var(--accent); }}
  .tab-btn.active {{ background: var(--ink); color: var(--bg); border-color: var(--ink); }}
  .tab-btn.active:hover {{ border-color: var(--ink); }}
  .view {{ display: none; }}
  .view.active {{ display: block; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid var(--card-border); border-radius: 4px; overflow: hidden; }}
  .table-scroll {{ position: relative; overflow-x: auto; border-radius: 4px; }}
  .table-scroll table {{ min-width: 760px; }}
  .table-scroll::after {{ content: ""; position: absolute; top: 0; right: 0; bottom: 0; width: 28px; background: linear-gradient(to right, transparent, rgba(255,255,255,0.95)); pointer-events: none; }}
  .scroll-hint {{ display: none; font-size: 12px; color: var(--muted); margin-bottom: 8px; }}
  @media (max-width: 760px) {{
    .scroll-hint {{ display: block; }}
  }}
  .matrix-scroll {{ overflow-x: auto; }}
  .matrix-scroll svg {{ min-width: 620px; }}
  thead th {{ text-align: left; font-size: 12px; letter-spacing: 0.5px; text-transform: uppercase; color: var(--muted); padding: 12px 14px; border-bottom: 2px solid var(--ink); background: var(--card-tint); }}
  tbody td {{ padding: 12px 14px; font-size: 14px; color: var(--body-text); border-bottom: 1px solid var(--card-border); vertical-align: top; }}
  tbody tr:last-child td {{ border-bottom: none; }}
  .score-cell {{ font-weight: 700; font-size: 16px; text-align: right; }}
  .num-cell {{ text-align: right; }}
  .bucket-tag {{ font-size: 11px; letter-spacing: 0.3px; text-transform: uppercase; background: var(--tag-bg); color: var(--tag-text); padding: 3px 8px; border-radius: 3px; border: 1px solid var(--card-border); white-space: nowrap; }}
  .trend-badge {{ display: inline-block; font-size: 10px; letter-spacing: 0.3px; text-transform: uppercase; background: var(--accent); color: #fff; padding: 2px 7px; border-radius: 3px; white-space: nowrap; margin-top: 4px; }}
  .trend-badge:hover {{ background: var(--accent-dark); color: #fff; text-decoration: none; }}
  .drivers-table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin: 10px 0 20px 0; }}
  .drivers-table th {{ text-align: left; padding: 8px 10px; background: var(--card-tint); border-bottom: 2px solid var(--ink); font-size: 11px; text-transform: uppercase; color: var(--muted); }}
  .drivers-table td {{ padding: 8px 10px; border-bottom: 1px solid var(--card-border); vertical-align: top; }}
  .freshness-badge {{ font-size: 10px; letter-spacing: 0.5px; text-transform: uppercase; font-weight: 700; padding: 2px 8px; border-radius: 3px; white-space: nowrap; }}
  .freshness-badge.fresh {{ background: var(--ink); color: var(--bg); }}
  .freshness-badge.aging {{ background: var(--accent); color: #fff; }}
  .freshness-badge.stale {{ background: #E3DDCC; color: var(--ink); }}
  .freshness-badge.static {{ background: var(--tag-bg); color: var(--tag-text); border: 1px solid var(--card-border); }}
  .last-checked {{ font-size: 11px; color: var(--muted); margin-top: 3px; }}
  .cross-link {{ font-size: 13px; margin-top: 10px; }}
  .card {{ background: #fff; border: 1px solid var(--card-border); border-radius: 4px; padding: 22px; margin-bottom: 18px; }}
  .tags {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }}
  .tag {{ font-size: 11px; letter-spacing: 0.5px; text-transform: uppercase; padding: 4px 10px; border-radius: 3px; }}
  .tag-meta {{ background: var(--tag-bg); color: var(--tag-text); border: 1px solid var(--card-border); }}
  .kv {{ display: flex; justify-content: space-between; gap: 10px; font-size: 14px; padding: 6px 0; border-bottom: 1px solid var(--card-tint); }}
  .kv:last-child {{ border-bottom: none; }}
  .sidebar-card {{ background: #fff; border: 1px solid var(--card-border); border-radius: 4px; padding: 22px; margin-bottom: 20px; }}
  .sidebar-card.dark {{ background: var(--ink); color: var(--bg); }}
  .sidebar-card h3 {{ font-size: 16px; margin-bottom: 12px; }}
  .sidebar-card.dark h3 {{ color: var(--bg); }}
  .layout {{ display: flex; flex-wrap: wrap; gap: 32px; padding-bottom: 60px; }}
  .main-col {{ flex: 999 1 640px; min-width: 0; overflow-x: auto; }}
  .sidebar {{ flex: 1 1 260px; min-width: 240px; }}
  footer {{ max-width: 1200px; margin: 20px auto 0 auto; padding: 20px 20px 40px 20px; border-top: 1px solid var(--card-border); }}
  footer p {{ font-size: 12px; color: var(--muted); margin: 0; line-height: 1.6; }}
  @media (max-width: 680px) {{ h1 {{ font-size: 26px; }} .meta {{ text-align: left; }} }}
</style>
</head>
<body>

<div class="topbar">
  <div class="topbar-inner">
    <div class="brand">
      <span class="brand-name">Firmwatch</span>
      <span class="brand-sub">Private Equity Intelligence</span>
    </div>
    <div class="nav">
      <a href="index.html">Sponsors</a>
      <a href="healthcare.html" class="nav-active">Industries</a>
    </div>
  </div>
</div>

<div class="wrap">
  <div class="masthead">
    <div class="masthead-row">
      <div>
        <div class="eyebrow">SEA Healthcare Watchlist · Exit Likelihood</div>
        <h1>Specialty Healthcare Entities: Who's Likely to Sell Next</h1>
      </div>
      <div class="meta">
        <div>First built 6 Dec 2026 · last checked 14 Dec 2026</div>
        <div style="margin-top:4px;">{len(results)} entities tracked · {active_count} with a live signal</div>
      </div>
    </div>
  </div>

  <div class="matrix-section" style="margin-bottom: 36px;">
    <div class="callout" style="margin-bottom: 20px;">
      <div class="callout-label">Hold Age × Deal Size</div>
      <p>
        Scoped to PE-backed entities currently still held (excludes FV Hospital, already fully exited by Quadria). Solid dots = deal size reported in source research; dashed/hollow dots = estimated from a comparable or an indirect figure (see basis below). The dashed lines mark this project's 4-7yr PE hold-period thesis (vertical, at year 4) and a $400m size threshold (horizontal) - not data-derived medians.
      </p>
    </div>

    <div class="card">
      <div class="scroll-hint">&larr; Scroll to see the full chart &rarr;</div>
      <div class="matrix-scroll">
        {matrix_svg}
      </div>
    </div>

    <div class="card">
      <h3 style="margin-bottom: 10px; font-size: 15px;">Basis for each point</h3>
      <table class="drivers-table">
        <thead><tr><th>Entity</th><th style="text-align:right;">Years held</th><th style="text-align:right;">Deal size</th><th>Confidence</th><th>Basis</th></tr></thead>
        <tbody>
          {"".join(f'<tr><td>{esc(p["entity"])}</td><td class="num-cell">{p["years_held"]}y</td><td class="num-cell">${p["deal_size_usd_m"]}m</td><td>{esc(p["confidence"])}</td><td>{esc(p["basis"])}</td></tr>' for p in matrix["points"])}
        </tbody>
      </table>
    </div>

    <div class="quiet-box" style="margin-bottom: 12px;">
      <strong>Not plotted - no usable deal-size basis:</strong>
      <ul style="margin: 6px 0 0 0; padding-left: 18px;">{matrix_no_data_html}</ul>
    </div>

    <div class="quiet-box">
      <strong>Excluded from scope:</strong>
      <ul style="margin: 6px 0 0 0; padding-left: 18px;">{matrix_excluded_html}</ul>
    </div>
  </div>

  <div class="top5-section">
    <div class="top5-heading">
      <h2>Top 5 Exit Candidates</h2>
      <span>Ranked by exit-likelihood score · see methodology below</span>
    </div>
    {top5_html}
  </div>

  <div class="tabs">
    <button class="tab-btn active" id="tab-btn-targets" onclick="showView('targets')">Targets</button>
    <button class="tab-btn" id="tab-btn-trends" onclick="showView('trends')">Trends</button>
  </div>

  <div class="layout">
    <div class="main-col">

      <div id="view-targets" class="view active">
        <div class="scroll-hint">&larr; Scroll to see all columns &rarr;</div>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th style="text-align:right;">Score</th><th>Entity</th><th>Country</th><th>Status</th><th>Freshness</th><th>PE Sponsor</th><th>Latest signal</th>
              </tr>
            </thead>
            <tbody>
              {entity_rows}
            </tbody>
          </table>
        </div>
      </div>

      <div id="view-trends" class="view">
        <div class="callout" style="margin-bottom: 20px;">
          <div class="callout-label">SEA Healthcare Transaction Trends ({esc(trends["window_label"])})</div>
          <p>
            Six trend clusters drawn from real deal flow, not a guess. Entities tagged with a trend badge elsewhere on this page link back here. Two clusters (Vietnam re-opening, digital-health cooling) are geography/macro themes that don't map onto a single tracked entity.
          </p>
        </div>

        {trend_clusters_html}

        <div class="card">
          <h3 style="margin-bottom: 10px;">If running a regression: likely drivers</h3>
          <table class="drivers-table">
            <thead><tr><th>Driver</th><th>Dir.</th><th>Evidence</th></tr></thead>
            <tbody>{drivers_rows}</tbody>
          </table>
        </div>

        <div class="card">
          <h3 style="margin-bottom: 10px;">Next 5 trends to watch</h3>
          <ol style="font-size: 14px; line-height: 1.6; color: var(--body-text); margin: 0; padding-left: 18px;">{next_trends_html}</ol>
        </div>
      </div>

    </div>

    <div class="sidebar">
      <div class="sidebar-card dark">
        <h3>At a glance</h3>
        <div class="kv"><span>Entities tracked</span><span style="color: var(--gold);">{len(results)}</span></div>
        <div class="kv"><span>With a live signal</span><span style="color: var(--gold);">{active_count}</span></div>
        <div class="kv" style="margin-bottom:0;"><span>PE/sponsor identified</span><span style="color: var(--gold);">11</span></div>
      </div>
      <div class="sidebar-card">
        <h3>Source data</h3>
        <p style="font-size: 13px; color: var(--muted); margin: 0;">
          Built from the user's own research workbook: "SEA Specialty Healthcare Entities (S$50m+ SEA revenue).xlsx" — 52 entities meeting the S$50m SEA-revenue threshold across SG/MY/TH/ID/PH/VN.
        </p>
      </div>
    </div>
  </div>

  <div class="methodology-section">
    <div class="callout">
      <div class="callout-label">How to read the score</div>
      <p>
        Score out of 10 estimates exit likelihood, not just PE hold-duration. It's driven primarily by what's actually been reported (an active sale process scores far higher than a long hold with no news), with years-held and signal recency as modifiers — not the other way round.
      </p>
      <p>
        Of {len(results)} entities, only 11 currently have an identified PE/financial sponsor; the other {len(results)-11} (listed strategics, founder-owned, conglomerate subsidiaries) sit at a flat baseline score until real news about them specifically appears — this list does not guess at succession risk or portfolio-review rumors it hasn't actually found.
      </p>
    </div>
  </div>
</div>

<footer>
  <p>
    <strong>Methodology:</strong> score = status-bucket anchor (active process/dual-track=9, rumored exploration=6, partial exit overhang=5, soft forward signal=3, fresh PE entry=1, fully exited=0.5, no signal=1 baseline) + recency-decayed delta above baseline (full weight &lt;3mo, 60% at 3&ndash;12mo, 30% beyond or undated) + a +1 years-held modifier where PE-backed &ge;6 years, capped 0&ndash;10. Bucket/signal-age assignments are read and judged by hand (see healthcare/score_entities.py OVERRIDES), not keyword-detected — they will be extended as a weekly Factiva/news connector is built for this watchlist. This is analysis, not investment advice.
  </p>
</footer>

<script>
function showView(name) {{
  document.querySelectorAll('.view').forEach(function(v) {{ v.classList.remove('active'); }});
  document.querySelectorAll('.tab-btn').forEach(function(b) {{ b.classList.remove('active'); }});
  document.getElementById('view-' + name).classList.add('active');
  document.getElementById('tab-btn-' + name).classList.add('active');
}}

// Cross-link support: a link to #entity-foo or #trend-ipo-exit-wave needs
// to switch to the tab that actually contains that element before
// scrolling to it, since a hidden .view (display:none) can't be scrolled
// into visibly and its tab won't highlight as active just because the
// browser jumped the URL hash. #entity-* rows live in Targets (also the
// default tab, but routed explicitly in case a later change makes it not).
function routeToHash() {{
  var hash = window.location.hash;
  if (hash && hash.indexOf('#entity-') === 0) {{
    showView('targets');
  }} else if (hash && hash.indexOf('#trend-') === 0) {{
    showView('trends');
  }} else {{
    return;
  }}
  var target = document.getElementById(hash.slice(1));
  if (target) {{ target.scrollIntoView({{ behavior: 'smooth', block: 'center' }}); }}
}}
window.addEventListener('DOMContentLoaded', routeToHash);
window.addEventListener('hashchange', routeToHash);
</script>

</body>
</html>
"""

    OUTPUT_HTML.write_text(page, encoding="utf-8")
    print(f"Wrote {OUTPUT_HTML}")


if __name__ == "__main__":
    main()
