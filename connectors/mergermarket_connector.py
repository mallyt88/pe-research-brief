"""Mergermarket connector — STUB, not yet implemented.

Mergermarket (Acuris/ION) offers an enterprise API on some subscription
tiers, separate from the web portal login. Before filling this in:
  1. Confirm with your account rep that your subscription includes API
     access.
  2. Get API credentials and read Acuris's API docs for your account.
  3. Store the credentials as environment variables, never in this file.

Until then, this returns an empty list so the rest of the pipeline runs
fine without it — use the email-alert connector as the interim path for
Mergermarket saved-search alerts.
"""


def fetch(query: str) -> list:
    print("[mergermarket_connector] not configured — skipping Mergermarket")
    return []
