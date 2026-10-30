"""Email-alert connector — reads saved-search alert emails (Mergermarket,
Factiva, Google Alerts, etc.) from a dedicated label/folder, instead of
scraping those sites directly. Reading your own alert emails stays
within every provider's terms, unlike automated logins.

One-time setup (done by you, in your email provider, not in this script):
  1. Set up the saved search / alert on Mergermarket, Factiva, Google
     Alerts, etc. so it emails you headlines on a schedule.
  2. In Gmail, create a filter that labels those incoming emails into
     their own folder, e.g. "PE-Alerts" — this script only ever reads
     that one label, never your whole inbox.
  3. Generate a Gmail App Password: Google Account -> Security -> App
     Passwords. Never put your real account password here.
  4. Set these as environment variables (not in this file, not in git):
       set EMAIL_ADDRESS=you@gmail.com
       set EMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx

Limitation: alert emails vary a lot in format, so this extracts every
link found in the email body and uses the email subject as a fallback
title, rather than trying to parse each provider's layout precisely.
Good enough to feed the dedup gate; not a substitute for an official API
if one becomes available.
"""

import email
import imaplib
import os
import re
from email.header import decode_header

IMAP_HOST = "imap.gmail.com"


def fetch(label: str = "PE-Alerts", max_results: int = 50) -> list:
    address = os.environ.get("EMAIL_ADDRESS")
    app_password = os.environ.get("EMAIL_APP_PASSWORD")
    if not address or not app_password:
        print("[email_connector] EMAIL_ADDRESS / EMAIL_APP_PASSWORD not set — skipping")
        return []

    articles = []
    with imaplib.IMAP4_SSL(IMAP_HOST) as conn:
        conn.login(address, app_password)
        conn.select(f'"{label}"', readonly=True)
        _, data = conn.search(None, "UNSEEN")
        ids = data[0].split()[-max_results:] if data[0] else []

        for msg_id in ids:
            _, msg_data = conn.fetch(msg_id, "(RFC822)")
            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)
            articles.extend(_parse_message(msg))

    return articles


def _parse_message(msg) -> list:
    subject = _decode(msg.get("Subject", ""))
    sender = _decode(msg.get("From", ""))
    date = msg.get("Date", "")

    body = _get_body(msg)
    links = re.findall(r'https?://[^\s"\'<>]+', body)

    seen = set()
    articles = []
    for link in links:
        link = link.rstrip(".,)")
        if link in seen:
            continue
        seen.add(link)
        articles.append({
            "title": subject,
            "url": link,
            "source": sender,
            "published": date[:16],
        })
    return articles


def _decode(value: str) -> str:
    parts = decode_header(value)
    return "".join(
        part.decode(enc or "utf-8") if isinstance(part, bytes) else part
        for part, enc in parts
    )


def _get_body(msg) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                return part.get_payload(decode=True).decode(errors="ignore")
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                return part.get_payload(decode=True).decode(errors="ignore")
        return ""
    return msg.get_payload(decode=True).decode(errors="ignore")
