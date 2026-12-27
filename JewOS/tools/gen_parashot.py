#!/usr/bin/env python3
"""Fetch the weekly Torah portion (parasha) schedule for Israel and bundle it
into the JewOS overlay.  The schedule is static data from Hebcal's public API
(https://www.hebcal.com) so that JewOS works fully offline afterwards.

Run:  python tools/gen_parashot.py [first_year] [last_year]
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "overlay" / "usr" / "share" / "jewos" / "hebrew" / "parashot.json"


def fetch_year(year: int) -> dict:
    params = {
        "v": "1", "cfg": "json", "start": f"{year}-01-01", "end": f"{year}-12-31",
        "i": "on", "s": "on", "lg": "ru",
    }
    url = "https://www.hebcal.com/hebcal?" + urllib.parse.urlencode(params)
    last = None
    import subprocess
    for attempt in range(4):
        try:
            raw = subprocess.run(["curl", "-sL", "--compressed", "--max-time", "90", url],
                                 capture_output=True, check=True).stdout
            data = json.loads(raw.decode("utf-8"))
            break
        except Exception as e:  # network hiccups: retry
            last = e
            print(f"  retry {year} ({attempt + 1}/4): {e}")
    else:
        raise RuntimeError(f"could not fetch {year}: {last}")
    out = {}
    for it in data.get("items", []):
        if it.get("category") != "parashat":
            continue
        he = it.get("hebrew", "").strip()
        en = it.get("title_orig", "").strip()
        ru = it.get("title", "").strip()
        if en.startswith("Parashat "):
            en = en[len("Parashat "):]
        if ru.startswith("Глава "):
            ru = ru[len("Глава "):]
        out[it["date"]] = {"he": he, "en": en, "ru": ru}
    return out


def main() -> None:
    y0 = int(sys.argv[1]) if len(sys.argv) > 1 else 2024
    y1 = int(sys.argv[2]) if len(sys.argv) > 2 else 2033
    table: dict[str, dict] = {}
    for y in range(y0, y1 + 1):
        part = fetch_year(y)
        table.update(part)
        print(f"{y}: {len(part)} Shabbatot with a parasha")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(table, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    print("wrote", OUT, len(table), "entries")


if __name__ == "__main__":
    main()
