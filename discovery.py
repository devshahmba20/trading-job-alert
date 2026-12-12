"""Search leads only. Never fetch arbitrary result URLs or claim verified desks."""
import re
from concurrent.futures import ThreadPoolExecutor
from html import escape
from urllib.parse import urlparse, quote_plus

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


def leads(rows, area, prop):
    found = {}
    for row in rows:
        url = row.get("href") or row.get("url") or ""
        try:
            link = urlparse(url)
            host = (link.hostname or "").removeprefix("www.")
        except ValueError:
            continue
        if (link.scheme != "https" or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
                or link.netloc not in {host, "www." + host} or len(url) > 400
                or re.search(r'[\s\\]', url) or host in found
                or any(host == d or host.endswith("." + d) for d in KNOWN |
                       {"linkedin.com", "facebook.com", "youtube.com", "instagram.com",
                        "indeed.com", "justdial.com", "reddit.com", "wikipedia.org"})):
            continue
        title = " ".join((row.get("title") or "").split())
        body = " ".join((row.get("body") or "").split())
        text = title + " " + body
        if (not title or SKIP.search(title) or not tokens(area) <= tokens(text)
                or not re.search(PROP if prop else TRADING, text, re.I)):
            continue
        found[host] = (f'<a href="{escape(url)}">{escape(title[:90])}</a> · {host}\n'
                       + escape(body[:145]))
    return list(found.values())


def live(area, prop):
    if not tokens(area) or len(area) > 80:
        return
    place = " ".join(re.findall(r"\w+", area))
    terms = ["proprietary trading firm", "prop trading desk" if prop else "quantitative trading stock broker"]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(search, [f"{term} {place} India" for term in terms]))
    matches = leads([row for rows in results if rows for row in rows], area, prop)
    status = "Web search unavailable" if all(r is None for r in results) else f"{len(matches)} web leads"
    if matches and None in results:
        status += " · partial search"
    page = f"<b>{escape(area)} · {status}</b>\nUnverified results. Check the company and office before applying."
    for entry in matches:
        if len(page) + len(entry) > 3500:
            yield page
            page = "<b>More unverified leads</b>"
        page += "\n\n" + entry
    query = quote_plus(f"{terms[0]} {place} India")
    yield page + f'\n\n<a href="https://www.google.com/search?q={query}">Search further</a>'
