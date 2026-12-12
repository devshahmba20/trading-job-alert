"""Source-linked Indian trading directory. One row per firm or group."""
import re
from html import escape

GIFT = "GIFT City, Gandhinagar, Gujarat"
NCR = "Gurugram, Haryana"
BOM = "Mumbai, Maharashtra"
DEL = "New Delhi, Delhi"
BLR = "Bengaluru, Karnataka"
# Name, business, firm-level prop evidence, source, office locations
PROP_SOURCES = {
    "C D Integrated Services": "cdintegrated.com/profile.php",
    "Arya Fin Group": "aryafingroup.in",
    "Millennium Stock Broking": "www.msbpl.in",
}

FIRMS = [
    ("Jiaum Broking LLP", "Proprietary trading", True, "jiaum.com", ["Rajkot, Gujarat"]),
    ("Deltax Broking", "Stock broking", False, "deltaxbroking.com", ["Surat, Gujarat"]),
    ("JK Securities", "Stock broking", False, "www.jksecurities.com", ["Sardar Gunj Road, Anand, Gujarat"]),
    ("Kwikwiz Alpha Pvt Ltd", "Derivatives trading", False, "www.kwikwiz.in",
     ["Near City Gold, Ashram Road, Ahmedabad, Gujarat"]),
    ("KIFS Stock Brokers", "Equity derivatives", False, "kifsstockbrokers.com",
     ["Iskon Ambli Road, Ahmedabad, Gujarat", GIFT]),
    ("ACML Capital Markets", "Brokerage & derivatives", False, "www.acml.in",
     ["Panjarapole, Ambawadi, Ahmedabad, Gujarat"]),
    ("Mansukh Securities & Finance (Moneysukh)", "Stock broking", False,
     "support.moneysukh.com/basic-details-of-moneysukh/",
     ["Stadium Circle, Navrangpura, Ahmedabad, Gujarat",
      "Swastik Society, Navrangpura, Ahmedabad, Gujarat"]),
    ("Junomoneta Finsol", "Technology-driven trading", False, "www.junomoneta.in/contact",
     ["Mondeal Business Park 2, Bodakdev, SG Highway, Ahmedabad, Gujarat"]),
    ("C D Integrated Services", "Prop trading", True, "cdintegrated.com/contact-us.php",
     ["C D House, Anand Nagar Road, Azad Society, Ahmedabad, Gujarat"]),
    ("Arya Fin Group", "Prop trading", True, "aryafingroup.in/contact-us/",
     ["Privilon, Ambli-BRT Road, SG Highway, Ahmedabad, Gujarat", "GIFT One Tower, " + GIFT]),
    ("Marwadi Shares and Finance", "Stock broking", False, "www.marwadichandaranagroup.com/contact",
     ["X-Change Plaza, " + GIFT, "Marwadi Financial Plaza, Nana Mava Main Road, Rajkot, Gujarat"]),
    ("Millennium Stock Broking", "Brokerage + prop", True, "www.msbpl.in/contact-2/",
     ["DSCCSL, Road 5E, Block 53, Zone 5, DTA, Gandhinagar, Gujarat", "Martin Burn House, Kolkata, West Bengal"]),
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
                         "s g road": "sg highway", "anandnagar": "anand nagar", "kwikwise": "kwikwiz", "sg road": "sg highway", "bkc": "bandra kurla complex",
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
            if name in PROP_SOURCES:
                line += f' · <a href="https://{PROP_SOURCES[name]}">Prop disclosure</a>'
            entries.setdefault((not confirmed, name, business), []).append(line)
    count = sum(not key[0] for key in entries)
    header = (f"<b>{escape(query)} · {len(entries)} firms in directory</b>\n"
              f"Prop disclosed by {count} firms. Local desks and vacancies unconfirmed. Web leads follow separately.")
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
