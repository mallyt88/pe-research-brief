"""Factiva connector — STUB, not yet implemented.

Factiva's API (Dow Jones DNA / Factiva Essentials) needs its own API
credentials, separate from your Factiva web login, and may not be
included in every subscription tier. Before filling this in:
  1. Confirm with your account rep that your Factiva subscription
     includes API access.
  2. Get API credentials and read Dow Jones's API docs for your account.
  3. Store the credentials as environment variables, never in this file.

Until then, this returns an empty list so the rest of the pipeline runs
fine without it — use the email-alert connector as the interim path for
Factiva saved-search alerts.
"""


def fetch(query: str) -> list:
    print("[factiva_connector] not configured — skipping Factiva")
    return []
