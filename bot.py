import os
import re
import json
import requests

TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

BASE = "https://disconnection.voe.com.ua"
API = BASE + "/api/search.php"
STATE_FILE = "last.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "uk-UA,uk;q=0.9",
}

ADDRESS = {
    "selected_eic": "",
    "website": "",
    "type": "address",
    "value": "502451",
    "city_id": "523282601",
    "city_label": "с.Рудницьке (Піщанський Район/Смт Піщанка)",
    "street_id": "23153",
    "street_label": "вулиця Центральна",
    "house_id": "502451",
    "house_label": "42",
}


def send(text):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text},
        timeout=30,
    )
    print("Telegram:", r.status_code, r.text[:200])
    r.raise_for_status()


def get_csrf(session):
    r = session.get(BASE, headers=HEADERS, timeout=30)
    print("Головна сторінка:", r.status_code)
    html = r.text
    patterns = [
        r'name=["\']csrf["\'][^>]*value=["\']([^"\']+)["\']',
        r'value=["\']([^"\']+)["\'][^>]*name=["\']csrf["\']',
        r'csrf["\']?\s*[:=]\s*["\']([0-9a-zA-Z_\-]{16,})["\']',
        r'<meta[^>]*csrf[^>]*content=["\']([^"\']+)["\']',
    ]
    for p in patterns:
        m = re.search(p, html, re.I)
        if m:
            return m.group(1)
    for name, value in session.cookies.items():
        if "csrf" in name.lower():
            return value
    print("csrf не знайдено. Початок сторінки:")
    print(html[:1500])
    raise SystemExit("Не вдалося знайти csrf")


def to_min(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def fmt(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def day_intervals(row):
    items = []
    for cell in row["cells"]:
        for seg in cell.get("segments", []):
            a, b = seg["label"].split("-")
            start, end = to_min(a), to_min(b)
            if b.endswith(":59"):
                end += 1
            items.append([start, end])
    items.sort()
    merged = []
    for s, e in items:
        if merged and merged[-1][1] == s:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    return merged


def build_text(data):
    parts = []
    for table in data["tables"]:
        parts.append(f"💡 Черга {table['listnum']}")
        for row in table["rows"]:
            parts.append(f"\n📅 {row['label']}")
            intervals = day_intervals(row)
            if not intervals:
                parts.append("✅ Відключень немає")
            for s, e in intervals:
                parts.append(f"🔴 {fmt(s)} – {fmt(e)}")
    return "\n".join(parts)


def main():
    session = requests.Session()
    csrf = get_csrf(session)
    payload = dict(ADDRESS, csrf=csrf)
    r = session.post(
        API,
        data=payload,
        headers=dict(HEADERS, Referer=BASE + "/", Origin=BASE),
        timeout=30,
    )
    print("search.php:", r.status_code)
    if r.status_code != 200:
        print(r.text[:1500])
        raise SystemExit("Сайт відповів помилкою")
    data = r.json()
    if not data.get("ok") or not data.get("tables"):
        print(json.dumps(data, ensure_ascii=False)[:1500])
        raise SystemExit("У відповіді немає графіка")

    text = build_text(data)
    print(text)

    old = ""
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            old = json.load(f).get("text", "")

    if text != old:
        send("⚡ Графік відключень світла\n\n" + text)
    else:
        print("Без змін, повідомлення не надсилаю")

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"text": text}, f, ensure_ascii=False)


main()
