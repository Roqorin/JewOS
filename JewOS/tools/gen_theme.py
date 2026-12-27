#!/usr/bin/env python3
"""Generate JewOS colour schemes, look-and-feel previews and kiosk backdrop
from the Debian Breeze base schemes + our procedural master wallpapers.

Run:  python tools/gen_theme.py
"""
from __future__ import annotations

import configparser
import io
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OVL = ROOT / "overlay"
BREEZE = Path(os.environ.get("JEWOS_BREEZE_DIR", r"E:\JewOS-build\probe\root\usr\share\color-schemes"))
MASTER = ROOT / "assets" / "master"
PREV = ROOT / "assets" / "preview"


def rgb(s: str) -> tuple[int, int, int]:
    return tuple(int(x) for x in s.split(","))


def s_rgb(c) -> str:
    return f"{c[0]},{c[1]},{c[2]}"


def is_dark(c) -> bool:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] < 128


# ---------------------------------------------------------------------------
# Palettes
# ---------------------------------------------------------------------------
NIGHT = {
    "focus": (61, 160, 255),
    "hover": (245, 215, 122),
    "disabled": (44, 58, 90),
    "inactive_color": (64, 84, 120),
    "window": ((8, 20, 46), (14, 31, 68)),
    "view": ((5, 13, 32), (12, 27, 60)),
    "button": ((18, 40, 86), (26, 56, 116)),
    "tooltip": ((12, 28, 62), (20, 42, 90)),
    "header": ((11, 26, 58), (18, 38, 82)),
    "comp": ((9, 23, 52), (20, 48, 104)),
    "selection": ((30, 107, 255), (20, 74, 190)),
    "fg": {
        "ForegroundNormal": (240, 246, 255),
        "ForegroundInactive": (148, 170, 208),
        "ForegroundActive": (122, 186, 255),
        "ForegroundLink": (122, 186, 255),
        "ForegroundVisited": (197, 170, 255),
        "ForegroundNegative": (255, 107, 122),
        "ForegroundNeutral": (245, 190, 95),
        "ForegroundPositive": (94, 214, 150),
    },
    "sel_fg": {
        "ForegroundNormal": (255, 255, 255),
        "ForegroundInactive": (200, 216, 245),
        "ForegroundActive": (255, 255, 255),
        "ForegroundLink": (255, 224, 130),
        "ForegroundVisited": (240, 220, 255),
        "ForegroundNegative": (255, 170, 176),
        "ForegroundNeutral": (255, 224, 150),
        "ForegroundPositive": (180, 245, 205),
    },
    "comp_fg": {
        "ForegroundNormal": (240, 246, 255),
        "ForegroundInactive": (158, 180, 220),
        "ForegroundActive": (122, 186, 255),
        "ForegroundLink": (122, 186, 255),
        "ForegroundVisited": (197, 170, 255),
        "ForegroundNegative": (255, 107, 122),
        "ForegroundNeutral": (245, 190, 95),
        "ForegroundPositive": (94, 214, 150),
    },
    "wm": {
        "activeBackground": (12, 32, 74),
        "activeBlend": (240, 246, 255),
        "activeForeground": (244, 248, 255),
        "inactiveBackground": (7, 18, 42),
        "inactiveBlend": (148, 170, 208),
        "inactiveForeground": (148, 170, 208),
    },
}

LIGHT = {
    "focus": (0, 56, 184),
    "hover": (30, 107, 255),
    "disabled": (162, 174, 196),
    "inactive_color": (120, 132, 154),
    "window": ((242, 247, 255), (226, 237, 253)),
    "view": ((255, 255, 255), (237, 244, 255)),
    "button": ((250, 252, 255), (208, 226, 252)),
    "tooltip": ((255, 255, 255), (237, 244, 255)),
    "header": ((226, 237, 255), (212, 226, 250)),
    "comp": ((10, 26, 60), (20, 44, 92)),
    "selection": ((0, 56, 184), (22, 82, 210)),
    "fg": {
        "ForegroundNormal": (14, 26, 48),
        "ForegroundInactive": (96, 114, 146),
        "ForegroundActive": (0, 56, 184),
        "ForegroundLink": (0, 86, 204),
        "ForegroundVisited": (104, 60, 184),
        "ForegroundNegative": (196, 36, 66),
        "ForegroundNeutral": (168, 104, 0),
        "ForegroundPositive": (18, 128, 74),
    },
    "sel_fg": NIGHT["sel_fg"],
    "comp_fg": NIGHT["comp_fg"],
    "wm": {
        "activeBackground": (224, 236, 255),
        "activeBlend": (12, 30, 68),
        "activeForeground": (10, 26, 60),
        "inactiveBackground": (240, 246, 255),
        "inactiveBlend": (96, 114, 146),
        "inactiveForeground": (96, 114, 146),
    },
}

SCHEMES = {
    "JewOSNight": ("BreezeDark.colors", NIGHT, "JewOS Night", "JewOS — Ночной Израиль", "JewOS — ישראל בלילה"),
    "JewOSLight": ("BreezeLight.colors", LIGHT, "JewOS Light", "JewOS — Светлый Израиль", "JewOS — ישראל באור"),
}


def transform_colors(src: Path, pal: dict, scheme_id: str, name_en: str, name_ru: str, name_he: str) -> str:
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    cp.read_string(src.read_text(encoding="utf-8"))
    out = configparser.RawConfigParser(strict=False, interpolation=None)
    out.optionxform = str

    group_bg = {
        "Colors:Window": "window",
        "Colors:View": "view",
        "Colors:Button": "button",
        "Colors:Tooltip": "tooltip",
        "Colors:Header": "header",
        "Colors:Header][Inactive": "header",
        "Colors:Complementary": "comp",
        "Colors:Selection": "selection",
    }

    for sec in cp.sections():
        base = sec
        inactive = False
        if sec == "Colors:Header][Inactive":
            base, inactive = "Colors:Header", True
        if base.startswith("Colors:"):
            bg_key = group_bg.get(sec) or group_bg.get(base)
            if base == "Colors:Selection":
                bg_n, bg_a = pal["selection"]
            else:
                bg_n, bg_a = pal[bg_key]
            if inactive:
                bg_n = tuple(int(v * 0.92) for v in bg_n)
                bg_a = tuple(int(v * 0.94) for v in bg_a)
            fg = pal["comp_fg"] if base == "Colors:Complementary" else pal["fg"]
            if base == "Colors:Selection":
                fg = pal["sel_fg"]
            vals = {
                "BackgroundNormal": bg_n,
                "BackgroundAlternate": bg_a,
                "DecorationFocus": pal["focus"],
                "DecorationHover": pal["hover"],
                **fg,
            }
            # inactive groups keep the plain colours, inactive effect is done by KDE
            for k, v in vals.items():
                color = v
                if inactive and is_dark(bg_n):
                    color = tuple(min(255, int(c * 0.86)) for c in v)
                elif inactive and not is_dark(bg_n):
                    color = tuple(int(c * 0.94 + 255 * 0.06) for c in v)
                out[sec] = {**{k2: s_rgb(c2) for k2, c2 in vals.items()}, **{k: s_rgb(color)}}
        elif sec == "General":
            d = {
                "ColorScheme": scheme_id,
                "Name": name_en,
                "Name[ru]": name_ru,
                "Name[he]": name_he,
                "shadeSortColumn": "true",
            }
            out[sec] = d
        elif sec == "KDE":
            out[sec] = {"contrast": "4"}
        elif sec == "WM":
            out[sec] = {k: s_rgb(v) for k, v in pal["wm"].items()}
        elif sec == "ColorEffects:Disabled":
            out[sec] = {"Color": s_rgb(pal["disabled"]), "ColorAmount": "0", "ColorEffect": "0",
                        "ContrastAmount": "0.65", "ContrastEffect": "1", "IntensityAmount": "0.1", "IntensityEffect": "2"}
        elif sec == "ColorEffects:Inactive":
            out[sec] = {"ChangeSelectionColor": "true", "Color": s_rgb(pal["inactive_color"]), "ColorAmount": "0.025",
                        "ColorEffect": "2", "ContrastAmount": "0.1", "ContrastEffect": "2", "Enable": "false",
                        "IntensityAmount": "0", "IntensityEffect": "0"}
        else:
            out[sec] = dict(cp.items(sec))

    buf = io.StringIO()
    buf.write(f"# JewOS colour scheme: {name_en}\n# Generated by tools/gen_theme.py — do not edit by hand.\n\n")
    for sec in out.sections():
        buf.write(f"[{sec}]\n")
        for k, v in out.items(sec):
            buf.write(f"{k}={v}\n")
        buf.write("\n")
    return buf.getvalue()


def font(size: int, bold: bool = False):
    for name in (("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), "arialbd.ttf" if bold else "arial.ttf", "segoeuib.ttf" if bold else "segoeui.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def make_previews() -> None:
    lnf = OVL / "usr/share/plasma/look-and-feel/org.jewos.desktop/contents/previews"
    lnf.mkdir(parents=True, exist_ok=True)
    night = Image.open(MASTER / "jewos-night-4k.png").convert("RGB")
    night.resize((1920, 1080), Image.Resampling.LANCZOS).save(lnf / "fullscreenpreview.jpg", quality=90)
    night.resize((640, 360), Image.Resampling.LANCZOS).save(lnf / "preview.png", optimize=True)
    # kiosk backdrop: darker city so the HTML overlay text reads perfectly
    kiosk = night.resize((1920, 1080), Image.Resampling.LANCZOS)
    kiosk.save(OVL / "usr/share/jewos/shabbat/bg.jpg", quality=88, optimize=True)
    # SDDM theme preview (shown in SDDM theme settings)
    try:
        sddm_bg = OVL / "usr/share/jewos/sddm/background.png"
        Image.open(sddm_bg).convert("RGB").resize((640, 360), Image.Resampling.LANCZOS).save(PREV / "sddm-preview.jpg", quality=88)
    except Exception as e:
        print("  sddm preview skipped:", e)


def main() -> None:
    outdir = OVL / "usr/share/color-schemes"
    outdir.mkdir(parents=True, exist_ok=True)
    for sid, (srcname, pal, nen, nru, nhe) in SCHEMES.items():
        src = BREEZE / srcname
        if not src.exists():
            raise SystemExit(f"missing base colour scheme {src} (set JEWOS_BREEZE_DIR)")
        text = transform_colors(src, pal, sid, nen, nru, nhe)
        p = outdir / f"{sid}.colors"
        p.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {p.relative_to(ROOT)} ({len(text)} bytes)")
    make_previews()
    print("previews + kiosk backdrop done")


if __name__ == "__main__":
    main()
