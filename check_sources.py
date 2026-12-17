from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from bs4 import BeautifulSoup
import requests

DATA_PATH = Path("data/latest.json")

SOURCES = {
    "student_capital": {
        "title": "Студенческий (семейный) капитал",
        "url": "minsoc.gov74.ru",
        "pattern": r"(1\s?\d{3}\s?\d{3})\s*(?:₽|руб)",
        "fallback": 1081600,
    },
    "birth_lump_sum": {
        "title": "Областное единовременное пособие при рождении",
        "url": "minsoc.gov74.ru",
        "pattern": r"(\d\s?\d{3})\s*(?:₽|руб)",
        "fallback": 7154,
    },
}


def parse_amount(text: str, pattern: str) -> int | None:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return None
    digits = re.sub(r"\s+", "", match.group(1))
    return int(digits)


def main() -> None:
    previous = json.loads(DATA_PATH.read_text(encoding="utf-8")) if DATA_PATH.exists() else {"items": {}}
    now_iso = datetime.now(timezone.utc).isoformat()
    result = {"checkedAt": now_iso, "items": {}}

    headers = {"User-Agent": "Mozilla/5.0 (compatible; ChelyabinskStudentMapBot/1.0)"}

    for key, cfg in SOURCES.items():
        prev_item = previous.get("items", {}).get(key, {})
        prev_amount = prev_item.get("amount", cfg["fallback"])
        target_url = cfg["url"] if cfg["url"].startswith("http") else f"https://{cfg['url']}"
        try:
            resp = requests.get(target_url, headers=headers, timeout=20)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            clean_text = " ".join(soup.get_text(" ").split())
            amount = parse_amount(clean_text, cfg["pattern"])
            page_hash = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()[:12]

            if amount is None:
                status = "pattern_miss"
                final_amount = prev_amount
            elif amount != prev_amount:
                status = "changed"
                final_amount = amount
            else:
                status = "ok"
                final_amount = amount

            result["items"][key] = {
                "title": cfg["title"],
                "url": cfg["url"],
                "amount": final_amount,
                "previousAmount": prev_amount,
                "status": status,
                "hash": page_hash,
                "lastOkAt": now_iso if status in {"ok", "changed"} else prev_item.get("lastOkAt"),
            }
        except Exception as exc:
            result["items"][key] = {
                "title": cfg["title"],
                "url": cfg["url"],
                "amount": prev_amount,
                "previousAmount": prev_amount,
                "status": "unreachable",
                "error": str(exc)[:160],
                "lastOkAt": prev_item.get("lastOkAt"),
            }

    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
