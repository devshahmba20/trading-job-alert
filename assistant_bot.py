"""Single-user Telegram tools. Keep personal data in the listener directory."""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from io import BytesIO
import re
import sqlite3
import time
import requests

import discovery
import fields
from companies import FIRMS, HIRING, tokens

CONTACTS = {
    "APT Portfolio": ("https://www.aptportfolio.com/career/index.html", ""),
    "AlphaGrep": ("https://alpha-grep.com/career/", ""),
    "Arya Fin Group": ("https://aryafingroup.in/join-the-team/", ""),
    "C D Integrated Services": ("https://cdintegrated.com/career.php", ""),
    "Dolat Group": ("https://www.dolatcapital.com/careers/", ""),
    "Graviton Research Capital": ("https://www.gravitontrading.com/careers.html", ""),
    "IMC Trading": ("https://www.imc.com/in/search-careers", ""),
    "JK Securities": ("https://www.jksecurities.com/careers", "hr@jksecurities.com"),
    "Jainam Group": ("https://www.jainam.in/career", ""),
    "Mansukh Securities & Finance (Moneysukh)": ("https://www.moneysukh.com/Careers", ""),
    "Marwadi Shares and Finance": ("https://www.marwadichandaranagroup.com/careers", ""),
    "Millennium Stock Broking": ("https://www.msbpl.in/careers/", "careers@msbpl.in"),
    "Open Futures": ("https://openfutures.in/join-us/", "hiring@openfutures.co.in"),
    "Quadeye": ("https://www.quadeye.com/jobs", "career@quadeye.com"),
    "Upstox Group": ("https://upstox.com/careers/", ""),
}
DB = Path(__file__).with_name("personal.sqlite3")
IST = timezone(timedelta(hours=5, minutes=30))
DEFAULTS = dict(
    years="4",
    skills="Options, Derivatives, Excel, Python, Risk management",
    roles="Trader, Trading Analyst, Quantitative Analyst, Derivatives",
    location="Ahmedabad, GIFT City, Gandhinagar",
    salary="Unset",
    region="Gujarat",
)
BUTTONS = {
    "🔍 Jobs": "/run",
    "🎯 Best matches": "/best",
    "🏢 Companies": "/companies",
    "📈 Prop firms": "/prop",
    "💼 Saved jobs": "/savedjobs",
    "📩 Applied": "/applied",
    "📅 Interviews": "/interview",
    "🔔 Follow-ups": "/followup",
    "📊 Report": "/report",
    "📥 Excel": "/excel",
    "👤 Profile": "/profile",
    "⚙️ Settings": "/settings",
}
HELP = """<b>Job assistant</b>
Type sales related, HR in Surat or /find Mechanical Engineer | Rajkot
/companies Sales | Ahmedabad · /saved Sales | Ahmedabad
/jobs Ahmedabad · /best · /propjobs · /options · /arbitrage · /fresh · /remote
/company Arya · /contact Quadeye · /compare Arya | Jainam
/companies Gujarat · /nearby Makarba · /newcompany · /ifsc · /hiring Gujarat
/save 12 · /applied 12 · /rejected 12
/interview 12 2027-01-15 · /followup 12 2027-01-12
Use the job ID shown by /run. Tracking never submits applications.
/profile · /settings · /report · /excel"""


def now():
    return datetime.now(IST)


@contextmanager
def database():
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE IF NOT EXISTS prefs(k TEXT PRIMARY KEY,v TEXT)")
        db.execute("""CREATE TABLE IF NOT EXISTS jobs(
            id INTEGER PRIMARY KEY, hash TEXT UNIQUE, company TEXT, role TEXT, location TEXT,
            url TEXT, added TEXT, status TEXT DEFAULT 'Seen', interview TEXT, followup TEXT,
            updated TEXT)""")
        db.execute(
            "CREATE TABLE IF NOT EXISTS fields(field TEXT,job INTEGER,PRIMARY KEY(field,job))"
        )
        yield db


def prefs():
    with database() as db:
        return DEFAULTS | dict(db.execute("SELECT k,v FROM prefs"))


def setting(k, v):
    with database() as db:
        db.execute("INSERT OR REPLACE INTO prefs VALUES(?,?)", (k, v))


def remember(key, job):
    with database() as db:
        db.execute(
            """INSERT INTO jobs(hash,company,role,location,url,added) VALUES(?,?,?,?,?,?)
                    ON CONFLICT(hash) DO UPDATE SET company=excluded.company, role=excluded.role,
                    location=excluded.location,url=excluded.url""",
            (key, job["company"], job["title"], job["location"], job["url"], str(now().date())),
        )
        return db.execute("SELECT id FROM jobs WHERE hash=?", (key,)).fetchone()[0]


def fit(job, profile, experience):
    def hits(key, text):
        return [
            x.strip()
            for x in profile[key].split(",")
            if x.strip() and re.search(r"(?<!\w)" + re.escape(x.strip()) + r"(?!\w)", text, re.I)
        ]

    skills = hits("skills", job["body"] + " " + job["title"])
    missing = [x.strip() for x in profile["skills"].split(",") if x.strip() not in skills]
    reasons = []
    if hits("roles", job["title"]):
        reasons.append("role")
    if hits("location", job["location"]):
        reasons.append("location")
    years = [int(x) for x in re.findall(r"\d+", experience)][:2]
    rank = len(reasons) * 3 + min(len(skills), 3)
    if years:
        if int(profile["years"]) < years[0]:
            reasons.append("below stated experience")
            rank -= 5
        elif len(years) == 1 or int(profile["years"]) <= years[1]:
            reasons.append("experience")
            rank += 2
        else:
            reasons.append("above stated range")
    text = " · ".join(reasons + skills) or "Check requirements"
    if missing:
        text += "\nProfile terms absent from listing · " + ", ".join(missing)
    return rank, escape(text)


def company(query):
    lines = []
    for name, business, _, site, places in FIRMS + HIRING:
        if not tokens(query) or not tokens(query) <= tokens(name):
            continue
        url = (
            "https://" + site
            if "/" in site or "." in site
            else "https://job-boards.greenhouse.io/" + site
        )
        career, mail = CONTACTS.get(name, (url, ""))
        lines.append(
            f"<b>{escape(name)}</b> · {escape(business)}\n{escape(' / '.join(places))}\n"
            f'<a href="{url}">Source</a> · <a href="{career}">Careers / website</a>\n'
            + (mail or "No confirmed recruitment email")
        )
    return "\n\n".join(lines) or "No directory match. Try /company Arya."


def track(cmd, args):
    parts = args.split()
    status = {
        "/save": "Saved",
        "/applied": "Applied",
        "/rejected": "Rejected",
        "/interview": "Interview",
        "/followup": "Follow-up",
        "/savedjobs": "Saved",
    }[cmd]
    with database() as db:
        if not parts:
            where = "followup IS NOT NULL" if cmd == "/followup" else "status=?"
            rows = db.execute(
                "SELECT * FROM jobs WHERE " + where + " ORDER BY id DESC",
                () if cmd == "/followup" else (status,),
            )
            return "\n".join(job_line(r) for r in rows) or f"No entries · {status}"
        if not re.fullmatch("[0-9]{1,9}", parts[0]) or cmd == "/savedjobs":
            return "Use a numeric ID from /run, e.g. /save 12"
        ident = int(parts[0])
        job = db.execute("SELECT * FROM jobs WHERE id=?", (ident,)).fetchone()
        if not job:
            return "Unknown job ID. Use /run first."
        today = str(now().date())
        if cmd in ("/interview", "/followup"):
            try:
                day = str(datetime.strptime(parts[1], "%Y-%m-%d").date())
            except (IndexError, ValueError):
                return f"Use {cmd} {ident} YYYY-MM-DD"
            if job["status"] == "Rejected":
                return "Mark this job applied again before scheduling."
            if cmd == "/followup":
                db.execute("UPDATE jobs SET followup=?,updated=? WHERE id=?", (day, today, ident))
            else:
                db.execute(
                    "UPDATE jobs SET interview=?,status='Interview',updated=? WHERE id=?",
                    (day, today, ident),
                )
            status += " · " + day
        else:
            if cmd in ("/save", "/applied") and job["status"] not in ("Seen", "Saved", "Rejected"):
                return "Already tracked as " + job["status"]
            db.execute(
                "UPDATE jobs SET status=?,updated=?,interview=NULL,followup=NULL WHERE id=?",
                (status, today, ident),
            )
        return f"#{ident} · {escape(job['company'])} · {status}"


def job_line(r):
    dates = " ".join(k + " " + r[k] for k in ("interview", "followup") if r[k])
    return f'#{r["id"]} <a href="{escape(r["url"])}">{escape(r["company"][:80])} · {escape(r["role"][:90])}</a> {dates}'


def report():
    today = str(now().date())
    with database() as db:
        counts = dict(db.execute("SELECT status,count(*) FROM jobs GROUP BY status"))
        added = db.execute("SELECT count(*) FROM jobs WHERE added=?", (today,)).fetchone()[0]
        due = db.execute("SELECT * FROM jobs WHERE interview=? OR followup<=?", (today, today))
        return (
            f"<b>Job tracker · {today} IST</b>\nFirst tracked today · {added}\n"
            + "\n".join(
                f"{k} · {counts.get(k,0)}"
                for k in ("Seen", "Saved", "Applied", "Interview", "Rejected")
            )
            + "\nToday’s interviews and due follow-ups\n"
            + ("\n".join(job_line(r) for r in due) or "None")
        )


def workbook():
    import xlsxwriter

    data = BytesIO()
    with database() as db, xlsxwriter.Workbook(
        data, {"strings_to_formulas": False, "strings_to_urls": False}
    ) as book:
        sheet = book.add_worksheet("Job tracker")
        rows = db.execute(
            "SELECT id,company,role,location,status,interview,followup,added,updated,url,(SELECT group_concat(field) FROM fields WHERE job=jobs.id) AS fields FROM jobs ORDER BY id DESC"
        )
        sheet.freeze_panes(1, 1)
        for col, (field, width) in enumerate(
            zip(rows.description, (8, 32, 40, 30, 16, 16, 16, 16, 16, 60, 25))
        ):
            sheet.set_column(col, col, width)
            sheet.write(
                0,
                col,
                field[0].title(),
                book.add_format({"bold": True, "font_color": "white", "bg_color": "#124657"}),
            )
        last = 0
        for last, r in enumerate(rows, 1):
            sheet.write_row(last, 0, tuple(r))
        sheet.autofilter(0, 0, max(1, last), 10)
    return data.getvalue()


def send_lines(bot, text):
    page = ""
    for line in text.splitlines():
        if len(page) + len(line) > 3500 and page:
            bot.deliver(page)
            time.sleep(1.1)
            page = ""
        page += line + "\n"
    if page.strip():
        bot.deliver(page)


def field_search(bot, cmd, field, area):
    label = f"{escape(field.title())} · {escape(area)}"
    if cmd == "/saved":
        with database() as db:
            rows = db.execute(
                "SELECT jobs.* FROM jobs JOIN fields ON jobs.id=fields.job WHERE fields.field=? ORDER BY jobs.id DESC",
                (field,),
            )
            lines = [
                job_line(row) for row in rows if discovery.located(tokens(area), row["location"])
            ]
        return send_lines(
            bot,
            label
            + " · previously found, availability may change\n"
            + ("\n".join(lines) or "No saved results."),
        )
    bot.deliver("🔎 " + label + " · Checking employers and public job pages…")
    jobs, leads, available = fields.search(field, area)
    ids = {}
    for job in jobs:
        key = bot.make_key(job)
        if key not in ids:
            ident = remember(key, job)
            ids[key] = (ident, job)
            with database() as db:
                db.execute("INSERT OR IGNORE INTO fields VALUES(?,?)", (field, ident))
    count, summary = fields.companies([j for _, j in ids.values()])
    heading = f"<b>{label}</b>\n{len(ids)} listings · {count} employers"
    if available < len(fields.BOARDS) + 2:
        heading += " · partial coverage" if available else " · search unavailable"
    send_lines(bot, heading + "\n" + summary)
    if cmd not in ("/companies", "/hiring"):
        for ident, j in ids.values():
            time.sleep(1.1)
            snippet = escape(bot.clean(j["body"])[:300])
            bot.deliver(
                f"<b>Job #{ident}</b>\n{bot.format_message(j)}\n{snippet}\n/save {ident} · /applied {ident}"
            )
    if cmd not in ("/jobs", "/hiring"):
        leads.extend(fields.company_leads(field, area))
    if leads:
        send_lines(
            bot,
            "Unverified web leads · check employer and availability\n"
            + "\n".join(
                f'<a href="{escape(url)}">{escape(title[:110])}</a>' for url, title in leads[:10]
            ),
        )


def action(bot, cmd, args):
    p = prefs()
    query = fields.request(cmd, args, p["region"])
    if query:
        return field_search(bot, cmd, *query)
    if (
        cmd == "/find"
        or not cmd.startswith("/")
        or ("|" in args and cmd in ("/jobs", "/companies", "/saved", "/hiring"))
    ):
        return bot.deliver(fields.GUIDE)
    if cmd in ("/menu", "/help", "/start"):
        labels = list(BUTTONS)
        bot.send_telegram(
            HELP,
            {
                "keyboard": [labels[i : i + 2] for i in range(0, len(labels), 2)],
                "resize_keyboard": True,
            },
        )
    elif cmd == "/excel":
        result = requests.post(
            f"https://api.telegram.org/bot{bot.BOT_TOKEN}/sendDocument",
            data={"chat_id": bot.CHAT_ID},
            files={"document": ("Jobs.xlsx", workbook())},
            timeout=40,
        )
        if not result.ok or not result.json().get("ok"):
            raise RuntimeError("Upload failed")
    elif cmd in ("/profile", "/settings", "/set"):
        if cmd == "/set":
            key, _, value = args.partition(" ")
            value = value.strip()
            if (
                key not in DEFAULTS
                or not value
                or len(value) > 120
                or "\n" in value
                or (key == "years" and not re.fullmatch(r"[0-9]{1,2}", value))
                or (key == "region" and (not tokens(value) or len(value) > 60))
            ):
                return bot.deliver("Try /set years 4 or /set region Gujarat")
            setting(key, value)
            p[key] = value
        bot.deliver(
            "<b>Profile · editable preferences</b>\n"
            + "\n".join(f"{k} · {escape(p[k])}" for k in DEFAULTS)
            + "\n/set years 4\n/set skills Options, Python\n/set region Gujarat\nSalary is a note only."
        )
    elif cmd in ("/company", "/contact", "/compare"):
        names = args.split("|", 1) if cmd == "/compare" else [args]
        if cmd == "/compare" and len(names) == 1:
            names = args.split(maxsplit=1)
        send_lines(bot, "\n\n".join(company(n) for n in names) or HELP)
    elif cmd in ("/save", "/savedjobs", "/applied", "/rejected", "/interview", "/followup"):
        send_lines(bot, track(cmd, args))
    elif cmd == "/report":
        send_lines(bot, report())
    elif cmd == "/newcompany":
        send_lines(bot, p.get("recent", "No daily scan yet."))
    elif cmd in (
        "/run",
        "/jobs",
        "/best",
        "/propjobs",
        "/options",
        "/arbitrage",
        "/fresh",
        "/remote",
        "/hiring",
    ):
        bot.deliver("Searching job boards…")
        search_jobs(bot, cmd, args, p)
    elif cmd == "/nearby":
        bot.respond("/companies", args or p["region"])
    else:
        if cmd in ("/companies", "/prop", "/saved", "/ifsc"):
            bot.respond(cmd, args or (p["region"] if cmd != "/ifsc" else ""))
        elif cmd.startswith("/"):
            bot.deliver("Unknown command. Try /menu.")


def search_jobs(bot, cmd, args, p):
    offers = {}
    pattern = {
        "/options": r"\boptions?\b",
        "/propjobs": discovery.PROP,
        "/arbitrage": r"\barbitrage\b",
        "/remote": r"remote|work from home",
    }.get(cmd)
    if args and (not tokens(args) or len(args) > 60):
        return bot.deliver("Try /jobs Ahmedabad")
    for j in bot.search_all(args):
        if args and not tokens(args) <= tokens(j["location"]):
            continue
        text = j["location"] if cmd == "/remote" else j["title"] + " " + j["body"]
        if pattern and not re.search(pattern, text, re.I):
            continue
        if cmd == "/fresh":
            try:
                posted = datetime.fromisoformat(j["published"].replace("Z", "+00:00"))
                if not posted.tzinfo or not timedelta(0) <= now() - posted <= timedelta(days=1):
                    continue
            except (KeyError, ValueError, AttributeError):
                continue
        rank, why = fit(j, p, bot.experience(j))
        offers[bot.make_key(j)] = (rank, why, j)
    ordered = sorted(offers.items(), key=lambda x: -x[1][0])
    if cmd == "/best":
        ordered = ordered[:5]
    if cmd == "/hiring":
        return send_lines(
            bot,
            "\n".join(sorted({escape(j["company"]) for _, _, j in offers.values()}))
            or "No matching employers.",
        )
    bot.deliver(f"{len(ordered)} results from available sources")
    for key, (_, why, j) in ordered:
        ident = remember(key, j)
        time.sleep(1.1)
        bot.deliver(
            f"<b>Job #{ident}</b>\n{bot.format_message(j)}\n\n{why}\n/save {ident} · /applied {ident}"
        )


def daily(bot):
    today = str(now().date())
    settings = prefs()
    if now().hour < 9 or settings.get("daily") == today:
        return
    send_lines(bot, report())
    setting("daily", today)
    time.sleep(1.1)
    area = settings["region"]
    before = set(discovery.store_matches([], area, False))
    pages = list(discovery.live(area, False))
    after = discovery.store_matches([], area, False)
    new = sorted(set(after) - before)
    note = f"<b>{escape(area)} · {len(new)} new web leads</b> · {today}\nUnverified · /saved {escape(area)}"
    if pages and ("unavailable" in pages[0] or "partial search" in pages[0]):
        note += "\nSome web searches unavailable."
    for key in new:
        url, title, _, _ = after[key]
        note += f'\n<a href="{escape(url)}">{escape(title[:90])}</a>'
    setting("recent", note)
    send_lines(bot, note)
