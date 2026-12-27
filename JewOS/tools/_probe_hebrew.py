import json, os, subprocess, sys
env = dict(os.environ)
env["PYTHONIOENCODING"] = "utf-8"
env["PYTHONPATH"] = os.path.join(os.getcwd(), "overlay", "usr", "share", "jewos", "lib")
for off in (0, 1, -1, -2, 2):
    r = subprocess.run([sys.executable, "overlay/usr/local/bin/jewos-hebrew", "--month-offset", str(off)], capture_output=True, env=env)
    p = json.loads(r.stdout.decode("utf-8"))
    m = p["month"]
    cells = [c for w in m["weeks"] for c in w]
    nonnull = [c for c in cells if c]
    today = [c for c in nonnull if c.get("is_today")]
    print(f"off={off} {m['title_ru']} / {m['title_he']} / {m['month_he']} {m['year']} len={len(m['weeks'])} cells={len(cells)} nn={len(nonnull)} first={nonnull[0]['date']} last={nonnull[-1]['date']} today={len(today)}")
    if off == 0:
        print(" keys cell:", sorted(nonnull[0].keys()))
        print(" cell0:", json.dumps(nonnull[0], ensure_ascii=False))
        hol = [c for c in nonnull if c.get("holidays") or c.get("rosh_chodesh")]
        for c in hol[:4]:
            print("  hol:", c["date"], c.get("rosh_chodesh"), [(h["kind"], h["name_ru"]) for h in c.get("holidays", [])])
        print(" state:", json.dumps(p["state"], ensure_ascii=False))
        print(" shabbat:", json.dumps(p["shabbat"], ensure_ascii=False))
        print(" hebrew:", json.dumps(p["hebrew"], ensure_ascii=False))
        print(" upcoming0:", json.dumps(p["upcoming"][0], ensure_ascii=False))
        print(" holidays_today:", json.dumps(p["holidays_today"], ensure_ascii=False))
