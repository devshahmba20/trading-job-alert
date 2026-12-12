# Trading job alerts

Every 30 minutes GitHub Actions searches the web for trading and derivatives roles, prioritizing Ahmedabad and GIFT City. It sends up to ten new links scoring at least 45/100 per run. Experience around four years is a preference. Results may include search pages or expired listings.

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
