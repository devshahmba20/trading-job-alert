"""Public IFSCA directory with daily cache and last successful fallback."""
from ifsc_groups import GROUPS, EVIDENCE
import json
import re
from datetime import date
from html import escape
from pathlib import Path

import requests

CACHE = Path(__file__).with_name("ifsca-dealers.json")
SOURCE = "https://ifsca.gov.in/Pages/Contents/Capital_Market_Intermediaries"
SEBI = "https://www.sebi.gov.in/sebiweb/other/OtherAction.do?doRecognisedFpi=yes&amp;intmId=31"


def fetch():
    names = {}
    for page in range(1, 11):
        response = requests.get("https://ifsca.gov.in/DirectoryList/DirectoryGetList",
                                params=dict(PageNumber=page, PageSize=100, ParentTypeId=3, Id=33),
                                timeout=12)
        response.raise_for_status()
        rows = response.json()["data"]
        info = rows[0]["PaginationRequest"]
        if info["PageNumber"] != page:
            raise ValueError("unexpected page")
        for row in rows:
            name = " ".join(row["Title"].split())
            if row["DirSubCategoryName"] != "Broker Dealers" or not name or len(name) > 300:
                raise ValueError("unexpected record")
            names[name.casefold()] = name
        if page == info["TotalPage"]:
            return sorted(names.values(), key=str.casefold)
    raise ValueError("incomplete directory")


def dealers():
    today = date.today().isoformat()
    try:
        data = json.loads(CACHE.read_text())
    except (OSError, ValueError):
        data = {}
    if data.get("date") != today:
        try:
            fresh = dict(date=today, names=fetch())
            tmp = CACHE.with_suffix(".tmp")
            tmp.write_text(json.dumps(fresh))
            tmp.replace(CACHE)
            data = fresh
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            pass
    return data


def pages(query=""):
    data = dealers()
    link = f'<a href="{SOURCE}">IFSCA · List of Broker Dealers</a>'
    if not data:
        yield "Directory unavailable. " + link
        return
    term = re.sub(r"\s+", " ", query.strip()).casefold()
    groups = {key: [] for key in GROUPS}
    lookup = {n.casefold(): key for key, (_, _, members) in GROUPS.items() for n in members}
    for name in data["names"]:
        groups[lookup.get(name.casefold(), "other")].append(name)
    if term == "summary":
        lines = [link, f"<b>{len(data['names'])} names</b> · {data['date']}",
                 "Suggested searches by firm or group. Local desks and vacancies unconfirmed."]
        for key, members in groups.items():
            title, roles, _ = GROUPS[key]
            lines.append(f"\n<b>{escape(title)} · {len(members)}</b>  /ifsc {key}\n{roles}")
        lines.append("\n<b>Start here</b>")
        active = {n.casefold() for n in groups["focus"]}
        for name, (brand, desc, url) in EVIDENCE.items():
            if name.casefold() in active:
                lines.append(f'<a href="{url}">{brand}</a> · {desc}')
        yield "\n".join(lines)
        return
    if term in groups:
        names = groups[term]
        link += "\n" + escape(GROUPS[term][0])
    else:
        names = [n for n in data["names"] if term == "all" or term in n.casefold()]
    page = (f"{link}\n<b>{len(names)} names</b> · fetched {data['date']}\n"
            "Registration only. Local desk, prop trading and vacancies unconfirmed.")
    for i, name in enumerate(names, 1):
        line = f"\n{i}. {escape(name)}"
        if len(page) + len(line) > 3500:
            yield page
            page = link
        page += line
    yield page
