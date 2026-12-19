import csv
import os
from datetime import datetime, timezone, timedelta
import requests

# 追蹤設定
KEYWORD = "iPhone 18 Pro 256"
REQUIRED_ALL = ["iphone 18 pro", "256"]
EXCLUDE_ANY = [
    "pro max", "512", "1tb", "福利品", "二手", "整新",
    "展示機", "殼", "保護貼", "鏡頭貼", "轉接", "充電"
]
MIN_PRICE = 35000
MAX_PRICE = 50000
TARGET_PRICE = 42000  # 低於或等於這個價格就標記 ALERT

CSV_FILE = "prices.csv"
TW_TZ = timezone(timedelta(hours=8))


def fetch_pchome_min(keyword: str):
    url = "https://ecshweb.pchome.com.tw/search/v4.3/all/results"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
        "Referer": "https://24h.pchome.com.tw/",
    }
    params = {"q": keyword, "page": 1, "sort": "prc/ac"}
    r = requests.get(url, params=params, headers=headers, timeout=15)
    r.raise_for_status()
    prods = r.json().get("Prods") or []

    candidates = []
    for p in prods:
        name = (p.get("Name") or "").strip()
        name_l = name.lower()
        price = p.get("Price")
        pid = p.get("Id") or ""

        if not isinstance(price, (int, float)):
            continue
        if not (MIN_PRICE <= price <= MAX_PRICE):
            continue
        if not all(k in name_l for k in REQUIRED_ALL):
            continue
        if any(bad in name_l for bad in EXCLUDE_ANY):
            continue

        candidates.append({
            "platform": "pchome_24h",
            "sku": pid,
            "name": name,
            "price": int(price),
            "market_price": int(p.get("OriginPrice") or price),
            "url": f"https://24h.pchome.com.tw/prod/{pid}",
        })

    if not candidates:
        return None
    return min(candidates, key=lambda x: x["price"])


def append_csv(row: dict):
    file_exists = os.path.exists(CSV_FILE)
    fieldnames = [
        "timestamp", "platform", "sku", "name", "price",
        "market_price", "target_price", "alert", "url"
    ]
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def main():
    best = fetch_pchome_min(KEYWORD)
    if not best:
        print("找不到符合過濾條件的商品")
        return

    now_tw = datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M:%S")
    is_alert = "YES" if best["price"] <= TARGET_PRICE else "NO"

    row = {
        "timestamp": now_tw,
        "platform": best["platform"],
        "sku": best["sku"],
        "name": best["name"],
        "price": best["price"],
        "market_price": best["market_price"],
        "target_price": TARGET_PRICE,
        "alert": is_alert,
        "url": best["url"],
    }
    append_csv(row)
    print(f"[{now_tw}] 最低價: ${best['price']} | {best['name']} | alert={is_alert}")
    print(best["url"])


if __name__ == "__main__":
    main()