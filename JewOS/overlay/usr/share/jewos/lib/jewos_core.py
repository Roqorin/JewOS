"""JewOS core library — Hebrew calendar, holidays, zmanim and Shabbat state.

Used by:
  * /usr/local/bin/jewos-hebrew   (JSON provider for the Plasma applet)
  * /usr/local/bin/jewos-sabbatd  (root daemon writing /run/jewos/state.json)
  * /usr/local/bin/jewos-sabbat   (CLI for switching Shabbat modes)
  * the Bibi companion and the Welcome app

Everything is offline: pyluach for Hebrew <-> Gregorian conversion, astral
for sunset / tzeit and a bundled parasha table for Israel.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime, time as dtime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths (overridable through environment for local testing on any OS)
# ---------------------------------------------------------------------------
CONFIG_PATH = Path(os.environ.get("JEWOS_SABBAT_CONF", "/etc/jewos/sabbat.conf"))
STATE_PATH = Path(os.environ.get("JEWOS_STATE_PATH", "/run/jewos/state.json"))
RUN_DIR = STATE_PATH.parent
SHABBAT_DIR = Path(os.environ.get("JEWOS_SHABBAT_DIR", "/usr/share/jewos/shabbat"))
PARASHOT_PATH = Path(os.environ.get("JEWOS_PARASHOT_PATH", "/usr/share/jewos/hebrew/parashot.json"))

DEFAULT_MODE = "kiosk"
VALID_MODES = ("off", "remind", "kiosk", "strict")
REMIND_WINDOW_MIN = 60

# ---------------------------------------------------------------------------
# Timezone
# ---------------------------------------------------------------------------
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Jerusalem")
except Exception:  # pragma: no cover - only if tzdata is missing
    TZ = timezone(timedelta(hours=2), "IST")

# ---------------------------------------------------------------------------
# Cities (Israel).  candle offset in minutes before sunset follows local
# custom / Hebcal defaults (Jerusalem 40, Haifa 30, others 20).
# ---------------------------------------------------------------------------
CITIES = {
    "jerusalem": {"ru": "Иерусалим", "he": "ירושלים", "en": "Jerusalem", "lat": 31.7683, "lon": 35.2137, "offset": 40},
    "telaviv": {"ru": "Тель-Авив", "he": "תל אביב", "en": "Tel Aviv", "lat": 32.0853, "lon": 34.7818, "offset": 20},
    "haifa": {"ru": "Хайфа", "he": "חיפה", "en": "Haifa", "lat": 32.7940, "lon": 34.9896, "offset": 30},
    "beersheba": {"ru": "Беэр-Шева", "he": "באר שבע", "en": "Beersheba", "lat": 31.2518, "lon": 34.7913, "offset": 20},
    "eilat": {"ru": "Эйлат", "he": "אילת", "en": "Eilat", "lat": 29.5577, "lon": 34.9519, "offset": 20},
    "safed": {"ru": "Цфат", "he": "צפת", "en": "Safed", "lat": 32.9646, "lon": 35.4960, "offset": 20},
}

HEBREW_MONTHS = {
    1: ("ניסן", "Нисан", "Nisan"),
    2: ("אייר", "Ияр", "Iyar"),
    3: ("סיון", "Сиван", "Sivan"),
    4: ("תמוז", "Таммуз", "Tammuz"),
    5: ("אב", "Ав", "Av"),
    6: ("אלול", "Элул", "Elul"),
    7: ("תשרי", "Тишрей", "Tishrei"),
    8: ("חשון", "Хешван", "Cheshvan"),
    9: ("כסלו", "Кислев", "Kislev"),
    10: ("טבת", "Тевет", "Tevet"),
    11: ("שבט", "Шват", "Shevat"),
    12: ("אדר", "Адар", "Adar"),
    13: ("אדר ב׳", "Адар II", "Adar II"),
}

RU_MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
                 "августа", "сентября", "октября", "ноября", "декабря"]
RU_WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
WEEKDAY_HE = ["יום ראשון", "יום שני", "יום שלישי", "יום רביעי", "יום חמישי", "יום שישי", "שבת"]

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
def default_config() -> dict:
    return {"mode": DEFAULT_MODE, "city": "jerusalem", "diaspora": False}


def load_config(path: Path | None = None) -> dict:
    cfg = default_config()
    p = Path(path or CONFIG_PATH)
    try:
        text = p.read_text(encoding="utf-8")
    except Exception:
        return cfg
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if "=" not in line:
            continue
        k, v = [s.strip() for s in line.split("=", 1)]
        v = v.split(";", 1)[0].strip()
        if section in (None, "sabbat", "jewos", "general"):
            if k == "mode" and v in VALID_MODES:
                cfg["mode"] = v
            elif k == "city" and v.lower() in CITIES:
                cfg["city"] = v.lower()
            elif k == "diaspora":
                cfg["diaspora"] = v.lower() in ("1", "true", "yes", "on")
    return cfg


def save_config(cfg: dict, path: Path | None = None) -> None:
    p = Path(path or CONFIG_PATH)
    body = (
        "# JewOS Shabbat & holiday mode configuration\n"
        "# mode: off | remind | kiosk | strict\n"
        "[sabbat]\n"
        f"mode = {cfg.get('mode', DEFAULT_MODE)}\n"
        f"city = {cfg.get('city', 'jerusalem')}\n"
        f"diaspora = {'true' if cfg.get('diaspora') else 'false'}\n"
    )
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")


# ---------------------------------------------------------------------------
# Timezone helpers
# ---------------------------------------------------------------------------
def now_local() -> datetime:
    return datetime.now(TZ)


def as_local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def fmt_time(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return as_local(dt).strftime("%H:%M")


def fmt_date_ru(d: date) -> str:
    return f"{d.day} {RU_MONTHS_GEN[d.month - 1]} {d.year}"


def fmt_ts(ts: float | None) -> str | None:
    if ts is None:
        return None
    return fmt_time(datetime.fromtimestamp(ts, TZ))


# ---------------------------------------------------------------------------
# Hebrew calendar basics (pyluach)
# ---------------------------------------------------------------------------
from pyluach.dates import GregorianDate, HebrewDate  # noqa: E402


def is_leap(hy: int) -> bool:
    return (7 * hy + 1) % 19 < 7


def months_in_year(hy: int) -> int:
    return 13 if is_leap(hy) else 12


def month_names(hy: int, m: int) -> tuple[str, str, str]:
    if m == 12 and is_leap(hy):
        return ("אדר א׳", "Адар I", "Adar I")
    return HEBREW_MONTHS[m]


def to_hebrew(d: date) -> HebrewDate:
    if isinstance(d, datetime):
        d = d.date()
    return GregorianDate.from_pydate(d).to_heb()


def _next_month(hy: int, m: int) -> tuple[int, int]:
    # Months are numbered Nisan=1 .. Elul=6, Tishrei=7 .. Adar=12 (+ Adar II=13).
    # After Elul comes Tishrei of the next year; after Adar (II) comes Nisan
    # of the *same* Hebrew year.
    if m == 6:
        return hy + 1, 7
    if m == 12:
        return (hy, 13) if is_leap(hy) else (hy, 1)
    if m == 13:
        return hy, 1
    return hy, m + 1


def month_length(hy: int, m: int) -> int:
    g1 = HebrewDate(hy, m, 1).to_greg().to_pydate()
    ny, nm = _next_month(hy, m)
    g2 = HebrewDate(ny, nm, 1).to_greg().to_pydate()
    return (g2 - g1).days


def h2g(hy: int, m: int, d: int) -> date | None:
    """Hebrew date -> Gregorian date, validating the day against month length."""
    if not (1 <= m <= months_in_year(hy)):
        return None
    if not (1 <= d <= month_length(hy, m)):
        return None
    try:
        return HebrewDate(hy, m, d).to_greg().to_pydate()
    except ValueError:
        return None


def hebrew_info(d: date | None = None, diaspora: bool = False) -> dict:
    if d is None:
        d = now_local().date()
    if isinstance(d, datetime):
        d = d.date()
    h = to_hebrew(d)
    mh, mr, me = month_names(h.year, h.month)
    try:
        day_he = h.hebrew_day()
        year_he = h.hebrew_year()
    except Exception:
        parts = h.hebrew_date_string().split()
        day_he, year_he = parts[0], parts[-1]
    full_he = f"{day_he} {mh} {year_he}"
    suffix = " г."
    return {
        "year": h.year,
        "month": h.month,
        "day": h.day,
        "month_he": mh,
        "month_ru": mr,
        "month_en": me,
        "day_he": day_he,
        "year_he": year_he,
        "full_he": full_he,
        "full_ru": f"{h.day} {mr[0].lower() + mr[1:]} {h.year}{suffix}",
        "full_translit": f"{h.day} {mr.lower()} {h.year}",
        "leap": is_leap(h.year),
    }


# ---------------------------------------------------------------------------
# Holidays (Israel)
# ---------------------------------------------------------------------------
def _ev(d: date | None, key: str, ru: str, he: str, kind: str, yomtov: bool = False, major: bool = False) -> dict | None:
    if d is None:
        return None
    return {"date": d.isoformat(), "key": key, "name_ru": ru, "name_he": he, "kind": kind,
            "yomtov": yomtov, "major": major}


@lru_cache(maxsize=32)
def _year_events_cached(hy: int) -> tuple:
    ev: list[dict] = []

    def add(g: date | None, key: str, ru: str, he: str, kind: str, yomtov: bool = False, major: bool = False):
        e = _ev(g, key, ru, he, kind, yomtov, major)
        if e:
            ev.append(e)

    def wd(hyy: int, m: int, d: int) -> int:  # 1=Sun .. 7=Sat
        g = h2g(hyy, m, d)
        return (g.weekday() + 1) % 7 + 1 if g else 0

    # ---- Tishrei -----------------------------------------------------------
    add(h2g(hy, 6, 29), "erev_rosh_hashana", "Эрев Рош ха-Шана", "ערב ראש השנה", "erev")
    add(h2g(hy, 7, 1), "rosh_hashana", "Рош ха-Шана", "ראש השנה", "chag", True, True)
    add(h2g(hy, 7, 2), "rosh_hashana_2", "Рош ха-Шана II", "ראש השנה — יום ב׳", "chag", True)
    tzom = 3 if wd(hy, 7, 3) != 7 else 4
    add(h2g(hy, 7, tzom), "tzom_gedaliah", "Пост Гедальи", "צום גדליה", "fast")
    add(h2g(hy, 7, 9), "erev_yom_kippur", "Эрев Йом Кипур", "ערב יום כיפור", "erev")
    add(h2g(hy, 7, 10), "yom_kippur", "Йом Кипур", "יום כיפור", "chag", True, True)
    add(h2g(hy, 7, 14), "erev_sukkot", "Эрев Суккот", "ערב סוכות", "erev")
    add(h2g(hy, 7, 15), "sukkot", "Суккот", "סוכות", "chag", True, True)
    for dd in range(16, 22):
        ru = "Суккот (Холь ха-Моэд)" if dd < 21 else "Хошана Раба"
        he = "חול המועד סוכות" if dd < 21 else "הושענא רבה"
        add(h2g(hy, 7, dd), "sukkot_chm" if dd < 21 else "hoshanah_raba", ru, he, "moed")
    add(h2g(hy, 7, 22), "shmini_atzeret", "Шмини Ацерет · Симхат Тора", "שמיני עצרת · שמחת תורה", "chag", True, True)

    # ---- Chanukah (8 days from 25 Kislev) -----------------------------------
    start = h2g(hy, 9, 25)
    if start:
        for i in range(8):
            g = start + timedelta(days=i)
            ru = "Ханука" if i == 0 else f"Ханука · день {i + 1} из 8"
            add(g, "chanukah", ru, "חנוכה", "minor", major=(i == 0))

    # ---- Tevet / Shevat ------------------------------------------------------
    add(h2g(hy, 10, 10), "asara_btevet", "Пост 10 Тевета", "עשרה בטבת", "fast")
    add(h2g(hy, 11, 15), "tu_bishvat", "Ту би-Шват", "ט״ו בשבט", "minor")

    # ---- Adar / Purim --------------------------------------------------------
    leap = is_leap(hy)
    adar = 13 if leap else 12
    if leap:
        add(h2g(hy, 12, 14), "purim_katan", "Пурим Катан", "פורים קטן", "minor")
    esther_day = 13
    g13 = h2g(hy, adar, 13)
    if g13 and wd(hy, adar, 13) == 7:
        esther_day = 11  # fast moved earlier when 13 Adar is Shabbat
    add(h2g(hy, adar, esther_day), "taanit_esther", "Пост Эстер", "תענית אסתר", "fast")
    add(h2g(hy, adar, 14), "purim", "Пурим", "פורים", "minor", major=True)
    add(h2g(hy, adar, 15), "shushan_purim", "Шушан Пурим", "שושן פורים", "minor")

    # ---- Nisan / Pesach ------------------------------------------------------
    add(h2g(hy, 1, 14), "erev_pesach", "Эрев Песах", "ערב פסח", "erev")
    add(h2g(hy, 1, 15), "pesach", "Песах", "פסח", "chag", True, True)
    for dd in range(16, 21):
        add(h2g(hy, 1, dd), "pesach_chm", "Песах (Холь ха-Моэд)", "חול המועד פסח", "moed")
    add(h2g(hy, 1, 21), "pesach_7", "Песах VII (Швии шель Песах)", "שביעי של פסח", "chag", True, True)

    # ---- Yom HaShoah ---------------------------------------------------------
    shoah_day = 27
    if wd(hy, 1, 27) == 6:  # Friday -> Thursday
        shoah_day = 26
    add(h2g(hy, 1, shoah_day), "yom_hashoah", "Йом ха-Шоа (День Катастрофы)", "יום השואה", "modern")

    # ---- Yom HaZikaron / Yom HaAtzmaut (5 Iyar with postponement rules) -----
    w5 = wd(hy, 2, 5)
    if w5 == 6:      # Friday -> Thursday 4 Iyar
        zik, atz = 3, 4
    elif w5 == 7:    # Saturday -> Thursday 3 Iyar
        zik, atz = 2, 3
    elif w5 == 2:    # Monday -> Tuesday 6 Iyar
        zik, atz = 5, 6
    else:
        zik, atz = 4, 5
    add(h2g(hy, 2, zik), "yom_hazikaron", "Йом ха-Зикарон (День памяти павших)", "יום הזיכרון", "modern")
    add(h2g(hy, 2, atz), "yom_haatzmaut", "Йом ха-Ацмаут (День независимости)", "יום העצמאות", "modern", major=True)
    add(h2g(hy, 2, 18), "lag_baomer", "Лаг ба-Омер", "ל״ג בעומר", "minor")
    add(h2g(hy, 2, 28), "yom_yerushalayim", "Йом Ерушалаим (День Иерусалима)", "יום ירושלים", "modern")

    # ---- Sivan / Shavuot -----------------------------------------------------
    add(h2g(hy, 3, 5), "erev_shavuot", "Эрев Шавуот", "ערב שבועות", "erev")
    add(h2g(hy, 3, 6), "shavuot", "Шавуот", "שבועות", "chag", True, True)

    # ---- Summer fasts --------------------------------------------------------
    tammuz = 17 if wd(hy, 4, 17) != 7 else 18
    add(h2g(hy, 4, tammuz), "tzom_tammuz", "Пост 17 Таммуза", "צום י״ז בתמוז", "fast")
    av9 = 9 if wd(hy, 5, 9) != 7 else 10
    add(h2g(hy, 5, av9), "tisha_bav", "Тиша бе-Ав", "תשעה באב", "fast", major=True)
    add(h2g(hy, 5, 15), "tu_bav", "Ту бе-Ав", "ט״ו באב", "minor")

    # ---- Rosh Chodesh --------------------------------------------------------
    # Rosh Chodesh is the 1st of every month; when the previous month has 30
    # days, the 30th is also Rosh Chodesh.  (Adar and Elul always have 29 days,
    # so Nisan and Tishrei are always one-day Rosh Chodesh.)
    for m in range(1, months_in_year(hy) + 1):
        mh, mr, _ = month_names(hy, m)
        g1 = h2g(hy, m, 1)
        add(g1, "rosh_chodesh", f"Рош Ходеш · {mr}", f"ראש חודש {mh}", "rosh_chodesh")
        g_prev30 = None
        if m > 1:
            g_prev30 = h2g(hy, m - 1, 30)
            pmh, pmr, _ = month_names(hy, m - 1)
        if g_prev30 and g1 and (g1 - g_prev30).days == 1:
            add(g_prev30, "rosh_chodesh", f"Рош Ходеш · {pmr}", f"ראש חודש {pmh}", "rosh_chodesh")

    ev = [e for e in ev if e]
    ev.sort(key=lambda e: (e["date"], 0 if e["kind"] == "rosh_chodesh" else 1))
    return tuple(ev)


def year_events(hy: int) -> list[dict]:
    return list(_year_events_cached(hy))


def events_for_date(d: date | datetime) -> list[dict]:
    if isinstance(d, datetime):
        d = d.date()
    iso = d.isoformat()
    hy = to_hebrew(d).year
    out = []
    for y in (hy - 1, hy, hy + 1):
        for e in year_events(y):
            if e["date"] == iso:
                out.append(e)
    # de-dup by (key, date)
    seen = set()
    uniq = []
    for e in out:
        k = (e["key"], e["date"])
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    # order: chag, fast, minor, modern, moed, erev, rosh_chodesh ... (rosh_chodesh last)
    order = {"chag": 0, "fast": 1, "minor": 2, "modern": 3, "moed": 4, "erev": 5, "rosh_chodesh": 6}
    uniq.sort(key=lambda e: (order.get(e["kind"], 9), e["name_ru"]))
    return uniq


def events_in_range(start: date, end: date) -> list[dict]:
    out, seen = [], set()
    hy0 = to_hebrew(start).year
    hy1 = to_hebrew(end).year
    for y in range(hy0 - 1, hy1 + 2):
        for e in year_events(y):
            if start.isoformat() <= e["date"] <= end.isoformat():
                k = (e["key"], e["date"])
                if k not in seen:
                    seen.add(k)
                    out.append(e)
    out.sort(key=lambda e: (e["date"], {"chag": 0, "fast": 1, "minor": 2, "modern": 3, "moed": 4, "erev": 5, "rosh_chodesh": 6}.get(e["kind"], 9)))
    return out


def upcoming_events(start: date, days: int = 60, include_minor_kinds=("chag", "fast", "minor", "modern"), limit: int = 8) -> list[dict]:
    end = start + timedelta(days=days)
    today_iso = start.isoformat()
    out = []
    for e in events_in_range(start, end):
        if e["kind"] not in include_minor_kinds:
            continue
        if e["date"] < today_iso:
            continue
        if e["key"] == "chanukah" and e["date"] != start.isoformat() and any(x["key"] == "chanukah" for x in out):
            continue  # only first Chanukah day in the list
        d = date.fromisoformat(e["date"])
        item = dict(e)
        item["days_until"] = (d - start).days
        item["date_ru"] = fmt_date_ru(d)
        out.append(item)
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# Parasha (bundled offline table for Israel)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _parashot() -> dict:
    try:
        data = json.loads(PARASHOT_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def parasha_for(d: date | datetime) -> dict | None:
    if isinstance(d, datetime):
        d = d.date()
    p = _parashot().get(d.isoformat())
    if not p:
        return None
    return {"date": d.isoformat(), **p}


def shabbat_date_for(d: date) -> date:
    """Saturday of the current week: today if Saturday, else the upcoming one."""
    # Monday=0 .. Saturday=5, Sunday=6
    ahead = (5 - d.weekday()) % 7
    return d + timedelta(days=ahead)


# ---------------------------------------------------------------------------
# Zmanim (astral, sea level)
# ---------------------------------------------------------------------------
def zmanim(d: date, city_key: str = "jerusalem") -> dict:
    from astral import Observer
    from astral.sun import dusk, sunrise, sunset
    c = CITIES.get(city_key, CITIES["jerusalem"])
    obs = Observer(latitude=c["lat"], longitude=c["lon"], elevation=0)
    ss = sunset(obs, d, TZ)
    sr = sunrise(obs, d, TZ)
    tz85 = dusk(obs, d, depression=8.5, tzinfo=TZ)
    candle = ss - timedelta(minutes=c["offset"])
    return {
        "sunrise": sr,
        "sunset": ss,
        "dusk85": tz85,
        "candle": candle,
        "havdalah": tz85,
    }


# ---------------------------------------------------------------------------
# Shabbat / Yom Tov periods
# ---------------------------------------------------------------------------
def _day_is_off(d: date, ev_map: dict[str, list[dict]]) -> bool:
    if d.weekday() == 5:  # Saturday
        return True
    return any(e["yomtov"] for e in ev_map.get(d.isoformat(), []))


def compute_periods(start: date, days: int = 45, city: str = "jerusalem") -> list[dict]:
    """All contiguous Shabbat / Yom Tov periods intersecting [start, start+days].

    A period starts at candle lighting (sunset - offset) of the evening before
    the first 'off' day and ends at tzeit (dusk 8.5 deg) of the last off day.
    """
    end_date = start + timedelta(days=days)
    ev_map: dict[str, list[dict]] = {}
    for e in events_in_range(start - timedelta(days=2), end_date + timedelta(days=2)):
        ev_map.setdefault(e["date"], []).append(e)

    def off(d: date) -> bool:
        return _day_is_off(d, ev_map)

    periods: list[dict] = []
    d = start - timedelta(days=2)
    seen_start: set[float] = set()
    while d <= end_date:
        nxt = d + timedelta(days=1)
        if off(nxt) and not off(d):
            # evening d begins a period
            z = zmanim(d, city)
            start_dt = z["candle"]
            off_days = [nxt]
            j = nxt
            while off(j + timedelta(days=1)):
                j = j + timedelta(days=1)
                off_days.append(j)
            last = off_days[-1]
            end_dt = zmanim(last, city)["havdalah"]
            if start_dt.timestamp() not in seen_start:
                seen_start.add(start_dt.timestamp())
                yomtov_events = []
                for od in off_days:
                    yomtov_events += [e for e in ev_map.get(od.isoformat(), []) if e["yomtov"]]
                kind = "yomtov" if yomtov_events else "shabbat"
                shabbat_days = [od for od in off_days if od.weekday() == 5]
                parasha = parasha_for(shabbat_days[0]) if shabbat_days else None
                periods.append({
                    "start": start_dt,
                    "end": end_dt,
                    "kind": kind,
                    "holiday": yomtov_events[0] if yomtov_events else None,
                    "holidays": yomtov_events,
                    "days": [od.isoformat() for od in off_days],
                    "shabbat_date": shabbat_days[0].isoformat() if shabbat_days else None,
                    "parasha": parasha,
                    "city": city,
                })
        d = nxt
    periods.sort(key=lambda p: p["start"])
    return periods


def _period_public(p: dict) -> dict:
    return {
        "kind": p["kind"],
        "start_ts": p["start"].timestamp(),
        "end_ts": p["end"].timestamp(),
        "start_iso": p["start"].isoformat(),
        "end_iso": p["end"].isoformat(),
        "start_time": fmt_time(p["start"]),
        "end_time": fmt_time(p["end"]),
        "holiday": p["holiday"],
        "holidays": p["holidays"],
        "days": p["days"],
        "shabbat_date": p["shabbat_date"],
        "parasha": p["parasha"],
    }


def _human_delta(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m = rem // 60
    if h and m:
        return f"{h} ч {m} мин"
    if h:
        return f"{h} ч"
    return f"{m} мин"


def build_state(now: datetime | None = None, cfg: dict | None = None, preview: dict | None = None) -> dict:
    """Build the complete Shabbat state document (also consumed by the kiosk page)."""
    cfg = cfg or load_config()
    now = as_local(now or now_local())
    city_key = cfg.get("city", "jerusalem")
    city = CITIES.get(city_key, CITIES["jerusalem"])
    today = now.date()
    periods = compute_periods(today - timedelta(days=2), days=45, city=city_key)
    cur = next((p for p in periods if p["start"] <= now < p["end"]), None)
    nxt = next((p for p in periods if p["start"] > now), None)

    mode = cfg.get("mode", DEFAULT_MODE)
    disp_start = cur["start"] if cur is not None else None
    disp_end = cur["end"] if cur is not None else None
    if preview and preview.get("active"):
        # preview: simulate the current (or next) Shabbat / Yom Tov period.
        # The countdown uses a short synthetic window, while the candle
        # lighting / havdalah times shown on screen are the real ones.
        base = cur or nxt
        if base is None:
            base_p = {"kind": "shabbat", "start": now + timedelta(minutes=4), "end": now + timedelta(minutes=12),
                      "holiday": None, "holidays": [], "days": [today.isoformat()],
                      "shabbat_date": shabbat_date_for(today).isoformat(),
                      "parasha": parasha_for(shabbat_date_for(today)), "city": city_key}
        else:
            base_p = base
        disp_start, disp_end = base_p["start"], base_p["end"]
        cur = {
            "kind": base_p["kind"], "start": now - timedelta(minutes=1), "end": now + timedelta(minutes=10),
            "holiday": base_p.get("holiday"), "holidays": base_p.get("holidays", []),
            "days": base_p.get("days", []), "shabbat_date": base_p.get("shabbat_date"),
            "parasha": base_p.get("parasha"), "city": city_key,
        }
        nxt = next((p for p in periods if p["start"] > now), None)

    active = cur is not None
    if active:
        period_day = today
        if cur.get("shabbat_date"):
            # show the Hebrew date of the Shabbat / Yom Tov day itself
            if cur["kind"] == "shabbat" and cur["shabbat_date"]:
                period_day = date.fromisoformat(cur["shabbat_date"])
            elif cur.get("days"):
                period_day = date.fromisoformat(cur["days"][0])
        hinfo = hebrew_info(period_day)
        parasha = cur.get("parasha")
        holiday = cur.get("holiday")
        if cur["kind"] == "yomtov":
            title_he, title_ru = "חַג שָׂמֵחַ", "Хаг самеах!"
            if holiday and holiday.get("key") == "yom_kippur":
                title_he, title_ru = "גְּמַר חֲתִימָה טוֹבָה", "Гмар хатима това!"
            elif holiday and holiday.get("key") in ("rosh_hashana", "rosh_hashana_2"):
                title_he, title_ru = "שָׁנָה טוֹבָה!", "Шана това!"
            elif holiday and holiday.get("key") == "shmini_atzeret":
                title_he, title_ru = "שִׂמְחַת תּוֹרָה שָׂמֵחַ", "Симхат Тора самеах!"
        else:
            title_he, title_ru = "שַׁבָּת שָׁלוֹם", "Шаббат шалом!"
        phase = "shabbat" if cur["kind"] == "shabbat" else "yomtov"
        state = {
            "phase": phase, "active": True, "kind": cur["kind"],
            "title_he": title_he, "title_ru": title_ru,
            "holiday": holiday, "holidays": cur.get("holidays", []),
            "hebrew": hinfo, "parasha": parasha,
            "started_ts": cur["start"].timestamp(), "ends_ts": cur["end"].timestamp(),
            "candle_ts": disp_start.timestamp(), "candle_time": fmt_time(disp_start),
            "candle_iso": disp_start.isoformat(),
            "havdalah_ts": disp_end.timestamp(), "havdalah_time": fmt_time(disp_end),
            "havdalah_iso": disp_end.isoformat(),
            "ends_time": fmt_time(cur["end"]), "ends_display_time": fmt_time(disp_end),
            "message_ru": (f"Действует режим Шаббата · до Авдалы {_human_delta((cur['end'] - now).total_seconds())}"
                           if phase == "shabbat" else
                           f"Действует режим Йом Това · до Авдалы {_human_delta((cur['end'] - now).total_seconds())}"),
        }
    else:
        hinfo = hebrew_info(today)
        parasha = parasha_for(shabbat_date_for(today))
        phase = "weekday"
        candle_ts = None
        havdalah_ts = None
        msg = "Обычный день"
        if nxt is not None:
            until = nxt["start"] - now
            if until <= timedelta(minutes=REMIND_WINDOW_MIN):
                phase = "erev"
                label = "Йом Тов" if nxt["kind"] == "yomtov" else "Шаббат"
                msg = f"Скоро {label} · зажигание свечей в {fmt_time(nxt['start'])}"
            else:
                days_until = (nxt["start"].date() - today).days
                if nxt["kind"] == "yomtov" and nxt.get("holiday"):
                    msg = f"Йом Тов «{nxt['holiday']['name_ru']}» начнётся {fmt_date_ru(nxt['start'].date())} в {fmt_time(nxt['start'])}"
                else:
                    when = "сегодня" if days_until == 0 else ("завтра" if days_until == 1 else fmt_date_ru(nxt["start"].date()))
                    msg = f"Шаббат начнётся {when} в {fmt_time(nxt['start'])}"
            # today's candle lighting (evening start)
            if nxt["start"].date() == today:
                candle_ts = nxt["start"].timestamp()
        if cur is not None and cur["end"].date() == today:
            havdalah_ts = cur["end"].timestamp()
        elif nxt is not None and nxt["start"].date() == today:
            havdalah_ts = nxt["end"].timestamp()
        state = {
            "phase": phase, "active": False, "kind": "none",
            "title_he": "בְּרוּכִים הַבָּאִים", "title_ru": "Добро пожаловать!",
            "holiday": None, "holidays": [],
            "hebrew": hinfo, "parasha": parasha,
            "started_ts": None, "ends_ts": None,
            "candle_ts": candle_ts, "candle_time": fmt_ts(candle_ts),
            "havdalah_ts": havdalah_ts, "havdalah_time": fmt_ts(havdalah_ts),
            "ends_time": fmt_ts(havdalah_ts),
            "message_ru": msg,
        }

    next_public = None
    if nxt is not None:
        next_public = _period_public(nxt)
        next_public["days_until"] = (nxt["start"].date() - today).days
        next_public["start_date_ru"] = fmt_date_ru(nxt["start"].date())
        next_public["start_in_sec"] = max(0.0, (nxt["start"] - now).total_seconds())

    state.update({
        "ok": True,
        "version": 1,
        "mode": mode,
        "city": {"key": city_key, "ru": city["ru"], "he": city["he"]},
        "date": today.isoformat(),
        "date_ru": fmt_date_ru(today),
        "weekday_ru": RU_WEEKDAYS[today.weekday()],
        "now": now.isoformat(),
        "now_ts": now.timestamp(),
        "updated_at": now.isoformat(),
        "preview": bool(preview and preview.get("active")),
        "network_blocked": False,
        "next": next_public,
        "holidays_today": events_for_date(today),
        "shabbat": shabbat_summary(today, city_key),
        "remind_window_min": REMIND_WINDOW_MIN,
    })
    return state


def shabbat_summary(d: date, city_key: str = "jerusalem") -> dict:
    """Times of the Shabbat of the current week (upcoming Saturday)."""
    sd = shabbat_date_for(d)
    z = zmanim(sd, city_key)
    zf = zmanim(sd - timedelta(days=1), city_key)
    return {
        "date": sd.isoformat(),
        "parasha": parasha_for(sd),
        "candle_dt": zf["candle"],
        "havdalah_dt": z["havdalah"],
        "candle_time": fmt_time(zf["candle"]),
        "havdalah_time": fmt_time(z["havdalah"]),
        "candle_iso": zf["candle"].isoformat(),
        "havdalah_iso": z["havdalah"].isoformat(),
    }


# ---------------------------------------------------------------------------
# Hebrew month grid for the calendar applet
# ---------------------------------------------------------------------------
def month_grid(d: date | None = None, city: str = "jerusalem") -> dict:
    if d is None:
        d = now_local().date()
    h = to_hebrew(d)
    hy, hm = h.year, h.month
    length = month_length(hy, hm)
    first = HebrewDate(hy, hm, 1).to_greg().to_pydate()
    # week starts on Sunday
    start_offset = (first.weekday() + 1) % 7  # Mon=0 -> Sun=6 => 6-? : Sunday -> 0
    cells: list[dict | None] = [None] * start_offset
    evs = events_in_range(first, first + timedelta(days=length - 1))
    by_date: dict[str, list[dict]] = {}
    for e in evs:
        by_date.setdefault(e["date"], []).append(e)
    for day in range(1, length + 1):
        g = HebrewDate(hy, hm, day).to_greg().to_pydate()
        day_evs = by_date.get(g.isoformat(), [])
        has_rc = any(e["kind"] == "rosh_chodesh" for e in day_evs)
        cand = [e for e in day_evs if e["kind"] in ("chag", "fast", "minor", "modern")]
        cells.append({
            "day": day,
            "date": g.isoformat(),
            "weekday": (g.weekday() + 1) % 7,  # 0=Sunday .. 6=Saturday
            "is_today": g == d,
            "is_shabbat": g.weekday() == 5,
            "rosh_chodesh": has_rc,
            "holidays": [{"key": e["key"], "name_ru": e["name_ru"], "name_he": e["name_he"], "kind": e["kind"], "yomtov": e["yomtov"]} for e in cand],
            "festival": next((e for e in cand if e["major"]), None)["key"] if any(e["major"] for e in cand) else None,
        })
    while len(cells) % 7 != 0:
        cells.append(None)
    weeks = [cells[i:i + 7] for i in range(0, len(cells), 7)]
    mh, mr, me = month_names(hy, hm)
    return {
        "year": hy, "month": hm, "month_he": mh, "month_ru": mr, "month_en": me,
        "year_he": h.hebrew_year() if hasattr(h, "hebrew_year") else "",
        "title_he": f"{mh} {h.hebrew_year()}",
        "title_ru": f"{mr} {hy}",
        "length": length,
        "weeks": weeks,
        "weekday_headers_he": ["א׳", "ב׳", "ג׳", "ד׳", "ה׳", "ו׳", "ש׳"],
        "weekday_headers_ru": ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"],
        "today": h.__dict__ if hasattr(h, "__dict__") else None,
        "today_day": h.day,
    }


# ---------------------------------------------------------------------------
# State file helpers (daemon writes, user apps read)
# ---------------------------------------------------------------------------
def _atomic_write(path: Path, text: str, mode: int = 0o644) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        try:
            os.chmod(tmp, mode)
        except Exception:
            pass
        os.replace(tmp, path)
    except Exception as e:  # pragma: no cover
        print(f"jewos: cannot write {path}: {e}")


def write_state(state: dict, write_js: bool = True) -> None:
    state = dict(state)
    state["updated_at"] = now_local().isoformat()
    payload = json.dumps(state, ensure_ascii=False, indent=1)
    _atomic_write(STATE_PATH, payload, 0o644)
    if write_js:
        js = "window.JEWOS_STATE = " + json.dumps(state, ensure_ascii=False) + ";\n"
        _atomic_write(SHABBAT_DIR / "state.js", js, 0o644)


def read_state() -> dict | None:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def read_preview() -> dict | None:
    try:
        return json.loads((RUN_DIR / "preview.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def write_preview(data: dict | None) -> None:
    p = RUN_DIR / "preview.json"
    if data is None:
        try:
            p.unlink()
        except Exception:
            pass
        return
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    _atomic_write(p, json.dumps(data, ensure_ascii=False), 0o644)
