"""Source-linked Indian trading directory. One row per firm or group."""
import re
from html import escape

GIFT = "GIFT City, Gandhinagar, Gujarat"
NCR = "Gurugram, Haryana"
BOM = "Mumbai, Maharashtra"
DEL = "New Delhi, Delhi"
BLR = "Bengaluru, Karnataka"
# Name, business, firm-level prop evidence, source, office locations
FIRMS = [
    ("Graviton Research Capital", "Prop quant trading", True, "www.gravitontrading.com",
     ["GIFT Tower One, " + GIFT, "Sector 19, " + NCR]),
    ("Jainam Group", "Brokerage + prop", True, "www.jainam.in",
     ["Signature Tower, " + GIFT, "Piplod, Surat, Gujarat", "Dumas Road, Surat, Gujarat"]),
    ("Open Futures", "Algorithmic trading", False, "openfutures.in", [GIFT, "Nehru Place, " + DEL]),
    ("Futures First", "Derivatives markets", False, "futuresfirst.com",
     ["Westgate Business Bay, SG Highway, Ahmedabad, Gujarat", "Sector 43, " + NCR,
      "Salt Lake, Kolkata, West Bengal", "Tonk Road, Jaipur, Rajasthan",
      "Hitech City, Hyderabad, Telangana", "Kadubeesanahalli, " + BLR]),
    ("Kunvarji", "Broking & commodities", False, "kunvarji.com", ["Makarba, Ahmedabad, Gujarat"]),
    ("Upstox Group", "Brokerage", False, "upstox.com", [GIFT, "Dadar, " + BOM, "Barakhamba Road, " + DEL]),
    ("Quadeye", "Prop HFT", True, "www.quadeye.com", ["Golf Course Road, " + NCR]),
    ("Dolat Group", "Prop trading", True, "www.dolatcapital.com/contact-us/", ["Prabhadevi, " + BOM]),
    ("APT Portfolio", "Prop trading", True, "www.aptportfolio.com", [DEL]),
    ("Choice", "Brokerage + prop", True, "choiceindia.com", ["Andheri East, " + BOM]),
    ("AlphaGrep", "Quant trading", False, "alpha-grep.com",
     ["Sector 43, " + NCR, "Bandra Kurla Complex, " + BOM, "Koramangala, " + BLR]),
    ("IMC Trading", "Market making", False, "www.imc.com/in/contact/offices", [BOM]),
]
# Locations reported on employer feeds, not necessarily physical offices.
HIRING = [
    ("Tower Research Capital", "Quant trading", False, "towerresearchcapital", [GIFT]),
    ("Jump Trading", "Quant trading", False, "jumptrading", [GIFT, BOM]),
    ("WorldQuant", "Quant investing", False, "worldquant", [BOM]),
    ("Graviton Research Capital", "Prop quant trading", True, "gravitonresearchcapital",
     ["Noida, Uttar Pradesh"]),
]


def tokens(text):
    text = re.sub(r"[^\w]+", " ", text.casefold()).strip()
    for alias, value in {"giftcity": "gift city", "gurgaon": "gurugram",
                         "bangalore": "bengaluru", "amdavad": "ahmedabad",
                         "gujrat": "gujarat", "bombay": "mumbai",
                         "sg road": "sg highway", "bkc": "bandra kurla complex",
                         "gujarat state": "gujarat"}.items():
        text = re.sub(r"\b" + alias + r"\b", value, text)
    return set(text.split())


def directory(query, prop=False):
    wanted = tokens(query)
    if not wanted or len(query) > 80:
        return ["Try /companies Gujarat, /companies GIFT City or /prop India"]
    entries = {}
    for rows, label in ((FIRMS, "Office"), (HIRING, "Hiring location")):
        for name, business, confirmed, source, locations in rows:
            if prop and not confirmed:
                continue
            places = [p for p in locations if wanted <= tokens(p + " India")]
            if not places:
                continue
            url = ("https://" + source if rows is FIRMS else
                   "https://job-boards.greenhouse.io/" + source)
            line = f'📍 {label} · {escape(" / ".join(places))} · <a href="{url}">Source</a>'
            entries.setdefault((not confirmed, name, business), []).append(line)
    count = sum(not key[0] for key in entries)
    header = (f"<b>{escape(query)} · {len(entries)} firms in directory</b>\n"
              f"Prop disclosed by {count} firms. Local desks and current vacancies unconfirmed.")
    pages = [header]
    for i, key in enumerate(sorted(entries), 1):
        _, name, business = key
        block = f"\n\n{i}. <b>{escape(name)}</b> · {escape(business)}\n" + "\n".join(entries[key])
        if len(pages[-1]) + len(block) > 3500:
            pages.append("<b>Continued</b>")
        pages[-1] += block
    if not entries:
        pages[0] += "\nCoverage is limited. Try /companies India or a wider area."
    return pages
