import os
import re
import json
import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from zoneinfo import ZoneInfo

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = os.environ.get("ADMIN_ID", "")

SITE_URL = "https://ravijewellers.lk/"
SUBSCRIBERS_FILE = "subscribers.json"
LAST_RATE_FILE = "last_rate.txt"

CHECK_SECONDS = 60

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

API = f"https://api.telegram.org/bot{BOT_TOKEN}"


def sri_lanka_time():
    return datetime.now(ZoneInfo("Asia/Colombo")).strftime("%Y-%m-%d %I:%M %p")


def load_subscribers():
    try:
        with open(SUBSCRIBERS_FILE, "r") as f:
            return set(json.load(f))
    except:
        return set()


def save_subscribers(subscribers):
    with open(SUBSCRIBERS_FILE, "w") as f:
        json.dump(list(subscribers), f)


def get_last_rate():
    try:
        with open(LAST_RATE_FILE, "r") as f:
            return f.read().strip()
    except:
        return ""


def save_last_rate(rate):
    with open(LAST_RATE_FILE, "w") as f:
        f.write(str(rate))


def send_message(chat_id, text):
    try:
        requests.post(
            f"{API}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML"
            },
            timeout=20
        )
    except Exception as e:
        print("Send error:", e)


def broadcast(text):
    subscribers = load_subscribers()
    for chat_id in list(subscribers):
        send_message(chat_id, text)
        time.sleep(0.05)


def get_gold_rate():
    r = requests.get(SITE_URL, headers=HEADERS, timeout=30)
    r.raise_for_status()

    soup = BeautifulSoup(r.text, "html.parser")
    text = soup.get_text(" ", strip=True)

    # Find values like Rs. 346,000 / LKR 346000 / 346,000
    matches = re.findall(r"(?:Rs\.?|LKR)?\s*([0-9]{3},[0-9]{3}|[0-9]{6})", text, re.I)

    rates = []
    for m in matches:
        value = int(m.replace(",", ""))
        if 200000 <= value <= 600000:
            rates.append(value)

    if not rates:
        raise Exception("Gold rate not found on Ravi Jewellers website")

    return max(rates)


def format_money(value):
    return f"Rs.{value:,.0f}"


def make_update_message(old_rate, new_rate):
    diff = new_rate - old_rate

    if diff > 0:
        icon = "🟢"
        status = "INCREASED"
        arrow = "⬆"
    else:
        icon = "🔴"
        status = "DECREASED"
        arrow = "⬇"

    return f"""{icon} <b>Ravi Jewellers Gold Rate {status}</b>

Old Rate: {format_money(old_rate)}
New Rate: {format_money(new_rate)}

{arrow} Difference: {format_money(abs(diff))}

Time: {sri_lanka_time()}
Source: {SITE_URL}"""


def handle_updates(offset):
    url = f"{API}/getUpdates"
    params = {
        "timeout": 20,
        "offset": offset
    }

    try:
        data = requests.get(url, params=params, timeout=30).json()
    except Exception as e:
        print("Update error:", e)
        return offset

    subscribers = load_subscribers()

    for update in data.get("result", []):
        offset = update["update_id"] + 1

        message = update.get("message", {})
        chat = message.get("chat", {})
        chat_id = str(chat.get("id", ""))
        text = message.get("text", "")

        if not chat_id:
            continue

        if text == "/start":
            subscribers.add(chat_id)
            save_subscribers(subscribers)

            send_message(chat_id, """✅ You are subscribed.

You will receive Ravi Jewellers gold rate increase/decrease alerts.

Commands:
/rate - Current gold rate
/stop - Stop alerts""")

        elif text == "/stop":
            subscribers.discard(chat_id)
            save_subscribers(subscribers)
            send_message(chat_id, "❌ You are unsubscribed.")

        elif text == "/rate":
            try:
                rate = get_gold_rate()
                send_message(chat_id, f"🏆 Current Ravi Jewellers Gold Rate\n\n{format_money(rate)}\n\nTime: {sri_lanka_time()}")
            except Exception as e:
                send_message(chat_id, f"Could not get rate now.\nError: {e}")

        elif text == "/users":
            if ADMIN_ID and chat_id == ADMIN_ID:
                send_message(chat_id, f"Total subscribers: {len(subscribers)}")
            else:
                send_message(chat_id, "This command is only for admin.")

    return offset


def check_gold_change():
    try:
        new_rate = get_gold_rate()
        last_rate = get_last_rate()

        if not last_rate:
            save_last_rate(new_rate)
            print("First rate saved:", new_rate)
            return

        old_rate = int(last_rate)

        if new_rate != old_rate:
            msg = make_update_message(old_rate, new_rate)
            broadcast(msg)
            save_last_rate(new_rate)
            print("Update sent:", old_rate, new_rate)
        else:
            print("No change:", new_rate)

    except Exception as e:
        print("Check error:", e)


def main():
    print("Bot started...")
    offset = None
    last_check = 0

    while True:
        offset = handle_updates(offset)

        now = time.time()
        if now - last_check >= CHECK_SECONDS:
            check_gold_change()
            last_check = now

        time.sleep(2)


if __name__ == "__main__":
    main()
