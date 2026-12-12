"""One private Telegram listener on an always-on computer."""
from concurrent.futures import ThreadPoolExecutor
from getpass import getpass
import time
import job_alert as bot


def work(cmd, area):
    try:
        bot.respond(cmd, area)
        if cmd == "/run" and not area:
            bot.run_search(True, False)
    except (Exception, SystemExit):
        print("Request failed. Check Telegram and network connectivity.")


def listen(pool):
    offset = None
    while True:
        try:
            batch = bot.updates(timeout=25, offset=offset)
        except RuntimeError:
            print("Polling interrupted. Retrying in 5 seconds.")
            time.sleep(5)
            continue
        for update in batch:
            for cmd, area in bot.commands([update]):
                pool.submit(work, cmd, area)
            offset = update["update_id"] + 1


if __name__ == "__main__":
    bot.BOT_TOKEN = bot.BOT_TOKEN or getpass("BotFather token (hidden): ").strip()
    bot.CHAT_ID = bot.CHAT_ID or input("Your private Telegram chat ID: ").strip()
    if not bot.CHAT_ID.isdecimal() or not bot.BOT_TOKEN:
        raise SystemExit("Check your chat ID and token.")
    print("Listening for Telegram commands. Press Ctrl+C to stop.")
    with ThreadPoolExecutor(max_workers=1) as pool:
        listen(pool)
