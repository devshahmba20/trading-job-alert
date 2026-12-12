import argparse
import os
import re
import json
import time
import hashlib
from pathlib import Path
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
from companies import directory, tokens
import registry
from assistant_bot import BUTTONS
from discovery import live
from listings import search_all, relevant
from html import escape

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
SEEN_FILE = BASE_DIR / "seen_jobs.json"

REQUEST_TIMEOUT = 20


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def load_seen():
    if not SEEN_FILE.exists():
        return {}
    keys = json.loads(SEEN_FILE.read_text(encoding="utf-8"))
    if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
        raise ValueError("Invalid alert history")
    return dict.fromkeys(keys)


def save_seen(seen):
    SEEN_FILE.write_text(
        json.dumps(list(seen)[-10000:], indent=2),
        encoding="utf-8"
    )


def make_key(job):
    url = urlparse(job["url"])
    from urllib.parse import parse_qsl, urlencode
    params = sorted((k, v) for k, v in parse_qsl(url.query)
                    if not k.lower().startswith("utm_") and k.lower() != "trk")
    canonical = url._replace(fragment="", query=urlencode(params), path=url.path.rstrip("/"))
    return hashlib.sha256(canonical.geturl().encode()).hexdigest()


def send_telegram(text, keyboard=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": text,
            "disable_web_page_preview": True,
            "parse_mode": "HTML",
            **({"reply_markup": json.dumps(keyboard)} if keyboard else {}),
        },
        timeout=REQUEST_TIMEOUT
    )

    if not response.ok or not response.json().get("ok"):
        raise RuntimeError("Telegram rejected message")


def experience(job):
    body = clean(job["body"])
    years = r"\b\d{1,2}(?:\s*(?:-|–|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b"
    match = re.search(years + r"(?:\s+of)?(?:\s+[\w-]+){0,3}\s+experience\b", body, re.I)
    if not match:
        match = re.search(r"experience\s*[:–-]\s*(" + years + ")", body, re.I)
    return match.group(0) if match else "See listing"


def priority(job):
    location = job["location"].lower()
    local = next((rank for rank, term in enumerate(
        ["gift city", "gandhinagar", "ahmedabad", "gujarat"]) if term in location), 4)
    return (local, not bool(re.search(r"\b[345]\b", experience(job))))


def format_message(job):
    def field(key):
        return escape(clean(job.get(key))[:160])

    skills = [skill for skill in ("Python", "SQL", "C++", "Excel", "Linux", "Options",
                                  "Futures", "Derivatives", "HFT", "Risk management", "CRM", "Salesforce", "Negotiation", "B2B", "Recruitment", "SEO", "SAP", "AutoCAD", "Tally", "Java", "Communication")
              if re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", job["body"], re.I)]
    lines = [
        f"💼 <b>{field('title')}</b>",
        f"🏢 Company · {field('company')}",
        f"📍 Location · {field('location')}",
        f"🎯 Experience · {escape(experience(job))}",
    ]
    if skills:
        lines.append("📋 Mentioned · " + ", ".join(skills))
    if job.get("posted"):
        lines.append(f"📅 Posted · {field('posted')}")
    lines.extend([f"🔎 Source · {field('source')}", "",
                  f'🔗 <a href="{escape(job["url"])}">View job on {escape(urlparse(job["url"]).hostname)}</a>'])
    return "\n".join(lines)


def updates(**params):
    try:
        response = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
                                params=params, timeout=REQUEST_TIMEOUT + params.get('timeout', 0))
        response.raise_for_status()
        return response.json()["result"]
    except (requests.RequestException, ValueError, KeyError):
        raise RuntimeError("Telegram polling unavailable. Check token and webhook settings.") from None


def commands(batch):
    for update in batch:
        message = update.get("message", {})
        chat = message.get("chat", {})
        if chat.get("type") != "private" or str(chat.get("id")) != CHAT_ID:
            continue
        text = message.get("text", "").strip()
        parts = BUTTONS.get(text,text).split(maxsplit=1)
        if parts:
            yield parts[0].lower(), parts[1] if len(parts) > 1 else ""


def deliver(text):
    try:
        send_telegram(text)
    except (requests.RequestException, ValueError, RuntimeError):
        raise SystemExit("Telegram delivery failed. Check credentials and bot access.") from None


def respond(cmd, area):
    if cmd in ("/companies", "/prop", "/saved"):
        for page in directory(area, prop=cmd == "/prop"):
            deliver(page)
            time.sleep(1.1)
        for page in live(area, cmd == "/prop", cached=cmd == "/saved"):
            deliver(page)
            time.sleep(1.1)
        if cmd == "/companies" and tokens(area):
            note = f'<a href="{registry.SEBI}">SEBI equity derivatives brokers</a> · Search by location'
            if tokens(area) in ({"gujarat"}, {"gift", "city"}, {"gandhinagar"}, {"india"}):
                note += "\n/ifsc · Separate IFSCA broker-dealer register"
            deliver(note)
    elif cmd == "/ifsc":
        for page in registry.pages(area or "summary"):
            deliver(page)
            time.sleep(1.1)
    elif cmd == "/run" and not area:
        deliver("Searching for current job matches…")
    elif cmd in ("/start", "/help"):
        deliver("Try /companies Gujarat, /prop GIFT City, /saved Ahmedabad, /ifsc, /ifsc focus, /ifsc all or /run for jobs.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--poll", action="store_true")
    parser.add_argument("--scheduled", action="store_true")
    args = parser.parse_args()
    if not args.dry_run and not (BOT_TOKEN and CHAT_ID):
        raise SystemExit("Set BOT_TOKEN and CHAT_ID")
    batch = []
    if (args.poll or args.scheduled) and not args.dry_run:
        try:
            batch = updates()
        except RuntimeError as error:
            if not args.scheduled:
                raise
            print(error)
    pending = dict.fromkeys(commands(batch))
    for cmd, area in pending:
        respond(cmd, area)
    full = args.all or ("/run", "") in pending
    if full or not args.poll or args.scheduled:
        run_search(full, args.dry_run)
    if batch:
        # Confirm only the batch we handled. Later commands stay queued.
        updates(offset=batch[-1]["update_id"] + 1, limit=1)


def run_search(full, dry_run):
    seen = load_seen()
    jobs = search_all()
    matches = {}
    for job in jobs:
        if relevant(job):
            key = make_key(job)
            if full or key not in seen:
                matches[key] = job
    ordered = sorted(matches.items(), key=lambda pair: priority(pair[1]))
    if not full:
        ordered = ordered[:10]
    print(f"Matching listings to show: {len(ordered)}")
    if full:
        summary = (f"🔎 {len(ordered)} matching jobs found across available sources."
                   if ordered else "No matching jobs found from available sources this time.")
        if dry_run:
            print(summary)
        else:
            deliver(summary)
    for index, (key, job) in enumerate(ordered, 1):
        text = format_message(job)
        if full:
            text = f"<b>{index}/{len(ordered)}</b>  " + text
        if dry_run:
            print(text)
            continue
        if full or index > 1:
            time.sleep(1.1)
        deliver(text)
        seen[key] = None
        save_seen(seen)
    if not dry_run:
        print(f"Sent {len(ordered)} alerts.")


if __name__ == "__main__":
    main()
