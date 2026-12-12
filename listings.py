"""Read employer feeds and individual job pages, never search snippets."""
import json
import re
from datetime import date, datetime, timezone
from html import unescape
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from ddgs import DDGS

BOARDS = {
    "towerresearchcapital": "Tower Research Capital",
    "gravitonresearchcapital": "Graviton Research Capital",
    "jumptrading": "Jump Trading",
    "imc": "IMC Trading",
    "worldquant": "WorldQuant",
}
PAGES = {
    "in.linkedin.com": "/jobs/view/", "www.linkedin.com": "/jobs/view/",
    "www.naukri.com": "/job-listings-", "in.indeed.com": "/viewjob",
    "feeny.ai": "/job/", "www.foundit.in": "/job/",
    "jobs.lever.co": "/", "jobs.ashbyhq.com": "/",
}
ROLE = re.compile(r"\b(trader|trading|derivatives?|quant(?:itative)?|market risk|capital markets|equity dealer|f&o|options dealer)\b", re.I)
LOCAL = re.compile(r"\b(gift city|gandhinagar|ahmedabad|gujarat)\b", re.I)


def relevant(job, area=""):
    from companies import tokens
    loc = job.get("location", "")
    title = job.get("title", "")
    return bool(job.get("company") and job.get("url", "").startswith("https://")
                and ROLE.search(title)
                and not re.search(r"\b(jobs|vacancies|openings|courses?|news|blog)\b", title, re.I)
                and (tokens(area) <= tokens(loc) if area else LOCAL.search(loc) or re.search(r"\bindia\b", loc, re.I)
                     and re.search(r"\b(remote|work from home)\b", loc, re.I)))


def plain(html):
    return " ".join(BeautifulSoup(unescape(html or ""), "html.parser").stripped_strings)


def board_jobs(board, company, area=""):
    response = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                            params={"content": "true"}, timeout=15)
    response.raise_for_status()
    for row in response.json()["jobs"]:
        job = dict(title=row["title"], company=company, location=row["location"]["name"],
                   url=row["absolute_url"], source="Greenhouse · employer board",
                   published=row.get("first_published"), posted=(row.get("first_published") or "")[:10])
        if relevant(job, area):
            yield dict(job, body=plain(row["content"]))


def candidate(url):
    p = urlparse(url)
    return (p.scheme == "https" and p.netloc in PAGES
            and p.path.startswith(PAGES[p.netloc]) and len(url) < 1000)


def items(value):
    return value if isinstance(value, list) else [value]


def parse_page(html, url, area="", accept=None):
    postings = []
    for script in BeautifulSoup(html, "html.parser").find_all("script", type="application/ld+json"):
        try:
            nodes = list(items(json.loads(script.string or "")))
        except ValueError:
            continue
        for node in nodes:
            if isinstance(node, dict):
                nodes.extend(items(node.get("@graph", [])))
                if "JobPosting" in items(node.get("@type")):
                    postings.append(node)
    if len(postings) != 1:
        return
    row = postings[0]
    now = datetime.now(timezone.utc)
    expiry = row.get("validThrough")
    if expiry:
        if len(expiry) == 10:
            if date.fromisoformat(expiry) < now.date():
                return
        else:
            end = datetime.fromisoformat(expiry)
            if (end if end.tzinfo else end.replace(tzinfo=timezone.utc)) < now:
                return
    places = []
    for place in items(row.get("jobLocation", [])):
        addr = place["address"]
        country = addr.get("addressCountry", "")
        if isinstance(country, dict):
            country = country.get("name")
        places.append(", ".join(filter(None, [addr.get("addressLocality"),
                                               addr.get("addressRegion"),
                                               "India" if country == "IN" else country])))
    if row.get("jobLocationType") == "TELECOMMUTE":
        places.append("Remote")
        for region in items(row.get("applicantLocationRequirements", [])):
            places.append(region["name"])
    job = dict(title=plain(row["title"]), company=plain(row["hiringOrganization"]["name"]),
               location=" · ".join(places), source=urlparse(url).hostname,
               url=url, body=plain(row.get("description")), published=row.get("datePosted"), posted=(row.get("datePosted") or "")[:10])
    if (accept(job) if accept else relevant(job, area)):
        return job


def search_all(area=""):
    jobs = []
    completed = 0
    for board, company in BOARDS.items():
        try:
            jobs.extend(board_jobs(board, company, area))
            completed += 1
        except (requests.RequestException, KeyError, TypeError, ValueError):
            print("Board unavailable:", board)
    print("Employer boards checked:", completed, "Matching roles:", len(jobs))
    urls = set()
    with DDGS(timeout=10) as search:
        for city in ([area] if area else ("Ahmedabad", "GIFT City", "Gandhinagar", "remote India")):
            for term in ("derivatives trader", "quantitative analyst", "trading analyst"):
                try:
                    for result in search.text(f"{term} hiring {city} jobs", max_results=10):
                        url = result.get("href") or result.get("url")
                        if url and candidate(url):
                            urls.add(url)
                    completed += 1
                except Exception as exc:
                    print("Search unavailable:", type(exc).__name__)
    if not completed:
        raise RuntimeError("No job sources available")
    for url in sorted(urls)[:30]:
        try:
            response = requests.get(url, timeout=8, allow_redirects=False)
            if response.status_code == 200:
                job = parse_page(response.content, url, area)
                if job:
                    jobs.append(job)
        except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError):
            continue
    return list({job["url"]: job for job in jobs}.values())
