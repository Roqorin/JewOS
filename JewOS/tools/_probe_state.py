import json, os, sys
from datetime import datetime
os.environ["JEWOS_PARASHOT_PATH"] = os.path.join(os.getcwd(), "overlay", "usr", "share", "jewos", "hebrew", "parashot.json")
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.path.insert(0, os.path.join(os.getcwd(), "overlay", "usr", "share", "jewos", "lib"))
import jewos_core as core

out = open(r"E:\JewOS-build\_probe_state.txt", "w", encoding="utf-8")
cfg = {"mode": "kiosk", "city": "jerusalem"}
for iso in ["2027-01-01T15:00:00", "2027-01-01T16:30:00", "2027-01-02T10:00:00", "2027-01-02T17:00:00",
            "2027-01-02T18:00:00", "2027-01-23T10:00:00", "2027-04-22T10:00:00", "2027-04-24T10:00:00",
            "2027-03-23T10:00:00", "2027-10-02T10:00:00", "2027-06-15T10:00:00"]:
    now = core.as_local(datetime.fromisoformat(iso))
    s = core.build_state(now=now, cfg=cfg)
    keys = ["date", "phase", "active", "kind", "title_ru", "title_he", "candle_time", "havdalah_time", "message_ru"]
    d = {k: s.get(k) for k in keys}
    d["hebrew"] = s["hebrew"]["full_ru"]
    d["holiday"] = (s.get("holiday") or {}).get("name_ru") if s.get("holiday") else None
    d["holidays"] = [h["name_ru"] for h in s.get("holidays", [])]
    d["holidays_today"] = [(h["kind"], h["name_ru"]) for h in s.get("holidays_today", [])]
    d["parasha"] = (s.get("parasha") or {}).get("ru") if s.get("parasha") else None
    d["next"] = {k: s["next"].get(k) for k in ("kind", "start_time", "end_time", "days_until")} if s.get("next") else None
    print(iso, json.dumps(d, ensure_ascii=False), file=out)
    if s.get("active"):
        print("   active extra:", {k: s[k] for k in ("started_ts", "ends_ts", "candle_ts", "havdalah_ts")}, file=out)
out.close()
