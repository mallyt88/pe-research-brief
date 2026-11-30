"""
Advisor's Take generator — the one step in the pipeline that calls Claude.

Runs AFTER run_weekly.py (dedup + cluster already done). For each active
firm with at least one item in this week's data/weekly/<firm>_<week>.json,
sends that file + config/advisor_prompt.md as ONE request to the Claude
API and saves the response. Firms with zero items this week are skipped
WITHOUT calling the API at all — no point paying for "nothing happened."

Requires an Anthropic API key (separate from a Claude.ai/Code
subscription), created at https://console.anthropic.com/settings/keys.
Two ways to provide it — this script tries both, in this order:

  1. An OS environment variable named ANTHROPIC_API_KEY.
  2. A `.env` file in the project root (same folder as this script's
     parent) containing a line: ANTHROPIC_API_KEY=sk-ant-...
     This file is already covered by .gitignore — never commit it.

The `.env` file is the more reliable option: an OS environment variable
set with `setx` only becomes visible to processes started *after* it was
set, which on this machine has meant restarting the whole app, not just
opening a new terminal. A `.env` file has no such delay — any process
reads it fresh, immediately, the moment it runs.

Usage:
    python scripts/write_advisor_take.py --week 2026-W45
"""

import argparse
import json
import os
import sys
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
WEEKLY_DIR = ROOT / "data" / "weekly"
ENV_FILE = ROOT / ".env"

MODEL = "claude-sonnet-5-5"


def load_api_key() -> str | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        return key

    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("ANTHROPIC_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")

    return None


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def group_by_stage(items: list) -> dict:
    groups = {"acquisition": [], "value_creation": [], "exit": [], "fundraising": [], "uncategorized": []}
    for item in items:
        groups.setdefault(item.get("stage", "uncategorized"), []).append(item)
    return groups


def format_items_by_category(items: list) -> str:
    groups = group_by_stage(items)
    labels = {
        "acquisition": "ACQUISITION",
        "value_creation": "VALUE CREATION",
        "exit": "EXIT",
        "fundraising": "FUNDRAISING",
        "uncategorized": "UNCATEGORIZED (stage not auto-detected — treat as context)",
    }
    blocks = []
    for stage, label in labels.items():
        group = groups.get(stage, [])
        if not group:
            continue
        lines = [f"## {label} ({len(group)} item(s))"]
        for item in group:
            lines.append(f"\n### {item['title']}")
            lines.append(f"Sector: {item.get('sector') or 'unknown'} | Fund: {item.get('fund') or 'unknown'}")
            for src in item.get("sources", []):
                lines.append(f"- {src.get('source')}: {src.get('url')} ({src.get('published')})")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def build_prompt(template: str, firm: dict, items: list) -> str:
    return (
        template
        .replace("{{firm_name}}", firm["name"])
        .replace("{{regions}}", ", ".join(firm.get("regions", [])))
        .replace("{{sector_focus}}", ", ".join(firm.get("sectors", [])))
        .replace("{{items_by_category}}", format_items_by_category(items))
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--week", required=True, help="ISO week label, e.g. 2026-W45")
    args = parser.parse_args()

    api_key = load_api_key()
    if not api_key:
        print("No API key found (checked ANTHROPIC_API_KEY env var and .env file). "
              "See this script's docstring for setup.")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    template = (CONFIG_DIR / "advisor_prompt.md").read_text(encoding="utf-8")
    firms = load_json(CONFIG_DIR / "firms.json")

    for firm in firms:
        if not firm.get("active", True):
            continue

        data_path = WEEKLY_DIR / f"{firm['key']}_{args.week}.json"
        if not data_path.exists():
            print(f"{firm['name']}: no data file for {args.week}, skipping")
            continue

        items = load_json(data_path)
        if not items:
            print(f"{firm['name']}: 0 items this week - skipping the API call entirely")
            continue

        prompt = build_prompt(template, firm, items)

        response = client.messages.create(
            model=MODEL,
            max_tokens=1200,
            messages=[{"role": "user", "content": prompt}],
        )
        text_blocks = [block.text for block in response.content if block.type == "text"]
        take = "\n".join(text_blocks)

        out_path = WEEKLY_DIR / f"{firm['key']}_{args.week}_advisor_take.md"
        out_path.write_text(take, encoding="utf-8")
        print(f"{firm['name']}: {len(items)} item(s) -> {out_path}")


if __name__ == "__main__":
    main()
