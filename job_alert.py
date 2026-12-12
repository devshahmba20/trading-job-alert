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


def send_telegram(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": text,
            "disable_web_page_preview": True,
            "parse_mode": "HTML",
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
                                  "Futures", "Derivatives", "HFT", "Risk management")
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.dry_run and not (BOT_TOKEN and CHAT_ID):
        raise SystemExit("Set BOT_TOKEN and CHAT_ID")
    print("\n======================================")
    print(" Trading & Derivatives Job Alert")
    print(" Ahmedabad / GIFT City")
    print(" Target experience: ~4 years")
    print("======================================\n")

    seen = load_seen()
    jobs = search_all()

    print(f"\nUnique results collected: {len(jobs)}")

    matches = {make_key(job): job for job in jobs if relevant(job) and make_key(job) not in seen}
    matches = sorted(matches.items(), key=lambda pair: priority(pair[1]))

    print(f"New relevant jobs: {len(matches)}")

    if args.dry_run:
        for _, job in matches[:10]:
            print(format_message(job))
        return

    sent = 0
    for key, job in matches:
        if key in seen:
            continue
        try:
            send_telegram(format_message(job))
        except (requests.RequestException, ValueError, RuntimeError):
            # Request exceptions can include the bot token in the URL.
            raise SystemExit("Telegram delivery failed. Check credentials and bot access.") from None
        seen[key] = None
        save_seen(seen)
        sent += 1
        if sent == 10:
            break
        time.sleep(1)
    print(f"Sent {sent} alerts.")


if __name__ == "__main__":
    main()
