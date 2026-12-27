#!/usr/bin/env python3
"""JewOS procedural artwork generator.

Generates every image asset used by the JewOS overlay:
  * 4K wallpapers (Israeli flag light theme + "Night Israel" dark theme)
  * SDDM login background and logo lockup
  * ISOLINUX (640x480) and GRUB (800x600) boot menu art
  * Plymouth boot splash artwork
  * SVG brand marks

All geometry is computed mathematically (equilateral triangles for the
Magen David), rendered supersampled and downsampled for clean edges.
Run:  python tools/gen_assets.py
"""
from __future__ import annotations

import math
import os
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OVERLAY = ROOT / "overlay"
JEWOS = OVERLAY / "usr" / "share" / "jewos"
WALLPAPERS = OVERLAY / "usr" / "share" / "wallpapers"
BOOT_ASSETS = ROOT / "boot-assets"

FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (FONT_DIR / name, FONT_DIR / "arial.ttf", FONT_DIR / "segoeui.ttf"):
        try:
            return ImageFont.truetype(str(candidate), size)
        except Exception:
            continue
    return ImageFont.load_default()


def save(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)
    print(f"  wrote {path.relative_to(ROOT)} ({img.size[0]}x{img.size[1]}, {path.stat().st_size // 1024} KB)")


# --------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------
def triangle_points(cx: float, cy: float, radius: float, rotation_deg: float) -> list[tuple[float, float]]:
    """Vertices of an equilateral triangle inscribed in a circle.

    rotation_deg=-90 gives a triangle pointing straight up, rotation_deg=90
    a triangle pointing straight down.  The two form a Star of David.
    """
    return [
        (
            cx + radius * math.cos(math.radians(rotation_deg + 120 * k)),
            cy + radius * math.sin(math.radians(rotation_deg + 120 * k)),
        )
        for k in range(3)
    ]


def star_outline_mask(size: int, cx: float, cy: float, radius: float, stroke: float,
                      scale: float = 1.0, ss: int = 3) -> Image.Image:
    """Anti-aliased mask of a Magen David outline (two equilateral triangles)."""
    big = size * ss
    im = Image.new("L", (big, big), 0)
    d = ImageDraw.Draw(im)
    scx, scy, sr = cx * ss, cy * ss, radius * scale * ss
    sw = max(1, int(round(stroke * ss)))
    for rot in (-90.0, 90.0):
        pts = triangle_points(scx, scy, sr, rot)
        closed = pts + [pts[0]]
        d.line(closed, fill=255, width=sw, joint="curve")
        r = sw / 2.0
        for px, py in pts:
            d.ellipse([px - r, py - r, px + r, py + r], fill=255)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def star_filled_mask(size: int, cx: float, cy: float, radius: float, ss: int = 3) -> Image.Image:
    big = size * ss
    im = Image.new("L", (big, big), 0)
    d = ImageDraw.Draw(im)
    scx, scy, sr = cx * ss, cy * ss, radius * ss
    for rot in (-90.0, 90.0):
        d.polygon(triangle_points(scx, scy, sr, rot), fill=255)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def bezier(p0, p1, p2, p3, n: int = 32) -> list[tuple[float, float]]:
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


# --------------------------------------------------------------------------
# numpy gradient canvas
# --------------------------------------------------------------------------
def v_gradient(w: int, h: int, stops: list[tuple[float, tuple[int, int, int]]]) -> np.ndarray:
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)
    cols = np.zeros((h, 3), dtype=np.float32)
    pos = [s[0] for s in stops]
    for ch in range(3):
        cols[:, ch] = np.interp(ys, pos, [s[1][ch] for s in stops])
    return np.repeat(cols[:, None, :], w, axis=1).astype(np.float32)


def add_radial(arr: np.ndarray, cx: float, cy: float, rx: float, ry: float,
               color: tuple[int, int, int], strength: float, power: float = 2.0) -> None:
    h, w = arr.shape[:2]
    x = (np.arange(w, dtype=np.float32) - cx) / rx
    y = (np.arange(h, dtype=np.float32) - cy) / ry
    d2 = x[None, :] ** 2 + y[:, None] ** 2
    fall = np.clip(1.0 - d2, 0.0, 1.0) ** power * strength
    arr += fall[..., None] * np.array(color, dtype=np.float32)[None, None, :]


def to_image(arr: np.ndarray, seed: int = 1) -> Image.Image:
    """float canvas -> RGB image with a touch of dithering against banding."""
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, 0.9, arr.shape[:2]).astype(np.float32)
    out = np.clip(arr + noise[..., None], 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB")


def add_stars(img: Image.Image, count: int, seed: int, y_max_frac: float = 0.80,
              scale: float = 1.0) -> Image.Image:
    """Draw a star field with soft glows on an RGB image."""
    w, h = img.size
    rng = random.Random(seed)
    dots = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(dots)
    glows = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glows)
    for _ in range(count):
        x = rng.uniform(0, w)
        # denser towards the top
        y = rng.uniform(0, 1) ** 1.35 * h * y_max_frac
        s = rng.random()
        if s < 0.80:
            r = rng.uniform(0.7, 1.5) * scale
            a = rng.randint(90, 190)
        elif s < 0.975:
            r = rng.uniform(1.6, 2.6) * scale
            a = rng.randint(170, 240)
        else:
            r = rng.uniform(2.8, 4.2) * scale
            a = 255
            gd.ellipse([x - r * 5, y - r * 5, x + r * 5, y + r * 5], fill=(120, 170, 255, 60))
        tint = rng.choice([(255, 255, 255), (230, 240, 255), (255, 244, 220), (200, 222, 255)])
        d.ellipse([x - r, y - r, x + r, y + r], fill=tint + (a,))
        if s >= 0.995:  # four-point sparkle
            L = r * 7
            gd.line([(x - L, y), (x + L, y)], fill=(220, 235, 255, 120), width=max(1, int(scale)))
            gd.line([(x, y - L), (x, y + L)], fill=(220, 235, 255, 120), width=max(1, int(scale)))
    glows = glows.filter(ImageFilter.GaussianBlur(3.0 * scale))
    base = img.convert("RGBA")
    res = Image.alpha_composite(base, glows)
    res = Image.alpha_composite(res, dots)
    return res.convert("RGB")


# --------------------------------------------------------------------------
# Jerusalem skyline (silhouette with warm lights)
# --------------------------------------------------------------------------
SKY_W, SKY_H = 3840, 620
SKY_FILL_TOP = (8, 20, 46)
SKY_FILL_BOT = (2, 5, 14)


def _arch_window(d: ImageDraw.ImageDraw, x: float, y: float, w: float, h: float, fill) -> None:
    r = w / 2.0
    d.rectangle([x, y + r, x + w, y + h], fill=fill)
    d.ellipse([x, y, x + w, y + w], fill=fill)


def make_skyline(w: int = SKY_W, h: int = SKY_H, with_lights: bool = True) -> Image.Image:
    """Return an RGBA skyline image of size (w, h).  Design space: 3840x620."""
    ss = 2
    sx, sy = w * ss / 3840.0, h * ss / 620.0

    def S(pts):
        return [(x * sx, y * sy) for x, y in pts]

    def rect(d, x0, y0, x1, y1, fill=255):
        d.rectangle([x0 * sx, y0 * sy, x1 * sx, y1 * sy], fill=fill)

    def poly(d, pts, fill=255):
        d.polygon(S(pts), fill=fill)

    mask = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(mask)

    def crenellate(x0, x1, ytop, step=46, mw=24, mh=22, base=None):
        """Merlons along [x0, x1] sitting on ytop; also fills the band between ytop and base."""
        if base is not None:
            rect(d, x0, ytop, x1, base)
        x = x0 + 4
        while x + mw <= x1 - 2:
            rect(d, x, ytop - mh, x + mw, ytop)
            x += step

    # --- city wall segments -------------------------------------------------
    wall = [(0, 700, 432), (700, 1180, 418), (1180, 1480, 432), (1820, 2040, 420),
            (2040, 2700, 428), (2700, 3840, 452)]
    for x0, x1, top in wall:
        rect(d, x0, top, x1, 620)
        crenellate(x0, x1, top)

    # --- houses rising behind the wall --------------------------------------
    rect(d, 2020, 318, 2210, 430)
    crenellate(2020, 2210, 318, step=34, mw=18, mh=14, base=430)
    rect(d, 2238, 286, 2432, 440)
    crenellate(2238, 2432, 286, step=34, mw=18, mh=14, base=440)
    rect(d, 2458, 330, 2632, 440)
    crenellate(2458, 2632, 330, step=34, mw=18, mh=14, base=440)
    # little flat roof domes (rounded roofs are a Jerusalem signature)
    for cx_, cy_, r_ in ((2115, 318, 46), (2335, 286, 54)):
        d.pieslice([(cx_ - r_) * sx, (cy_ - r_ * 0.8) * sy, (cx_ + r_) * sx, (cy_ + r_ * 0.8) * sy], 180, 360, fill=255)

    # --- Tower of David (stylised fortress tower) ----------------------------
    rect(d, 932, 226, 1078, 620)
    rect(d, 912, 190, 1098, 246)  # crown
    crenellate(912, 1098, 190, step=36, mw=20, mh=24, base=246)
    rect(d, 984, 150, 1026, 190)  # small watch box on top
    crenellate(984, 1026, 150, step=21, mw=11, mh=15, base=190)

    # --- gate house (Sha'ar) with pointed arch -------------------------------
    rect(d, 1480, 312, 1820, 620)
    crenellate(1480, 1820, 312, step=40, mw=22, mh=22, base=620)
    arch = [(1582, 620), (1582, 470)]
    arch += bezier((1582, 470), (1582, 408), (1626, 372), (1650, 352), n=24)
    arch += bezier((1650, 352), (1674, 372), (1718, 408), (1718, 470), n=24)
    arch += [(1718, 470), (1718, 620)]
    poly(d, arch, fill=0)

    # --- cypress trees in front of the wall ----------------------------------
    def cypress(cx_, base_y, height, width):
        hw = width / 2.0
        pts = []
        pts += bezier((cx_ - hw, base_y), (cx_ - hw * 0.75, base_y - height * 0.45),
                      (cx_ - hw * 0.45, base_y - height * 0.85), (cx_, base_y - height), n=18)
        pts += bezier((cx_, base_y - height), (cx_ + hw * 0.45, base_y - height * 0.85),
                      (cx_ + hw * 0.75, base_y - height * 0.45), (cx_ + hw, base_y), n=18)
        poly(d, pts)
        rect(d, cx_ - 3, base_y - 14, cx_ + 3, base_y + 4)

    for cx_, by, hh, ww in ((468, 436, 190, 58), (556, 432, 145, 46), (1268, 436, 170, 52),
                            (1370, 440, 130, 40), (1970, 440, 160, 48), (2680, 470, 175, 52),
                            (3660, 500, 210, 62), (3745, 500, 160, 48)):
        cypress(cx_, by, hh, ww)

    # --- hill + Knesset Menorah ----------------------------------------------
    hill = [(2600, 620), (2790, 548), (2960, 500), (3250, 492), (3420, 510), (3600, 556), (3840, 600), (3840, 620)]
    poly(d, hill)

    def menorah(cx_, base_y, top_y, spread, sw):
        # pedestal
        rect(d, cx_ - 18, base_y - 8, cx_ + 18, base_y + 8)
        poly(d, [(cx_ - 34, base_y + 32), (cx_ + 34, base_y + 32), (cx_ + 14, base_y - 8), (cx_ - 14, base_y - 8)])
        rect(d, cx_ - 6, top_y, cx_ + 6, base_y - 8)
        stem_h = base_y - top_y
        for side in (-1, 1):
            for k in (1, 2, 3):
                tx = cx_ + side * spread * k / 3.0
                ty = top_y + (k - 1) * 2.0
                y0 = top_y + stem_h * (0.44 + 0.115 * k)
                pts = bezier((cx_, y0), (cx_ + side * spread * k / 3.0 * 0.82, y0),
                             (tx, y0 - stem_h * 0.16), (tx, ty), n=36)
                d.line(S(pts), fill=255, width=int(sw * sx), joint="curve")
                r = sw * sx / 2.0
                spts = S(pts)
                for px, py in (spts[0], spts[-1]):
                    d.ellipse([px - r, py - r, px + r, py + r], fill=255)
        # rounded stem top
        r = 6 * sx
        d.ellipse([cx_ * sx - r, top_y * sy - r, cx_ * sx + r, top_y * sy + r], fill=255)

    MEN_CX, MEN_BASE, MEN_TOP, MEN_SPREAD = 3210, 500, 226, 188
    menorah(MEN_CX, MEN_BASE, MEN_TOP, MEN_SPREAD, 13)

    # --- ground line ----------------------------------------------------------
    rect(d, 0, 604, 3840, 620)

    mask = mask.resize((w, h), Image.Resampling.LANCZOS)

    # silhouette fill with subtle vertical gradient
    grad = v_gradient(w, h, [(0.0, SKY_FILL_TOP), (0.55, (5, 13, 32)), (1.0, SKY_FILL_BOT)])
    sky = Image.fromarray(grad.astype(np.uint8), "RGB").convert("RGBA")
    sky.putalpha(mask)
    if not with_lights:
        return sky

    # --- warm glowing windows & flames ---------------------------------------
    K = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    kd = ImageDraw.Draw(K)
    fx, fy = w / 3840.0, h / 620.0

    def W(x, y, ww, hh, a=235, col=(255, 198, 92)):
        _arch_window(kd, x * fx, y * fy, ww * fx, hh * fy, col + (a,))

    # Tower of David windows
    for yy in (286, 350, 414, 478):
        W(1005, yy, 26, 46, 240)
    for yy in (304, 374):
        W(950, yy, 14, 30, 190)
        W(1028, yy, 14, 30, 190)
    W(996, 160, 18, 26, 210)
    # Gate house windows
    for xx in (1520, 1750):
        for yy in (372, 438, 504):
            W(xx, yy, 24, 40, 230)
    # houses
    for xx, y0 in ((2052, 356), (2126, 356), (2052, 410), (2126, 410)):
        W(xx, y0 - 20, 20, 30, 200)
    for xx, y0 in ((2272, 326), (2340, 326), (2400, 326), (2272, 388), (2340, 388), (2400, 388), (2306, 326)):
        W(xx, y0 - 20, 20, 32, 210)
    for xx, y0 in ((2486, 370), (2550, 370), (2486, 428), (2550, 428)):
        W(xx, y0 - 20, 22, 34, 200)
    # wall slits
    for xx, yy in ((220, 486), (340, 486), (606, 472), (760, 480), (1220, 486), (1340, 486), (1900, 474),
                   (2770, 494)):
        W(xx, yy, 16, 30, 175)
    # gate arch warm inner light
    glow_gate = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gg = ImageDraw.Draw(glow_gate)
    gg.ellipse([(1570 - 160) * fx, (430 - 120) * fy, (1730 + 160) * fx, (600 + 120) * fy], fill=(255, 170, 60, 120))
    glow_gate = glow_gate.filter(ImageFilter.GaussianBlur(38 * fx))
    # clip the gate glow to the arch hole (mask == 0), and to the arch region
    arch_clip = Image.new("L", (w, h), 0)
    ad = ImageDraw.Draw(arch_clip)
    ad.polygon([(x * fx, y * fy) for x, y in arch], fill=255)
    arch_clip = Image.composite(arch_clip, Image.new("L", (w, h), 0), Image.eval(mask, lambda v: 255 - v))
    # only inside the arch outline bounding box (mask zero area above arch is excluded by clip)
    glow_gate.putalpha(ImageChops_mult(glow_gate.getchannel("A"), arch_clip))
    # bright floor lamp inside the gate
    W(1634, 560, 32, 60, 215, (255, 190, 84))

    # flames of the menorah (7 lights)
    def flame(x, y, s, a=255):
        col = (255, 214, 120)
        kd.ellipse([(x - s * 0.55) * fx, (y - s * 0.9) * fy, (x + s * 0.55) * fx, (y + s * 0.9) * fy], fill=col + (a,))
        kd.ellipse([(x - s * 0.75) * fx, (y - s * 0.45) * fy, (x + s * 0.75) * fx, (y + s * 0.45) * fy], fill=col + (a,))
        kd.ellipse([(x - s * 0.28) * fx, (y - s * 0.35) * fy, (x + s * 0.28) * fx, (y + s * 0.5) * fy], fill=(255, 244, 200, a))

    flame(MEN_CX, MEN_TOP - 22, 17)
    for side in (-1, 1):
        for k in (1, 2, 3):
            tx = MEN_CX + side * MEN_SPREAD * k / 3.0
            ty = MEN_TOP + (k - 1) * 2.0
            flame(tx, ty - 22, 16)

    # glow pass
    glow = K.filter(ImageFilter.GaussianBlur(7 * fx))
    glow2 = K.filter(ImageFilter.GaussianBlur(22 * fx))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out = Image.alpha_composite(out, _with_alpha(glow2, 0.55))
    out = Image.alpha_composite(out, glow_gate)
    out = Image.alpha_composite(out, _with_alpha(glow, 0.75))
    out = Image.alpha_composite(out, K)
    out = Image.alpha_composite(sky, out)
    # clip lights to silhouette OR arch hole: lights were authored inside shapes, keep as is
    return out


def ImageChops_mult(a: Image.Image, b: Image.Image) -> Image.Image:
    """Multiply two L-mode images (pixel-wise min product)."""
    aa = np.asarray(a, dtype=np.uint16)
    bb = np.asarray(b, dtype=np.uint16)
    return Image.fromarray(((aa * bb) // 255).astype(np.uint8), "L")


def _with_alpha(img: Image.Image, factor: float) -> Image.Image:
    r, g, b, a = img.split()
    a = a.point(lambda v: int(min(255, v * factor)))
    return Image.merge("RGBA", (r, g, b, a))


def place(canvas: Image.Image, layer: Image.Image, cx: float, cy: float) -> Image.Image:
    """Alpha-composite layer centered at (cx, cy) on an RGBA canvas."""
    x = int(round(cx - layer.size[0] / 2))
    y = int(round(cy - layer.size[1] / 2))
    tmp = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    tmp.paste(layer, (x, y))
    return Image.alpha_composite(canvas, tmp)


# --------------------------------------------------------------------------
# Wallpaper: Night Israel
# --------------------------------------------------------------------------
def make_wallpaper_night() -> Image.Image:
    W, H = 3840, 2160
    arr = v_gradient(W, H, [
        (0.00, (2, 6, 20)),
        (0.30, (4, 14, 38)),
        (0.58, (7, 24, 64)),
        (0.82, (6, 20, 52)),
        (1.00, (2, 7, 18)),
    ])
    add_radial(arr, W * 0.5, H * 0.44, W * 0.48, H * 0.60, (26, 78, 178), 0.62, power=1.9)
    add_radial(arr, W * 0.5, H * 0.44, W * 0.24, H * 0.34, (92, 150, 255), 0.26, power=2.2)
    add_radial(arr, W * 0.14, H * 0.10, W * 0.34, H * 0.36, (16, 46, 120), 0.30, power=2.0)
    add_radial(arr, W * 0.88, H * 0.16, W * 0.30, H * 0.32, (40, 64, 150), 0.22, power=2.0)
    # warm horizon glow behind the city
    add_radial(arr, W * 0.5, H * 1.02, W * 0.62, H * 0.26, (196, 140, 60), 0.26, power=2.0)

    base = to_image(arr, seed=11).convert("RGBA")
    base = add_stars(base, count=620, seed=2026, y_max_frac=0.82).convert("RGBA")

    # faintly glowing tallit-like bands (echo of the flag)
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    for y in (128, H - 128):
        bd.rectangle([0, y - 26, W, y + 26], fill=(60, 130, 255, 26))
    band = band.filter(ImageFilter.GaussianBlur(18))
    base = Image.alpha_composite(base, band)

    # soft light bloom behind the star
    bloom = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bloom)
    bd.ellipse([W * 0.5 - 520, 900 - 520, W * 0.5 + 520, 900 + 520], fill=(70, 140, 255, 46))
    bloom = bloom.filter(ImageFilter.GaussianBlur(120))
    base = Image.alpha_composite(base, bloom)

    # ---- Star of David (two exact equilateral triangles) -------------------
    CX, CY, R = W * 0.5, 905.0, 392.0
    S = 1280
    lcx = lcy = S / 2
    outer = star_outline_mask(S, lcx, lcy, R, stroke=15.0)
    inner = star_outline_mask(S, lcx, lcy, R, stroke=4.0, scale=0.895)

    # glow rings
    g1 = outer.filter(ImageFilter.GaussianBlur(95))
    g1_col = Image.new("RGBA", (S, S), (40, 108, 255, 0))
    g1_col.putalpha(g1.point(lambda v: int(v * 0.95)))
    g2 = outer.filter(ImageFilter.GaussianBlur(26))
    g2_col = Image.new("RGBA", (S, S), (110, 170, 255, 0))
    g2_col.putalpha(g2.point(lambda v: int(v * 0.85)))
    base = place(base, g1_col, CX, CY)
    base = place(base, g2_col, CX, CY)

    # crisp blue-white outer star with vertical gradient
    outer_col = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = np.zeros((S, S, 4), dtype=np.uint8)
    t = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    top = np.array([238, 247, 255], dtype=np.float32)
    bot = np.array([140, 190, 255], dtype=np.float32)
    grad[..., :3] = (top * (1 - t) + bot * t)[:, None, :].astype(np.uint8)
    grad[..., 3] = np.asarray(outer)
    outer_col = Image.fromarray(grad, "RGBA")
    base = place(base, outer_col, CX, CY)

    # thin gold inner star
    gold = Image.new("RGBA", (S, S), (245, 208, 120, 0))
    gold.putalpha(inner.point(lambda v: int(v * 0.95)))
    gold_glow = inner.filter(ImageFilter.GaussianBlur(12))
    gold_g = Image.new("RGBA", (S, S), (255, 200, 96, 0))
    gold_g.putalpha(gold_glow.point(lambda v: int(v * 0.55)))
    base = place(base, gold_g, CX, CY)
    base = place(base, gold, CX, CY)

    # ---- Jerusalem skyline ---------------------------------------------------
    sky = make_skyline(W, SKY_H)
    tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tmp.paste(sky, (0, H - SKY_H))
    base = Image.alpha_composite(base, tmp)

    return base.convert("RGB")


# --------------------------------------------------------------------------
# Wallpaper: Israeli Flag (light)
# --------------------------------------------------------------------------
def make_wallpaper_flag() -> Image.Image:
    W, H = 3840, 2160
    arr = v_gradient(W, H, [
        (0.00, (252, 253, 255)),
        (0.45, (244, 248, 255)),
        (0.80, (232, 240, 253)),
        (1.00, (222, 233, 250)),
    ])
    # soft diagonal sheen
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, W, dtype=np.float32)[None, :]
    sheen = np.exp(-((xx * 0.9 + yy * 0.55 - 0.52) ** 2) / 0.018) * 7.5
    arr += sheen[..., None]
    add_radial(arr, W * 0.22, H * 0.16, W * 0.55, H * 0.60, (255, 255, 255), 0.55, power=1.6)
    add_radial(arr, W * 0.80, H * 0.95, W * 0.55, H * 0.55, (150, 176, 224), 0.30, power=2.0)

    # Official Israeli flag proportions: height = 220 units
    #   stripe 1: 15..40, stripe 2: 180..205 (each 25 units), star height 69 units.
    unit = H / 220.0
    s1a, s1b = 15 * unit, 40 * unit
    s2a, s2b = 180 * unit, 205 * unit
    ys = np.arange(H, dtype=np.float32)

    def soft_band(a, b, feather=2.2):
        up = np.clip((ys - (a - feather)) / feather, 0, 1)
        dn = np.clip(((b + feather) - ys) / feather, 0, 1)
        return (np.minimum(up, dn) ** 1.0)[:, None]

    for a, b in ((s1a, s1b), (s2a, s2b)):
        m = soft_band(a, b)
        # stripe gradient: deeper blue at the top edge, slightly brighter lower
        tt = np.clip((ys - a) / max(1.0, (b - a)), 0, 1)[:, None]
        top = np.array([7, 55, 186], dtype=np.float32)
        bot = np.array([22, 96, 226], dtype=np.float32)
        col = top[None, :] * (1 - tt) + bot[None, :] * tt  # (H,3)
        # gentle horizontal shading (light from the left) and a shimmering central sheen
        hs = 0.94 + 0.09 * (xx * (1 - 0.25 * xx)) + 0.05 * np.exp(-((xx - 0.36) ** 2) / 0.035)
        stripe = col[:, None, :] * hs[..., None]
        stripe += (sheen * 0.9)[..., None] * np.array([0.55, 0.75, 1.0], dtype=np.float32)[None, None, :]
        arr = arr * (1 - m[..., None]) + stripe * m[..., None]

    # woven fabric micro-texture (very subtle)
    rng = np.random.default_rng(7)
    weave = (rng.normal(0, 1.1, (H // 2 + 1, W // 2 + 1)).astype(np.float32))
    weave = np.repeat(np.repeat(weave, 2, axis=0), 2, axis=1)[:H, :W]
    arr += weave[..., None]

    base = to_image(arr, seed=3).convert("RGBA")

    # ---- Star of David: official height 69 units ---------------------------
    R = 34.5 * unit          # circumradius -> star height = 2R = 69 units
    CX, CY = W / 2.0, H / 2.0
    S = 1040
    lc = S / 2.0
    stroke = max(8.0, 3.6 * unit)
    star = star_outline_mask(S, lc, lc, R, stroke=stroke, ss=4)

    # soft shadow of the star on the cloth
    shadow = star.filter(ImageFilter.GaussianBlur(9))
    sh = Image.new("RGBA", (S, S), (20, 45, 110, 0))
    sh.putalpha(shadow.point(lambda v: int(v * 0.26)))
    base = place(base, sh, CX + 6, CY + 12)

    # blue gradient fill with woven texture
    grad = np.zeros((S, S, 4), dtype=np.uint8)
    t = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    top = np.array([8, 58, 190], dtype=np.float32)
    bot = np.array([26, 100, 232], dtype=np.float32)
    rgb = (top * (1 - t) + bot * t)[:, None, :] * np.ones((1, S, 1), dtype=np.float32)
    # highlight sheen
    xs = np.linspace(0, 1, S, dtype=np.float32)[None, :]
    rgb += (np.exp(-((xs - 0.36) ** 2) / 0.03) * 14.0)[..., None] * np.array([0.5, 0.75, 1.0], dtype=np.float32)
    # inner bevel: light top-left rim
    grad[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    grad[..., 3] = np.asarray(star)
    star_img = Image.fromarray(grad, "RGBA")
    base = place(base, star_img, CX, CY)

    # thin white inner highlight to suggest embroidery
    hi = star_outline_mask(S, lc, lc, R, stroke=max(1.5, stroke * 0.14), scale=1.012, ss=4)
    hi_img = Image.new("RGBA", (S, S), (190, 220, 255, 0))
    hi_img.putalpha(hi.point(lambda v: int(v * 0.42)))
    base = place(base, hi_img, CX, CY)

    # subtle corner vignette
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for i in range(26):
        a = int(3.0 * i)
        inset = i * 18
        vd.rectangle([inset, inset, W - inset, H - inset], outline=(60, 90, 150, 6))
    base = Image.alpha_composite(base, vig.filter(ImageFilter.GaussianBlur(60)))
    return base.convert("RGB")


# --------------------------------------------------------------------------
# SDDM background + logo
# --------------------------------------------------------------------------
def make_sddm_background() -> Image.Image:
    W, H = 1920, 1080
    arr = v_gradient(W, H, [
        (0.00, (2, 6, 20)),
        (0.35, (4, 14, 40)),
        (0.62, (7, 24, 64)),
        (0.86, (5, 17, 46)),
        (1.00, (2, 6, 16)),
    ])
    add_radial(arr, W * 0.5, H * 0.42, W * 0.52, H * 0.66, (24, 74, 174), 0.62, power=1.9)
    add_radial(arr, W * 0.5, H * 0.42, W * 0.24, H * 0.36, (92, 150, 255), 0.22, power=2.2)
    add_radial(arr, W * 0.5, H * 1.03, W * 0.66, H * 0.30, (196, 140, 60), 0.24, power=2.0)
    base = to_image(arr, seed=21).convert("RGBA")
    base = add_stars(base, count=300, seed=77, y_max_frac=0.84, scale=0.55).convert("RGBA")

    CX, CY, R = W * 0.5, H * 0.40, 188.0
    S = 680
    lc = S / 2
    outer = star_outline_mask(S, lc, lc, R, stroke=7.5)
    inner = star_outline_mask(S, lc, lc, R, stroke=2.0, scale=0.895)
    g1 = outer.filter(ImageFilter.GaussianBlur(48))
    g1c = Image.new("RGBA", (S, S), (40, 108, 255, 0)); g1c.putalpha(g1.point(lambda v: int(v * 0.9)))
    g2 = outer.filter(ImageFilter.GaussianBlur(13))
    g2c = Image.new("RGBA", (S, S), (110, 170, 255, 0)); g2c.putalpha(g2.point(lambda v: int(v * 0.8)))
    base = place(base, g1c, CX, CY)
    base = place(base, g2c, CX, CY)
    grad = np.zeros((S, S, 4), dtype=np.uint8)
    t = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    grad[..., :3] = (np.array([238, 247, 255], np.float32) * (1 - t) + np.array([140, 190, 255], np.float32) * t)[:, None, :].astype(np.uint8)
    grad[..., 3] = np.asarray(outer)
    base = place(base, Image.fromarray(grad, "RGBA"), CX, CY)
    gold = Image.new("RGBA", (S, S), (245, 208, 120, 0)); gold.putalpha(inner.point(lambda v: int(v * 0.95)))
    base = place(base, gold, CX, CY)

    sky = make_skyline(W, int(SKY_H * W / 3840.0))
    tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tmp.paste(sky, (0, H - sky.size[1]))
    base = Image.alpha_composite(base, tmp)
    return base.convert("RGB")


def make_logo_png(width: int = 960, height: int = 300, text: str = "JewOS", sub: str = "ISRAEL  ·  SHABBAT  ·  LIVE", light=True) -> Image.Image:
    """Transparent logo lockup: star mark + wordmark."""
    ss = 2
    W, H = width * ss, height * ss
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    mark_size = int(H * 0.88)
    R = mark_size * 0.40
    c = mark_size / 2
    mask = star_outline_mask(mark_size, c, c, R, stroke=mark_size * 0.036, ss=2)
    star = Image.new("RGBA", (mark_size, mark_size), (120, 176, 255, 0) if not light else (10, 62, 198, 0))
    star.putalpha(mask)
    glow = mask.filter(ImageFilter.GaussianBlur(mark_size * 0.03))
    glow_im = Image.new("RGBA", (mark_size, mark_size), (60, 130, 255, 0))
    glow_im.putalpha(glow.point(lambda v: int(v * 0.55)))
    im.alpha_composite(glow_im, (int(H * 0.04), int(H * 0.06)))
    im.alpha_composite(star, (int(H * 0.04), int(H * 0.06)))

    d = ImageDraw.Draw(im)
    f_big = font("segoeuib.ttf", int(H * 0.46))
    f_sub = font("segoeui.ttf", int(H * 0.085))
    tx = mark_size + int(H * 0.10)
    d.text((tx, int(H * 0.10)), text, font=f_big, fill=(255, 255, 255, 255) if not light else (12, 30, 66, 255))
    sub_col = (245, 208, 120, 255) if not light else (10, 70, 190, 255)
    # letter-spaced tagline
    x = tx + int(H * 0.02)
    y = int(H * 0.68)
    for ch in sub:
        d.text((x, y), ch, font=f_sub, fill=sub_col)
        x += d.textlength(ch, font=f_sub) + H * 0.012
    return im.resize((width, height), Image.Resampling.LANCZOS)


# --------------------------------------------------------------------------
# Boot menu splashes
# --------------------------------------------------------------------------
def make_boot_splash(w: int, h: int, layout: str) -> Image.Image:
    """Dark themed boot menu background with star + skyline and calm text areas."""
    arr = v_gradient(w, h, [
        (0.0, (2, 6, 20)), (0.45, (5, 17, 46)), (0.80, (7, 22, 58)), (1.0, (2, 6, 18)),
    ])
    add_radial(arr, w * 0.74, h * 0.34, w * 0.42, h * 0.55, (26, 78, 178), 0.62, power=1.9)
    add_radial(arr, w * 0.74, h * 0.34, w * 0.22, h * 0.34, (92, 150, 255), 0.26, power=2.2)
    add_radial(arr, w * 0.5, h * 1.04, w * 0.7, h * 0.3, (196, 140, 60), 0.22, power=2.0)
    base = to_image(arr, seed=5).convert("RGBA")
    base = add_stars(base, count=max(60, w * h // 5200), seed=99, y_max_frac=0.86, scale=max(0.45, w / 1400.0)).convert("RGBA")

    if layout == "isolinux":
        CX, CY, R, S = w * 0.80, h * 0.34, 62.0, 210
    else:
        CX, CY, R, S = w * 0.74, h * 0.36, 84.0, 300
    lc = S / 2
    outer = star_outline_mask(S, lc, lc, R, stroke=max(2.6, S * 0.014))
    inner = star_outline_mask(S, lc, lc, R, stroke=max(1.2, S * 0.004), scale=0.895)
    g1 = outer.filter(ImageFilter.GaussianBlur(S * 0.085))
    g1c = Image.new("RGBA", (S, S), (40, 108, 255, 0)); g1c.putalpha(g1.point(lambda v: int(v * 0.92)))
    base = place(base, g1c, CX, CY)
    grad = np.zeros((S, S, 4), dtype=np.uint8)
    t = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    grad[..., :3] = (np.array([240, 248, 255], np.float32) * (1 - t) + np.array([140, 190, 255], np.float32) * t)[:, None, :].astype(np.uint8)
    grad[..., 3] = np.asarray(outer)
    base = place(base, Image.fromarray(grad, "RGBA"), CX, CY)
    gold = Image.new("RGBA", (S, S), (245, 208, 120, 0)); gold.putalpha(inner.point(lambda v: int(v * 0.95)))
    base = place(base, gold, CX, CY)

    sky = make_skyline(w, int(h * (0.30 if layout == "isolinux" else 0.34)))
    tmp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    tmp.paste(sky, (0, h - sky.size[1]))
    base = Image.alpha_composite(base, tmp)

    d = ImageDraw.Draw(base)
    # brand wordmark top-left (menu title is drawn by the bootloader below it)
    f_brand = font("segoeuib.ttf", int(h * 0.085))
    f_tag = font("segoeui.ttf", int(h * 0.038))
    if layout == "isolinux":
        d.text((36, 20), "JewOS", font=f_brand, fill=(255, 255, 255, 255))
        bx = 36 + d.textlength("JewOS", font=f_brand) + 12
        d.text((bx, 20 + int(h * 0.035)), "LIVE", font=f_tag, fill=(245, 208, 120, 255))
    else:
        d.text((44, 28), "JewOS", font=f_brand, fill=(255, 255, 255, 255))
        bx = 44 + d.textlength("JewOS", font=f_brand) + 16
        d.text((bx, 28 + int(h * 0.040)), "LIVE SYSTEM", font=f_tag, fill=(245, 208, 120, 255))
    return base.convert("RGB")


# --------------------------------------------------------------------------
# Plymouth artwork
# --------------------------------------------------------------------------
def make_plymouth(outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    W, H = 1920, 1080
    arr = v_gradient(W, H, [
        (0.00, (2, 6, 20)), (0.40, (4, 14, 40)), (0.70, (7, 24, 64)), (1.00, (2, 6, 18)),
    ])
    add_radial(arr, W * 0.5, H * 0.44, W * 0.52, H * 0.64, (24, 74, 174), 0.62, power=1.9)
    add_radial(arr, W * 0.5, H * 0.44, W * 0.22, H * 0.34, (92, 150, 255), 0.22, power=2.2)
    add_radial(arr, W * 0.5, H * 1.04, W * 0.66, H * 0.30, (196, 140, 60), 0.22, power=2.0)
    bg = to_image(arr, seed=31).convert("RGBA")
    bg = add_stars(bg, count=280, seed=123, y_max_frac=0.86, scale=0.55).convert("RGBA")
    # big soft star watermark in the background
    S = 860
    lc = S / 2
    outer = star_outline_mask(S, lc, lc, 280, stroke=9.0)
    g = outer.filter(ImageFilter.GaussianBlur(55))
    gc = Image.new("RGBA", (S, S), (50, 120, 255, 0)); gc.putalpha(g.point(lambda v: int(v * 0.30)))
    bg = place(bg, gc, W * 0.5, H * 0.40)
    gc2 = Image.new("RGBA", (S, S), (150, 200, 255, 0)); gc2.putalpha(outer.point(lambda v: int(v * 0.16)))
    bg = place(bg, gc2, W * 0.5, H * 0.40)
    sky = make_skyline(W, 300)
    tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tmp.paste(sky, (0, H - 300))
    bg = Image.alpha_composite(bg, tmp).convert("RGB")
    save(bg, outdir / "bg.png")

    # central star (the script pulses it)
    S = 300
    lc = S / 2
    R = 98
    outer = star_outline_mask(S, lc, lc, R, stroke=9.0, ss=4)
    inner = star_outline_mask(S, lc, lc, R, stroke=2.6, scale=0.895, ss=4)
    g1 = outer.filter(ImageFilter.GaussianBlur(24))
    g2 = outer.filter(ImageFilter.GaussianBlur(7))
    star = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gl1 = Image.new("RGBA", (S, S), (40, 108, 255, 0)); gl1.putalpha(g1.point(lambda v: int(v * 0.95)))
    gl2 = Image.new("RGBA", (S, S), (110, 170, 255, 0)); gl2.putalpha(g2.point(lambda v: int(v * 0.85)))
    star = Image.alpha_composite(star, gl1)
    star = Image.alpha_composite(star, gl2)
    grad = np.zeros((S, S, 4), dtype=np.uint8)
    t = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    grad[..., :3] = (np.array([240, 248, 255], np.float32) * (1 - t) + np.array([140, 190, 255], np.float32) * t)[:, None, :].astype(np.uint8)
    grad[..., 3] = np.asarray(outer)
    star = Image.alpha_composite(star, Image.fromarray(grad, "RGBA"))
    gold = Image.new("RGBA", (S, S), (245, 208, 120, 0)); gold.putalpha(inner.point(lambda v: int(v * 0.95)))
    star = Image.alpha_composite(star, gold)
    save(star, outdir / "star.png")

    # wordmark
    for name, light in (("wordmark.png", False),):
        im = make_logo_png(640, 200, "JewOS", "LIVE SYSTEM", light=light)
        save(im, outdir / name)

    # progress dots
    for name, col, glow_a in (("dot_on.png", (245, 208, 120), 200), ("dot_off.png", (70, 104, 170), 0)):
        S = 44
        dot = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        if glow_a:
            g = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            gd = ImageDraw.Draw(g)
            gd.ellipse([8, 8, S - 8, S - 8], fill=col + (glow_a,))
            g = g.filter(ImageFilter.GaussianBlur(5))
            dot = Image.alpha_composite(dot, g)
        dd = ImageDraw.Draw(dot)
        r = 9 if glow_a else 6
        c = S / 2
        dd.ellipse([c - r, c - r, c + r, c + r], fill=col + (255 if glow_a else 190,))
        if glow_a:
            dd.ellipse([c - 4, c - 4, c + 4, c + 4], fill=(255, 248, 225, 255))
        save(dot, outdir / name)


# --------------------------------------------------------------------------
# SVG brand marks
# --------------------------------------------------------------------------
def svg_star(size=256, stroke=18, color="#1e63d6", inner=None) -> str:
    cx = cy = size / 2
    R = size * 0.40
    paths = []
    for rot in (-90, 90):
        pts = triangle_points(cx, cy, R, rot)
        d = "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in pts) + " Z"
        paths.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linejoin="round"/>')
    if inner:
        for rot in (-90, 90):
            pts = triangle_points(cx, cy, R * 0.895, rot)
            d = "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in pts) + " Z"
            paths.append(f'<path d="{d}" fill="none" stroke="{inner}" stroke-width="{max(2, stroke * 0.28):.1f}" stroke-linejoin="round"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">\n  '
        + "\n  ".join(paths)
        + "\n</svg>\n"
    )


def write_svgs() -> None:
    brand = JEWOS / "branding"
    brand.mkdir(parents=True, exist_ok=True)
    (brand / "star.svg").write_text(svg_star(256, 18, "#1e3a8a", "#f5c542"), encoding="utf-8")
    (brand / "star-white.svg").write_text(svg_star(256, 16, "#eaf3ff", "#f5d078"), encoding="utf-8")
    # applet / app icon: rounded blue tile with white-gold star
    icon = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#123a8c"/>
      <stop offset="1" stop-color="#071a45"/>
    </linearGradient>
    <radialGradient id="glow" cx="0.5" cy="0.42" r="0.55">
      <stop offset="0" stop-color="#4d8dff" stop-opacity="0.55"/>
      <stop offset="1" stop-color="#4d8dff" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="8" y="8" width="240" height="240" rx="54" fill="url(#bg)"/>
  <rect x="8" y="8" width="240" height="240" rx="54" fill="url(#glow)"/>
  <rect x="9" y="9" width="238" height="238" rx="53" fill="none" stroke="#8fb8ff" stroke-opacity="0.35" stroke-width="2"/>
  {svg_star(256, 13, '#f3f8ff', '#f5c95a').split('>', 1)[1].replace('</svg>', '').replace('viewBox="0 0 256 256"', '').strip() if False else ''}
  <g transform="translate(0,0)">
    <path d="M 128 41.8 L 203.2 172 L 52.8 172 Z" fill="none" stroke="#f3f8ff" stroke-width="13" stroke-linejoin="round"/>
    <path d="M 128 214.2 L 52.8 84 L 203.2 84 Z" fill="none" stroke="#f3f8ff" stroke-width="13" stroke-linejoin="round"/>
    <path d="M 128 56.2 L 190.5 164.5 L 65.5 164.5 Z" fill="none" stroke="#f5c95a" stroke-width="3.6" stroke-linejoin="round"/>
    <path d="M 128 199.8 L 65.5 91.5 L 190.5 91.5 Z" fill="none" stroke="#f5c95a" stroke-width="3.6" stroke-linejoin="round"/>
  </g>
</svg>
'''
    (brand / "jewos-icon.svg").write_text(icon, encoding="utf-8")
    print("  wrote SVG brand marks")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def make_wallpaper_packages() -> None:
    for name, plugin_id, label, img in (
        ("JewOS-Light", "JewOS-Light", "JewOS — Israeli Flag (Light)", "flag"),
        ("JewOS-Night", "JewOS-Night", "JewOS — Night Israel", "night"),
    ):
        pkg = WALLPAPERS / name
        (pkg / "contents" / "images").mkdir(parents=True, exist_ok=True)
        meta = (
            '{\n'
            '  "KPlugin": {\n'
            f'    "Id": "{plugin_id}",\n'
            f'    "Name": "{label}",\n'
            '    "License": "MIT",\n'
            '    "Authors": [{"Name": "JewOS"}]\n'
            '  }\n'
            '}\n'
        )
        (pkg / "metadata.json").write_text(meta, encoding="utf-8")
        # the 4K master lives in the package; 1080p copy for fast switching/lightweight previews
        src = ROOT / "assets" / "master" / f"jewos-{img}-4k.png"
        src.parent.mkdir(parents=True, exist_ok=True)
        if not src.exists():
            big = make_wallpaper_night() if img == "night" else make_wallpaper_flag()
            big.save(src, optimize=True)
            print(f"  wrote {src.relative_to(ROOT)} ({src.stat().st_size // 1024} KB)")
        big = Image.open(src)
        big.save(pkg / "contents" / "images" / "3840x2160.png", optimize=True)
        small = big.resize((1920, 1080), Image.Resampling.LANCZOS)
        small.save(pkg / "contents" / "images" / "1920x1080.png", optimize=True)
        print(f"  wrote wallpaper package {name}")


def main() -> None:
    which = set(sys.argv[1:])
    everything = not which

    if everything or "wallpapers" in which:
        print("Wallpapers:")
        make_wallpaper_packages()

    if everything or "sddm" in which:
        print("SDDM:")
        save(make_sddm_background(), JEWOS / "sddm" / "background.png")
        save(make_logo_png(900, 280, "JewOS", "ISRAEL  ·  SHABBAT  ·  LIVE", light=False), JEWOS / "sddm" / "logo.png")

    if everything or "boot" in which:
        print("Boot art:")
        save(make_boot_splash(640, 480, "isolinux"), BOOT_ASSETS / "isolinux-splash.png")
        save(make_boot_splash(800, 600, "grub"), BOOT_ASSETS / "grub-splash.png")
        save(make_logo_png(720, 220, "JewOS", "LIVE SYSTEM", light=False), BOOT_ASSETS / "grub-logo.png")

    if everything or "plymouth" in which:
        print("Plymouth:")
        make_plymouth(JEWOS / "plymouth" / "jewos")

    if everything or "svg" in which:
        print("SVG:")
        write_svgs()


if __name__ == "__main__":
    main()
