"""On-demand field searches. Only read job details from known recruitment hosts."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from html import escape
import re
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

import discovery
from cities import STATES
from companies import tokens
from listings import candidate, parse_page, plain

ALIASES = {
    "sales": ("sales", "business development", "account executive", "key account"),
    "marketing": ("marketing", "digital marketing", "seo", "social media"),
    "hr": ("hr", "human resources", "talent acquisition", "recruiter"),
    "it": (
        "information technology",
        "software",
        "developer",
        "it support",
        "devops",
        "it engineer",
    ),
    "finance": ("finance", "financial", "accounts", "accountant"),
    "accounting": ("accounts", "accounting", "accountant"),
    "pharma": ("pharma", "pharmaceutical", "pharmacist", "medical representative"),
    "banking": ("banking", "bank", "relationship manager"),
    "teaching": ("teacher", "teaching", "lecturer", "faculty"),
    "trading": ("trading", "trader", "derivatives", "quantitative analyst"),
}
PLACES = {v.casefold() for k, cities in STATES.items() for v in [k, *cities]}
PLACES.update(("remote", "india", "bangalore", "gurgaon", "amdavad", "gift city", "sg highway"))
BOARDS = (
    "AccorHotel",
    "BoschGroup",
    "SikaAG",
    "VeoliaEnvironnementSA",
    "Sutherland",
    "Visa",
    "PublicisGroupe",
    "WesternDigital",
)
GUIDE = "Try sales related, /find Digital Marketing | Surat or /companies HR | Mumbai. Send only a field and place."


def parse(text, default):
    text = re.sub(
        r"\b(?:related|releted|releated|jobs?|companies|vacancies|field|ni|ma)\b",
        " ",
        text,
        flags=re.I,
    )
    text = " ".join(text.split()).strip()
    pair = re.split(r"\s*(?:\||,|\bin\b)\s*", text, maxsplit=1, flags=re.I)
    if len(pair) == 2:
        field, area = pair
    else:
        field, area = text, default
        words = text.split()
        for i in range(1, len(words)):
            if " ".join(words[i:]).casefold() in PLACES:
                field, area = " ".join(words[:i]), " ".join(words[i:])
                break
    if not all(
        re.fullmatch(r"[\w +.#&/()-]{1,60}", x) and tokens(x) and not re.search(r"\d{6}", x)
        for x in (field, area)
    ):
        return None
    return field.casefold(), area


def match(field, title):
    normalized = " ".join(re.findall(r"[\w+#]+", title.casefold()))
    return any(
        " " + " ".join(re.findall(r"[\w+#]+", term)) + " " in " " + normalized + " "
        for term in ALIASES.get(field, (field,))
    )


def accepts(job, field, area):
    return (
        job.get("company")
        and match(field, job["title"])
        and discovery.located(tokens(area), job["location"])
        and not re.search(r"\b(jobs|vacancies|courses)\b", job["title"], re.I)
    )


def board(name, field, area):
    base = f"https://api.smartrecruiters.com/v1/companies/{name}/postings"
    params = dict(country="in", q=field, limit=100)
    if area.casefold() in PLACES - {s.casefold() for s in STATES} - {
        "india",
        "remote",
        "gift city",
    }:
        params["city"] = area
    res = requests.get(base, params=params, timeout=6)
    res.raise_for_status()
    result = []
    for row in res.json()["content"]:
        loc = row["location"]
        if loc.get("country", "").lower() != "in":
            continue
        place = loc.get("fullLocation") or loc.get("city", "")
        job = dict(
            title=row["name"],
            company=row["company"]["name"],
            location=("Remote · " if loc.get("remote") else "") + place,
        )
        if not accepts(job, field, area) or not re.fullmatch(r"[0-9]+", str(row["id"])):
            continue
        try:
            detail = requests.get(f"{base}/{row['id']}", timeout=5).json()
            url = detail["postingUrl"]
            if not detail.get("active") or not url.startswith("https://jobs.smartrecruiters.com/"):
                continue
            sections = detail["jobAd"]["sections"]
            body = plain(
                " ".join(
                    (sections.get(k) or {}).get("text") or ""
                    for k in ("jobDescription", "qualifications")
                )
            )
            result.append(
                dict(
                    job,
                    url=url,
                    source="SmartRecruiters",
                    body=body[:6000],
                    posted=(detail.get("releasedDate") or "")[:10],
                )
            )
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
            continue
        if len(result) >= 3:
            break
    return result


def page(url, field, area):
    response = requests.get(url, timeout=6, allow_redirects=False)
    if response.status_code != 200:
        return
    html = response.text
    if re.search(
        "no longer accepting applications|job is no longer available|job has expired", html, re.I
    ):
        return
    if "application/ld+json" in html:
        return parse_page(html, url, accept=lambda job: accepts(job, field, area))
    if urlparse(url).hostname in ("in.linkedin.com", "www.linkedin.com"):
        doc = BeautifulSoup(html, "html.parser")

        def read(selector):
            node = doc.select_one(selector)
            return node.get_text(" ", strip=True) if node else ""

        job = dict(
            title=read("h1.topcard__title"),
            company=read(".topcard__flavor-row .topcard__flavor"),
            location=read(".topcard__flavor--bullet"),
            body=read(".description__text")[:6000],
            url=url,
            source="LinkedIn · public listing",
            posted=read(".posted-time-ago__text"),
        )
        if job["body"] and accepts(job, field, area):
            return job


def search(field, area):
    jobs = {}
    leads = {}
    success = 0
    errors = (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
    )
    with ThreadPoolExecutor(3) as pool:
        web = [
            pool.submit(discovery.search, f"{field} {area} India {suffix}")
            for suffix in ("site:in.linkedin.com/jobs/view", "jobs hiring careers")
        ]
        feeds = [pool.submit(board, name, field, area) for name in BOARDS]
        for future in feeds:
            try:
                for job in future.result():
                    jobs[job["url"]] = job
                success += 1
            except errors:
                continue
        for future in web:
            rows = future.result()
            if rows is None:
                continue
            success += 1
            for row in rows:
                url = (row.get("href") or row.get("url") or "").split("?trk=")[0]
                title = row.get("title") or ""
                try:
                    if (
                        candidate(url)
                        and not re.search(r"[\s\\]", url)
                        and match(field, title)
                        and discovery.located(tokens(area), title + " " + (row.get("body") or ""))
                    ):
                        leads[url] = title
                except ValueError:
                    continue
        pending = {url: pool.submit(page, url, field, area) for url in list(leads)[:12]}
        for url, future in pending.items():
            try:
                job = future.result()
                if job:
                    jobs[url] = job
                else:
                    leads.pop(url, None)
            except errors:
                continue
    return list(jobs.values()), [(u, t) for u, t in leads.items() if u not in jobs], success


def companies(jobs):
    grouped = defaultdict(list)
    for job in jobs:
        grouped[job["company"].strip().casefold()].append(job)
    lines = []
    for group in grouped.values():
        name = escape(group[0]["company"][:100])
        locations = escape(" / ".join(sorted({j["location"] for j in group}))[:200])
        lines.append(f"<b>{name}</b> · {locations} · {len(group)} roles")
        for j in group:
            lines.append(
                f'<a href="{escape(j["url"])}">{escape(j["title"][:110])}</a> · {escape(j["source"])}'
            )
    return len(grouped), "\n".join(lines)


def company_leads(field, area):
    rows = discovery.search(f"{field} companies {area} India careers about us") or []
    found = {}
    for row in rows:
        url = row.get("href") or row.get("url") or ""
        try:
            link = urlparse(url)
        except ValueError:
            continue
        host = (link.hostname or "").removeprefix("www.")
        title = row.get("title") or ""
        text = title + " " + (row.get("body") or "")
        if (
            link.scheme != "https"
            or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
            or link.netloc not in {host, "www." + host}
            or len(url) > 350
            or re.search(r"[\s\\]", url)
            or not title
            or not match(field, text)
            or not discovery.located(tokens(area), text)
            or re.search(
                r"\b(top|best|jobs|companies|vacancies|reviews|salary|courses|directory)\b",
                title,
                re.I,
            )
            or any(
                host == d or host.endswith("." + d)
                for d in discovery.BLOCKED | {"linkedin.com", "glassdoor.com"}
            )
        ):
            continue
        found[host] = (url, title[:110])
    return list(found.values())


def request(cmd, args, default):
    if cmd == "/find":
        return parse(args, default)
    if cmd in ("/jobs", "/companies", "/hiring", "/saved"):
        first = args.lower().split()
        if "|" in args or (first and first[0] in ALIASES):
            return parse(args, default)
    if not cmd.startswith("/"):
        text = (cmd + " " + args).strip()
        if (
            "|" in text
            or cmd in ALIASES
            or re.search(
                r"\b(related|releted|releated|jobs?|companies|field|vacancies)\b", text, re.I
            )
        ):
            return parse(text, default)
    return None
