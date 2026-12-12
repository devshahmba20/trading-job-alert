# Trading job alerts

Every 30 minutes the workflow checks five employer Greenhouse feeds and searches for individual job pages with JobPosting data. It accepts trading-related titles in Gujarat or remote India and sends up to ten new links. GIFT City gets priority. Company and location come from the posting. Experience is extracted from description text when identifiable. Mentioned terms may be optional. Pages that block access, redirect, lack structured data or have expired are skipped. Listings may close without notice.

## Telegram setup

1. Create a bot with @BotFather using /newbot. Open the bot and press Start.
2. Add BOT_TOKEN and CHAT_ID under Settings → Secrets and variables → Actions → New repository secret. Use the destination chat ID. Keep tokens out of the repository and logs.
3. Enable Actions and scheduled workflows on the default branch. Select Actions → Trading Job Telegram Alert → Run workflow to run immediately. This sends real alerts if matches exist. Check the run log for counts.

GitHub can delay scheduled runs and disable schedules after 60 days of inactivity on public repositories. Cached delivery hashes (last 10,000) can expire or be evicted, allowing repeats. Failed deliveries stop the run and remain eligible next time.

## Local preview with Python 3.12

```sh
python -m pip install -r requirements.txt
python -m unittest
python job_alert.py --dry-run
```

Preview needs no credentials and leaves history unchanged. For live delivery set BOT_TOKEN and CHAT_ID in a local .env and run python job_alert.py.

## Refresh all matches

Send /run to the bot from the configured private chat. The Oracle listener handles commands. GitHub only scans jobs. This bot needs exclusive use of Telegram getUpdates without a webhook.

For an immediate request choose Actions → Trading Job Telegram Alert → Run workflow on main. Both modes include previously sent matches still found in the current search and remove the ten-alert cap. Regular half-hour scans still send up to ten unseen results. Local preview uses python job_alert.py --all --dry-run.

## Indian company directory

Send `/companies Gujarat`, `/companies GIFT City`, `/companies SG Highway` or `/companies India` in private chat. Use `/prop Gujarat` for firms with explicit proprietary activity. Queries match words in a single location. Firms appear once even if multiple offices match.

This is a manually curated snapshot from company sites and employer boards (12 December 2026). Edit FIRMS and HIRING in companies.py to expand coverage. Counts refer only to directory entries. An office can be a registered address. A hiring location records an advertised work location. Neither establishes a local prop desk or current vacancy. The prop flag applies at firm/group level.


## Live leads and optional instant mode

/companies and /prop return the local directory first, followed by live Bing leads via DDGS. Only send place names. The search provider receives the place and trading terms. Search snippets can be incorrect or unavailable. Leads are separate from confirmed directory counts.

For immediate polling on Windows, install Python 3.12 with its launcher. Download the repository ZIP, extract it and open StartBot.cmd. Enter your token privately in the local prompt and your numeric private chat ID. The launcher does not save them. Keep the computer awake and connected. Stop with Ctrl+C. Linux users can install requirements and run python instant.py.


Only one Telegram listener should run. Keep StartBot.cmd closed while Oracle is active. GitHub runs scheduled and manual job searches with separate delivery history.

### Persistent discovery on Oracle

From the checkout run `git pull --ff-only && bash update-directory.sh`. This updates the running listener after tests without replacing .env or data. Use /companies Gujarat or /prop Rajkot to refresh. /saved Gujarat returns the directory plus saved results without network search. The SQLite file company_leads.sqlite3 in the service directory persists through restarts. Remove that file while the service is stopped to reset the local web history.

Matches use snippets, including individual hiring pages. Firms can appear under multiple domains. A state query adds searches for up to six cities and matches other cities using a partial Indian city index adapted from https://github.com/nshntarora/Indian-Cities-JSON (CITIES-LICENSE). Coverage varies with search availability, geographic ambiguity and the public web. Results remain unverified and may age. Each result links to its source.

### Public broker directory

Use /ifsc or /ifsc Kotak for IFSCA broker dealers. The public directory is refreshed on first use each day and falls back to the last dated local snapshot. It is separate from office and prop counts. /companies includes a manual SEBI equity derivatives broker lookup link. No paid API, subscription or billing key is required.

/ifsc gives a summary. /ifsc all lists every name. See [job search groups](IFSC.md) for filters. New names default to other.

## Personal Telegram assistant on Oracle

Run `cd ~/trading-job-alert && git pull --ff-only && bash update-directory.sh` and send /menu from your private Telegram chat. Stop any other listener. The updater installs XlsxWriter inside this bot's environment, checks tests and restarts the bot.

- /profile shows defaults. Edit via /set years 4, /set skills Python, Excel, Options or /set roles Trader, Quantitative Analyst. /set location Ahmedabad, GIFT City changes ranking. /set salary is a note. /set region Gujarat changes the daily search area. Location queries are sent to web search providers.
- /run lists default Gujarat and remote India results. /jobs Mumbai searches a specific place. /best ranks up to five available results using role, location, stated experience and keyword overlap. Missing terms mean only that the listing did not mention them. /fresh requires a timestamp with time zone within 24 hours. /propjobs, /options, /arbitrage and /remote use keywords. /hiring Gujarat lists employers from matching vacancies.
- /company Arya, /contact Quadeye, /compare Arya | Jainam and /nearby Makarba use directory names and location text. Contacts are manually sourced from company websites and may change.
- Use IDs from Oracle searches, not GitHub alert numbers. /save 12, /applied 12, /interview 12 YYYY-MM-DD, /followup 12 YYYY-MM-DD and /rejected 12 record local status. /savedjobs lists saved jobs. /saved Gujarat is for company leads. /excel delivers personal job history to this chat. No applications are submitted.
- After 09:00 India time the listener sends one daily tracker report including today's interviews and due follow-ups, then searches for new company leads. /report and /newcompany show the tracker and latest discovery summary. Long searches can delay replies. No unattended discovery while the listener is stopped.
- Personal settings and tracker live in personal.sqlite3 under the installed listener folder. Keep this file private. GitHub scans have separate storage and use the default search settings.

## Search any field without changing trading alerts

Send `sales related` (also accepts `sales releted`), `HR in Surat`, or `/find Mechanical Engineer | Rajkot`. For any role or unusual area name, use the explicit vertical bar separator. The default region comes from /set region. Use only a field and a place as search terms. Employers and search providers receive these terms.

- /jobs Sales | Ahmedabad shows jobs with tracker IDs.
- /companies Sales | Ahmedabad groups openings by employer and links to sources. Web leads are listed separately and may be inaccurate.
- /saved Sales | Gujarat shows previously found jobs, including ones that may have closed. The Excel tracker includes field tags.
- These searches are on demand. They leave the existing trading profile and scheduled alerts alone.

Search checks a sample of eight public SmartRecruiters employer feeds and web results. Each feed searches up to 100 rows and returns up to three matching openings. Up to 12 public job pages are checked per request. Titles and locations are matched against keywords and aliases. The directory is not exhaustive and a hiring location does not establish a physical office.
