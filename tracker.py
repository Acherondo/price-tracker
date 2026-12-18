import csv
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
import requests

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "prices.csv"

# 追蹤清單：未來要加其他平台，只要新增 platform 與對應 fetcher 即可
TARGETS = [
    {
        "platform": "pchome_24h",
        "url": "https://24h.pchome.com.tw/prod/DYAJNZ-A900KFJI9",
        "target_price": 43500,
    },
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://24h.pchome.com.tw/",
    "Accept": "*/*",
}


def extract_pchome_prefix(url: str) -> str:
    prod_part = url.split("/prod/")[-1].split("?")[0].strip("/")
    # 去掉尾端 -000 這類賣場規格碼，保留商品主體前綴以抓全部賣場
    return re.sub(r"-\d{3}$", "", prod_part)


def parse_jsonp_dict(raw_text: str) -> dict:
    decoder = json.JSONDecoder()
    text = raw_text.strip()
    first_brace = text.find("{")
    if first_brace == -1:
        raise ValueError(f"找不到 JSON 起點：{text[:200]}")

    second_brace = text.find("{", first_brace + 1)
    candidates = [idx for idx in (second_brace, first_brace) if idx != -1]
    for idx in candidates:
        try:
            data, _ = decoder.raw_decode(text[idx:])
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            continue
    raise ValueError(f"無法解析 PChome 回傳：{text[:200]}")


def fetch_pchome_all_listings(url: str, target_price: int | None) -> list[dict]:
    prefix = extract_pchome_prefix(url)
    api_url = (
        f"https://ecapi-cdn.pchome.com.tw/ecshop/prodapi/v2/prod/{prefix}"
        "&fields=Name,Price&_callback=json"
    )
    resp = requests.get(api_url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = parse_jsonp_dict(resp.text)

    # 有些回傳只給單筆，若數量剛好等於前綴長度或想抓全部賣場，可再補查搜尋 API
    records = []
    matched_keys = [k for k in data if k.startswith(prefix)] or list(data.keys())

    for sku in matched_keys:
        info = data.get(sku)
        if not isinstance(info, dict):
            continue
        price_info = info.get("Price") if isinstance(info.get("Price"), dict) else {}
        price = price_info.get("P")
        if price is None:
            continue
        price_num = int(price)
        alert = target_price is not None and price_num <= target_price
        records.append(
            {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "platform": "pchome_24h",
                "sku": sku,
                "name": info.get("Name", "未知商品"),
                "price": price_num,
                "market_price": price_info.get("M", ""),
                "low_price": price_info.get("Low", ""),
                "discount": price_info.get("DiscountText", ""),
                "target_price": target_price if target_price is not None else "",
                "alert": "YES" if alert else "NO",
                "url": f"https://24h.pchome.com.tw/prod/{sku}",
            }
        )
    return records


def fetch_by_platform(target: dict) -> list[dict]:
    platform = target["platform"]
    if platform == "pchome_24h":
        return fetch_pchome_all_listings(target["url"], target.get("target_price"))
    raise NotImplementedError(f"尚未實作平台：{platform}")


def append_csv(rows: list[dict], csv_path: Path = CSV_PATH) -> None:
    fieldnames = [
        "timestamp",
        "platform",
        "sku",
        "name",
        "price",
        "market_price",
        "low_price",
        "discount",
        "target_price",
        "alert",
        "url",
    ]
    file_exists = csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerows(rows)


def send_macos_notification(title: str, message: str) -> None:
    safe_title = title.replace('"', '\\"')
    safe_msg = message.replace('"', '\\"')
    script = f'display notification "{safe_msg}" with title "{safe_title}"'
    subprocess.run(["osascript", "-e", script], check=False)


def main() -> None:
    all_rows: list[dict] = []
    for target in TARGETS:
        try:
            rows = fetch_by_platform(target)
            all_rows.extend(rows)
        except Exception as exc:
            print(f"[ERROR] {target['platform']} {target['url']} -> {exc}", file=sys.stderr)

    if not all_rows:
        print("本次未抓到任何商品資料。")
        return

    append_csv(all_rows)

    for r in all_rows:
        prefix_mark = "🚨 達標！" if r["alert"] == "YES" else "  "
        print(
            f"{prefix_mark}[{r['platform']}] {r['sku']} | {r['name']} | "
            f"現價: {r['price']} 元 (目標: {r['target_price']} 元, Low: {r['low_price']})"
        )
        if r["alert"] == "YES":
            send_macos_notification(
                "降價提醒",
                f"{r['name']}（{r['sku']}）現價 {r['price']} 元，已達標",
            )


if __name__ == "__main__":
    main()