"""Search leads only. Never fetch arbitrary result URLs or claim verified desks."""
import sqlite3
from pathlib import Path
from contextlib import closing
from cities import STATES
import re
from concurrent.futures import ThreadPoolExecutor
from html import escape
from urllib.parse import urlparse

from ddgs import DDGS
from companies import FIRMS, tokens

PROP = r"\b(?:proprietary|prop)\s+(?:trad(?:ing|er)s?|desks?|firms?)\b|\bown capital\b"
TRADING = PROP + r"|\b(?:quantitative trading|algo(?:rithmic)? trading|market making|stock brok(?:er|ing)|securities|derivatives trading|high.frequency trading)\b"
SKIP = re.compile(r"\b(jobs?|vacancies|salary|careers?|news|courses?|top \d+|best \d+|directory|hiring|training|reviews?|challenges?|funded accounts?)\b", re.I)
KNOWN = {site.split('/')[0].removeprefix('www.') for _, _, _, site, _ in FIRMS}


def search(term):
    try:
        return list(DDGS(timeout=8).text(term, backend="bing", max_results=15))
    except Exception:
        return None


DB = Path(__file__).with_name("company_leads.sqlite3")
DERIV = r"\b(?:derivatives?|options?|futures|f&o|equity)\s+(?:trading|traders?|desk|dealer|arbitrage)\b|\b(?:equity|currency|commodity) derivatives\b"
MARKET = re.compile(TRADING + "|" + DERIV + r"|\b(?:HFT|stock brokerage|quant trading|options market maker)\b", re.I)
REGIONS = {frozenset(tokens(state)): cities for state, cities in STATES.items()}
CITY_GROUPS = [(tokens(city), tokens(state)) for state, cities in STATES.items()
               for city in cities if len(city) > 3 and city not in ("Anand", "Pali", "Patan")]
BLOCKED = {"facebook.com", "youtube.com", "instagram.com", "indeed.com", "justdial.com",
           "reddit.com", "wikipedia.org", "glassdoor.co.in", "naukri.com", "shine.com",
           "dial4trade.com", "grotal.com", "stockcharcha.in", "tradermath.org", "localfrog.in",
           "indiamart.com", "quora.com", "medium.com", "ambitionbox.com", "simplyhired.co.in"}


def located(area, text):
    words = tokens(text)
    if area <= words:
        return True
    if {"gift", "city"} <= words:
        words.update(("gandhinagar", "gujarat"))
    if area <= words:
        return True
    return any(city <= words and area <= words | state for city, state in CITY_GROUPS)


def candidate(row):
    url = row.get("href") or row.get("url") or ""
    try:
        link = urlparse(url)
        host = (link.hostname or "").removeprefix("www.")
    except ValueError:
        return
    if (link.scheme != "https" or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
            or link.netloc not in {host, "www." + host} or len(url) > 400
            or re.search(r'[\s\\]', url)
            or any(host == d or host.endswith("." + d) for d in KNOWN | BLOCKED)
            or re.search(r"/(blog|news|articles|courses|learn)/", link.path, re.I)):
        return
    title = " ".join((row.get("title") or "").split())[:155]
    body = " ".join((row.get("body") or "").split())[:450]
    text = title + " " + body
    if not title or SKIP.search(title) or not MARKET.search(text):
        return
    key = host
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        if link.path.startswith("/company/"):
            key = "linkedin/" + link.path.split("/")[2]
        elif link.path.startswith("/jobs/view/") and " at " in title:
            key = "hiring/" + re.split(r" [|–—-] ", title.split(" at ", 1)[1])[0].casefold()
        else:
            return
    return key, url, title, body


def leads(rows, area, prop):
    found = {}
    wanted = tokens(area)
    for row in rows:
        item = candidate(row)
        if not item:
            continue
        key, url, title, body = item
        text = title + " " + body
        if not located(wanted, text) or (prop and not re.search(PROP, text, re.I)):
            continue
        found.setdefault(key, item)
    return list(found.values())


def queries(area, prop):
    city_list = REGIONS.get(frozenset(tokens(area)), [])
    terms = ["proprietary trading desk", "options trading firm" if not prop else "prop trader"]
    if not prop:
        terms.extend(["derivatives trader at", "equity derivatives stock brokers",
                      "quantitative trading market making"])
    place = " ".join(re.findall(r"\w+", area))
    return [f"{term} {place} India" for term in terms] + [
        ("proprietary trading" if prop else "derivatives trading firm") + f" {city} India"
        for city in city_list[:6] if tokens(city) != tokens(area)]


def store_matches(matches, area, prop):
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS leads
            (firm TEXT, url TEXT, title TEXT, body TEXT, seen TEXT, PRIMARY KEY(firm,url))""")
        db.executemany("INSERT OR REPLACE INTO leads VALUES(?,?,?,?,date('now'))", matches)
        saved = {}
        for key, url, title, body, seen in db.execute(
                "SELECT * FROM leads ORDER BY seen DESC, firm, url"):
            text = title + " " + body
            if key in saved or not located(tokens(area), text):
                continue
            if prop and not re.search(PROP, text, re.I):
                continue
            if candidate(dict(href=url, title=title, body=body)):
                saved[key] = (url, title, body, seen)
        return saved


def live(area, prop, cached=False):
    if not tokens(area) or len(area) > 80:
        return
    with ThreadPoolExecutor(2) as pool:
        results = [] if cached else list(pool.map(search, queries(area, prop)))
    matches = leads([row for rows in results if rows for row in rows], area, prop)
    saved = store_matches(matches, area, prop)
    status = "Web search unavailable" if all(r is None for r in results) else f"{len(matches)} matched now"
    if cached:
        status = "Offline directory"
    elif None in results and any(r is not None for r in results):
        status += " · partial search"
    page = (f"<b>{escape(area)} · {len(saved)} saved leads</b>\n{status}\n"
            "Search snippets only. Verify local desk and employer. Dates show last match.")
    for i, (key, (url, title, body, seen)) in enumerate(saved.items(), 1):
        kind = "Hiring lead" if key.startswith("hiring/") else urlparse(url).hostname
        entry = (f'{i}. <a href="{escape(url)}">{escape(title[:100])}</a>\n'
                 f'{kind} · {seen}\n{escape(body[:170])}')
        if len(page) + len(entry) > 3400:
            yield page
            page = "<b>More saved leads · unverified</b>"
        page += "\n\n" + entry
    yield page
