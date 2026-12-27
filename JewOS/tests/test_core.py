#!/usr/bin/env python3
"""Offline sanity tests for jewos_core (run on any OS with pyluach+astral)."""
from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("JEWOS_PARASHOT_PATH", str(ROOT / "overlay" / "usr" / "share" / "jewos" / "hebrew" / "parashot.json"))
sys.path.insert(0, str(ROOT / "overlay" / "usr" / "share" / "jewos" / "lib"))

import jewos_core as c  # noqa: E402

TZ = ZoneInfo("Asia/Jerusalem")
ok = 0


def check(cond, msg):
    global ok
    if not cond:
        raise AssertionError(msg)
    ok += 1


def show_state(label, now, preview=None):
    st = c.build_state(now=now, cfg={"mode": "kiosk", "city": "jerusalem", "diaspora": False}, preview=preview)
    print(f"\n== {label} ({now:%Y-%m-%d %H:%M %a})")
    print("  phase:", st["phase"], "| active:", st["active"], "| kind:", st["kind"], "|", st["title_ru"], "/", st["title_he"])
    print("  hebrew:", st["hebrew"]["full_he"], "|", st["hebrew"]["full_ru"])
    print("  msg:", st["message_ru"])
    print("  candle:", st["candle_time"], "havdalah:", st["havdalah_time"], "ends:", st["ends_time"])
    if st["parasha"]:
        print("  parasha:", st["parasha"]["ru"], "/", st["parasha"]["he"], "/", st["parasha"]["en"])
    if st["holiday"]:
        print("  holiday:", st["holiday"]["name_ru"], "/", st["holiday"]["name_he"])
    if st["next"]:
        n = st["next"]
        print("  next:", n["kind"], n.get("start_date_ru"), n["start_time"], "in", round(n["start_in_sec"] / 3600, 1), "h",
              "| parasha:", (n.get("parasha") or {}).get("en"), "| holiday:", (n.get("holiday") or {}).get("name_ru"))
    print("  today:", [(e["name_ru"], e["kind"]) for e in st["holidays_today"]])
    return st


# --- basics ---------------------------------------------------------------
h = c.hebrew_info(date(2026, 12, 27))
print("hebrew_info:", h)
check(h["year"] == 5787 and h["month"] == 10 and h["day"] == 17, "17 Tevet 5787")
check("תשפ״ז" in h["full_he"] and "טבת" in h["full_he"], "hebrew letters")
check(h["full_ru"].lower().startswith("17 тевет"), "russian transliteration")

# --- holidays listing for a few years -------------------------------------
for hy in (5786, 5787, 5788):
    ev = c.year_events(hy)
    chag = [e for e in ev if e["kind"] == "chag"]
    print(f"\n{hy}: {len(ev)} events, {len(chag)} chag:",
          ", ".join(f"{e['date']}={e['key']}" for e in chag))
    check(len(ev) > 55, "enough events")

# specific known dates (Israel)
def keys_on(d):
    return {e["key"] for e in c.events_for_date(d)}

check("rosh_hashana" in keys_on(date(2026, 9, 12)), "RH 5787 = 12 Sep 2026")
check("yom_kippur" in keys_on(date(2026, 9, 21)), "YK 5787 = 21 Sep 2026")
check("sukkot" in keys_on(date(2026, 9, 26)), "Sukkot 5787 = 26 Sep 2026")
check("shmini_atzeret" in keys_on(date(2026, 10, 3)), "Shmini Atzeret 5787 = 3 Oct 2026")
check("chanukah" in keys_on(date(2026, 12, 5)), "Chanukah 5787 = 5 Dec 2026")
check("chanukah" in keys_on(date(2026, 12, 12)), "Chanukah day 8 = 12 Dec 2026")
check("asara_btevet" in keys_on(date(2026, 12, 20)), "Asara b'Tevet 5787 = 20 Dec 2026")
check("purim" in keys_on(date(2027, 3, 23)), "Purim 5787 = 23 Mar 2027")
check("pesach" in keys_on(date(2027, 4, 22)), "Pesach 5787 = 22 Apr 2027")
check("yom_hashoah" in keys_on(date(2027, 5, 4)), "Yom HaShoah 5787 = 4 May 2027")
check("yom_haatzmaut" in keys_on(date(2027, 5, 12)), "Yom HaAtzmaut 5787 = 12 May 2027 (5 Iyar Wed)")
check("shavuot" in keys_on(date(2027, 6, 11)), "Shavuot 5787 = 11 Jun 2027")
check("tisha_bav" in keys_on(date(2027, 8, 12)), "Tisha b'Av 5787 = 12 Aug 2027")
# 5786: Yom HaAtzmaut 2026: 5 Iyar = Wed 22 Apr 2026 -> 22 Apr
print("2026-04-22 keys:", keys_on(date(2026, 4, 22)))
check("yom_haatzmaut" in keys_on(date(2026, 4, 22)), "Yom HaAtzmaut 5786 = 22 Apr 2026")
# leap year check: 5787 and 5784 are leap (Adar I + Adar II), 5786 is not
check(c.is_leap(5787) and c.is_leap(5784) and not c.is_leap(5786), "leap years")
check(c.month_names(5784, 12)[0] == "אדר א׳", "Adar I name")
check("purim" in keys_on(date(2024, 3, 24)), "Purim 5784 (Adar II 14) = 24 Mar 2024")

# --- zmanim vs Hebcal (verified earlier) ---------------------------------
z = c.zmanim(date(2026, 12, 25), "jerusalem")
print("zmanim 2026-12-25 jerusalem:", z["candle"].strftime("%H:%M"), z["havdalah"].strftime("%H:%M"))
check(z["candle"].strftime("%H:%M") == "16:01", "candle 16:01")
check(z["havdalah"].strftime("%H:%M") == "17:21", "havdalah 17:21 (dusk 8.5)")

# --- month grid ------------------------------------------------------------
mg = c.month_grid(date(2026, 12, 27))
print("\nmonth grid:", mg["title_ru"], mg["month_he"], "len", mg["length"], "weeks", len(mg["weeks"]))
for w in mg["weeks"]:
    print("  " + " | ".join("--" if x is None else f"{x['day']:>2}{'*' if x['is_today'] else ' '}{'S' if x['is_shabbat'] else ' '}" for x in w))
check(mg["length"] == 29 and len(mg["weeks"]) in (5, 6), "Tevet 5787 has 29 days")
first_day = next(x for x in mg["weeks"][0] if x)
check(first_day["date"] == "2026-12-11", "1 Tevet = 11 Dec 2026")
check(all(x is None or x["weekday"] == i for w in mg["weeks"] for i, x in enumerate(w) if x is not None), "weekday align")

# month grid around leap year Adar I / Adar II
mg2 = c.month_grid(date(2027, 2, 20))  # Adar I 5787 (5787 is a leap year)
print("Feb 2027 grid:", mg2["title_ru"], mg2["month_he"])
check(mg2["month"] == 12 and mg2["month_he"] == "אדר א׳", "Adar I grid")
mg3 = c.month_grid(date(2027, 3, 23))  # Purim in Adar II
check(mg3["month"] == 13 and mg3["month_he"] == "אדר ב׳", "Adar II grid")

# --- state simulations ------------------------------------------------------
st = show_state("Friday noon (erev Shabbat)", datetime(2026, 12, 25, 12, 0, tzinfo=TZ))
check(st["phase"] == "weekday" and not st["active"], "weekday")
check(st["next"]["kind"] == "shabbat" and st["next"]["start_time"] == "16:01", "next shabbat 16:01")
check(st["shabbat"]["parasha"]["en"] == "Vayechi", "parasha Vayechi (16 Tevet 5787)")
check(st["candle_ts"] is not None and st["candle_time"] == "16:01", "today candle ts")

st = show_state("Friday 15:10 (remind window)", datetime(2026, 12, 25, 15, 10, tzinfo=TZ))
check(st["phase"] == "erev" and "Скоро Шаббат" in st["message_ru"], "erev reminder")

st = show_state("Friday 16:05 (Shabbat entered)", datetime(2026, 12, 25, 16, 5, tzinfo=TZ))
check(st["active"] and st["phase"] == "shabbat", "active shabbat")
check(st["title_he"] == "שַׁבָּת שָׁלוֹם", "shabbat title")
check(st["hebrew"]["full_he"].endswith("טבת תשפ״ז"), "hebrew date of Shabbat 16 Tevet")
check(st["havdalah_time"] == "17:22" and st["ends_time"] == "17:22", "havdalah")
check("Авдалы" in st["message_ru"], "message mentions havdalah")
check(st["next"] is None or st["next"]["start_ts"] > st["ends_ts"], "next after end")

st = show_state("Saturday 17:25 (after havdalah)", datetime(2026, 12, 26, 17, 25, tzinfo=TZ))
check(not st["active"] and st["phase"] == "weekday", "motzei shabbat")

st = show_state("Rosh Hashana eve 18:20 (after candle lighting)", datetime(2026, 9, 11, 18, 20, tzinfo=TZ))
check(st["active"] and st["kind"] == "yomtov" and st["title_ru"] == "Шана това!", "RH active")
check(st["ends_time"] == "19:24", "RH ends after 2nd day")
print("  RH period ends:", st["ends_time"], "days:", st["day_count"] if "day_count" in st else None)

st = show_state("Yom Kippur", datetime(2026, 9, 21, 10, 0, tzinfo=TZ))
check(st["active"] and st["kind"] == "yomtov" and st["title_ru"] == "Гмар хатима това!", "YK title")

st = show_state("Sukkot day 2 (Chol haMoed, Friday)", datetime(2026, 9, 27, 12, 0, tzinfo=TZ))
print("  (should be still active? no: Sukkot in Israel is 1 day, then Chol haMoed -> not yomtov)")

st = show_state("Second day Rosh Hashana (Sat)", datetime(2026, 9, 13, 12, 0, tzinfo=TZ))
check(st["active"] and st["kind"] == "yomtov", "2nd day RH is Shabbat+YomTov")

st = show_state("Purim (not yomtov)", datetime(2027, 3, 23, 12, 0, tzinfo=TZ))
check(not st["active"], "Purim is not yomtov (work allowed)")

st = show_state("Preview on Sunday", datetime(2026, 12, 27, 20, 0, tzinfo=TZ), preview={"active": True})
check(st["active"] and st["preview"], "preview active")

# --- upcoming events --------------------------------------------------------
up = c.upcoming_events(date(2026, 12, 27), days=90, limit=10)
print("\nupcoming from 2026-12-27:")
for e in up:
    print("  ", e["date"], e["days_until"], e["kind"], e["name_ru"])

# Find Hebrew date for Jerusalem candle times of all 5787 chag days
print("\nALL OK:", ok, "checks")
