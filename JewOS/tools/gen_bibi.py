#!/usr/bin/env python3
"""Procedurally draw the JewOS desktop companion "Bibi".

A friendly stylised statesman mascot (silver swept-back hair, navy suit,
blue tie, golden Magen David lapel pin).  Everything is vector-drawn at 3x
and downsampled for clean anti-aliased edges.  Three variants are produced:
normal, blink and happy (used by the PyQt6 companion app).

Run:  python tools/gen_bibi.py
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "overlay" / "usr" / "share" / "jewos" / "bibi"

W, H = 640, 760
SS = 3
SW, SH = W * SS, H * SS


# --------------------------------------------------------------------------
# basic helpers (all coordinates are in 640x760 design space)
# --------------------------------------------------------------------------
def sc(p):
    return (p[0] * SS, p[1] * SS)


def new_mask():
    return Image.new("L", (SW, SH), 0)


def bez(p0, p1, p2, p3, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def curve(segments, n=26):
    """segments: list of (p0, p1, p2, p3) cubic control tuples -> polyline."""
    pts = []
    for i, seg in enumerate(segments):
        part = bez(*seg, n=n)
        pts += part if i == 0 else part[1:]
    return pts


def mask_poly(points):
    m = new_mask()
    ImageDraw.Draw(m).polygon([sc(p) for p in points], fill=255)
    return m


def mask_ellipse(cx, cy, rx, ry):
    m = new_mask()
    ImageDraw.Draw(m).ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS], fill=255)
    return m


def mask_round_rect(x0, y0, x1, y1, r):
    m = new_mask()
    ImageDraw.Draw(m).rounded_rectangle([x0 * SS, y0 * SS, x1 * SS, y1 * SS], radius=r * SS, fill=255)
    return m


def mask_stroke(points, width, closed=False, round_caps=True):
    m = new_mask()
    d = ImageDraw.Draw(m)
    pts = [sc(p) for p in points]
    if closed:
        pts = pts + [pts[0]]
    w = max(1, int(round(width * SS)))
    d.line(pts, fill=255, width=w, joint="curve")
    if round_caps:
        r = w / 2.0
        caps = pts if closed else (pts[0], pts[-1])
        for px, py in caps:
            d.ellipse([px - r, py - r, px + r, py + r], fill=255)
    return m


def combine(masks, mode="add"):
    out = masks[0]
    for m in masks[1:]:
        out = Image.fromarray(np.maximum(np.asarray(out), np.asarray(m)), "L")
    return out


def grad_image(c0, c1, y0=0.0, y1=float(H), alpha=255):
    ys = np.linspace(0, H, SH, dtype=np.float32)[:, None]
    t = np.clip((ys - y0) / max(1e-6, (y1 - y0)), 0.0, 1.0)
    a = np.array(c0, dtype=np.float32)
    b = np.array(c1, dtype=np.float32)
    rgb = a[None, None, :] * (1 - t[..., None]) + b[None, None, :] * t[..., None]
    arr = np.zeros((SH, SW, 4), dtype=np.uint8)
    arr[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    arr[..., 3] = alpha
    return Image.fromarray(arr, "RGBA")


def comp(canvas, mask, color=None, grad=None, opacity=1.0, blur=0.0, clip=None):
    """Composite a colour/gradient through a mask onto the RGBA canvas."""
    m = mask
    if blur > 0:
        m = m.filter(ImageFilter.GaussianBlur(blur * SS))
    if clip is not None:
        m = Image.fromarray((np.asarray(m, dtype=np.uint16) * np.asarray(clip, dtype=np.uint16) // 255).astype(np.uint8), "L")
    if opacity < 1.0:
        m = m.point(lambda v: int(v * opacity))
    if grad is not None:
        layer = grad.copy()
        # gradients may carry their own alpha; fold it into the mask
        if layer.getchannel("A").getextrema() != (255, 255):
            la = np.asarray(layer.getchannel("A"), dtype=np.uint16)
            m = Image.fromarray((np.asarray(m, dtype=np.uint16) * la // 255).astype(np.uint8), "L")
    else:
        layer = Image.new("RGBA", (SW, SH), tuple(color) + (0,))
    layer.putalpha(m)
    canvas.alpha_composite(layer)


def clipped_shape(canvas, shape_mask, color, clip_mask, grad=None, opacity=1.0):
    comp(canvas, shape_mask, color=color, grad=grad, clip=clip_mask, opacity=opacity)


# --------------------------------------------------------------------------
# character parts
# --------------------------------------------------------------------------
def draw_body(im):
    # ---- suit silhouette ---------------------------------------------------
    body_pts = curve([
        ((128, 760), (126, 700), (136, 640), (172, 606)),
        ((172, 606), (206, 578), (252, 566), (300, 566)),
        ((300, 566), (313, 578), (327, 578), (340, 566)),
        ((340, 566), (388, 566), (434, 578), (468, 606)),
        ((468, 606), (504, 640), (514, 700), (512, 760)),
    ])
    body_mask = mask_poly(body_pts + [(512, 760), (128, 760)])
    comp(im, body_mask, grad=grad_image((30, 58, 112), (9, 22, 48), 566, 760))
    # soft shoulder highlight
    comp(im, mask_ellipse(180, 632, 46, 70), color=(90, 130, 200), opacity=0.22, blur=18, clip=body_mask)
    comp(im, mask_ellipse(470, 636, 40, 64), color=(70, 108, 170), opacity=0.14, blur=18, clip=body_mask)

    # ---- lapels (slightly lighter panels) ---------------------------------
    lap_l = mask_poly([(286, 570), (322, 654), (298, 760), (232, 760), (246, 622)])
    lap_r = mask_poly([(354, 570), (322, 654), (342, 760), (408, 760), (394, 622)])
    comp(im, lap_l, color=(44, 76, 138), opacity=0.55, blur=1.2, clip=body_mask)
    comp(im, lap_r, color=(40, 70, 128), opacity=0.50, blur=1.2, clip=body_mask)
    # lapel edge seams
    for pts in (
        [(248, 620), (286, 588), (322, 652), (300, 745)],
        [(392, 620), (354, 588), (322, 652), (342, 745)],
        [(286, 570), (322, 652)],
        [(354, 570), (322, 652)],
    ):
        comp(im, mask_stroke(pts, 2.2), color=(120, 160, 230), opacity=0.38, blur=0.5, clip=body_mask)

    # ---- shirt -------------------------------------------------------------
    shirt = mask_poly([(282, 560), (358, 560), (330, 612), (322, 668), (314, 612)])
    comp(im, shirt, grad=grad_image((250, 252, 255), (206, 220, 242), 560, 660), clip=body_mask)
    comp(im, mask_stroke([(282, 562), (316, 604)], 3.0), color=(170, 186, 214), opacity=0.8, clip=body_mask)
    comp(im, mask_stroke([(358, 562), (324, 604)], 3.0), color=(170, 186, 214), opacity=0.8, clip=body_mask)
    # collar (white wings)
    collar_l = mask_poly([(276, 558), (308, 570), (298, 600), (272, 584)])
    collar_r = mask_poly([(364, 558), (332, 570), (342, 600), (368, 584)])
    comp(im, collar_l, color=(236, 242, 252), clip=body_mask)
    comp(im, collar_r, color=(226, 235, 248), clip=body_mask)
    comp(im, mask_stroke([(276, 558), (298, 600), (308, 570)], 2.0), color=(160, 176, 204), opacity=0.8, clip=body_mask)
    comp(im, mask_stroke([(364, 558), (342, 600), (332, 570)], 2.0), color=(160, 176, 204), opacity=0.8, clip=body_mask)

    # ---- tie ---------------------------------------------------------------
    knot = mask_poly([(306, 590), (334, 590), (340, 616), (300, 616)])
    comp(im, knot, grad=grad_image((64, 132, 246), (22, 74, 188), 588, 618), clip=body_mask)
    tie_pts = [(300, 614), (340, 614), (350, 694), (322, 748), (294, 694)]
    tie_mask = mask_poly(tie_pts)
    comp(im, tie_mask, grad=grad_image((58, 126, 244), (16, 66, 178), 612, 750), clip=body_mask)
    # tie sheen + light stripes
    comp(im, mask_poly([(306, 618), (318, 616), (310, 694), (300, 690)]), color=(150, 196, 255), opacity=0.40, blur=1.5, clip=tie_mask)
    for k in range(4):
        y = 640 + k * 26
        stripe = mask_stroke([(292, y + 12), (350, y - 6)], 4.0, round_caps=False)
        comp(im, stripe, color=(140, 186, 255), opacity=0.24, clip=tie_mask)
    comp(im, mask_stroke([(300, 614), (322, 748), (340, 614)], 2.0), color=(12, 46, 130), opacity=0.45, clip=tie_mask)
    comp(im, mask_stroke([(300, 616), (340, 616)], 2.5), color=(12, 44, 124), opacity=0.55)

    # ---- golden Magen David lapel pin -------------------------------------
    def star_mask(cx, cy, R, stroke):
        masks = []
        for rot in (-90, 90):
            pts = [(cx + R * math.cos(math.radians(rot + 120 * k)), cy + R * math.sin(math.radians(rot + 120 * k))) for k in range(3)]
            masks.append(mask_stroke(pts, stroke, closed=True))
        return combine(masks)

    pin = star_mask(262, 640, 11.5, 2.6)
    comp(im, pin, color=(30, 20, 0), opacity=0.35, blur=1.4)
    comp(im, pin, color=(246, 208, 110), opacity=0.98)


def draw_head(im, variant: str):
    # ---- neck --------------------------------------------------------------
    neck = mask_poly([(286, 500), (354, 500), (362, 584), (322, 608), (278, 584)])
    comp(im, neck, grad=grad_image((226, 172, 124), (198, 140, 96), 500, 610))
    # shadow cast by the chin
    comp(im, mask_ellipse(320, 528, 80, 34), color=(120, 72, 40), opacity=0.42, blur=12, clip=neck)

    # ---- ears --------------------------------------------------------------
    for sx in (1, -1):
        ex = 320 + sx * 152
        ear = mask_ellipse(ex, 372, 24, 42)
        comp(im, ear, grad=grad_image((238, 192, 150), (214, 160, 114), 330, 420))
        comp(im, mask_ellipse(ex + sx * 2, 374, 11, 24), color=(186, 128, 88), opacity=0.55, blur=2.5, clip=ear)
        comp(im, mask_ellipse(ex + sx * 3, 366, 5, 12), color=(120, 72, 44), opacity=0.35, blur=2, clip=ear)

    # ---- head shape --------------------------------------------------------
    head = mask_ellipse(320, 330, 153, 188)
    # slightly fuller jaw: add lower ellipse
    head = combine([head, mask_ellipse(320, 396, 143, 124)])
    skin_grad = grad_image((250, 214, 176), (226, 176, 130), 148, 516)
    comp(im, head, grad=skin_grad)
    # right-side soft shading for volume
    comp(im, mask_ellipse(447, 360, 44, 150), color=(176, 120, 78), opacity=0.28, blur=20, clip=head)
    comp(im, mask_ellipse(200, 430, 36, 80), color=(255, 236, 210), opacity=0.30, blur=20, clip=head)
    # forehead / hair shadow
    comp(im, mask_ellipse(320, 232, 150, 46), color=(170, 116, 78), opacity=0.22, blur=16, clip=head)

    # ---- cheeks ------------------------------------------------------------
    blush = 0.42 if variant == "happy" else 0.20
    for cx in (236, 404):
        comp(im, mask_ellipse(cx, 420, 34, 20), color=(240, 128, 112), opacity=blush, blur=14, clip=head)

    # ---- eyes --------------------------------------------------------------
    for side, (ex, ey) in enumerate(((253, 344), (387, 344))):
        if variant == "blink":
            pts = bez((ex - 30, ey + 2), (ex - 14, ey + 18), (ex + 14, ey + 18), (ex + 30, ey + 2))
            comp(im, mask_stroke(pts, 6.5), color=(62, 42, 32))
            # tiny lashes at outer corner
            comp(im, mask_stroke([(ex + (30 if side == 0 else -30), ey + 2), (ex + (38 if side == 0 else -38), ey + 8)], 4.0), color=(62, 42, 32))
            continue
        if variant == "happy":
            # smiling arc eyes
            pts = bez((ex - 30, ey + 10), (ex - 16, ey - 16), (ex + 16, ey - 16), (ex + 30, ey + 10))
            comp(im, mask_stroke(pts, 7.0), color=(56, 38, 30))
            continue

        # eye white (almond)
        eye_white = mask_ellipse(ex, ey, 35, 20)
        comp(im, eye_white, grad=grad_image((255, 255, 255), (226, 232, 242), ey - 20, ey + 20))
        # iris & pupil clipped to eye white
        ix, iy = ex - 4, ey + 1
        iris = mask_ellipse(ix, iy, 17.5, 17.5)
        comp(im, iris, grad=grad_image((98, 66, 40), (54, 34, 20), iy - 18, iy + 18), clip=eye_white)
        comp(im, mask_ellipse(ix, iy, 17.5, 17.5), color=(30, 18, 10), opacity=0.9, blur=0.0, clip=clip_ring(iris, 3.0))
        pupil = mask_ellipse(ix, iy + 0.5, 8.2, 8.2)
        comp(im, pupil, color=(20, 12, 8), clip=eye_white)
        # catch lights
        comp(im, mask_ellipse(ix - 5.5, iy - 6, 4.6, 4.6), color=(255, 255, 255), opacity=0.97, clip=eye_white)
        comp(im, mask_ellipse(ix + 6.5, iy + 6, 2.2, 2.2), color=(255, 255, 255), opacity=0.75, clip=eye_white)
        # upper lid shadow & lash line
        comp(im, mask_stroke(bez((ex - 35, ey - 2), (ex - 22, ey - 26), (ex + 22, ey - 26), (ex + 35, ey - 2)), 6.5), color=(52, 36, 28))
        wing = [(ex + (35 if side == 0 else -35), ey - 2), (ex + (43 if side == 0 else -43), ey - 8)]
        comp(im, mask_stroke(wing, 5.0), color=(52, 36, 28))
        # lower lid hint
        lower = bez((ex - 30, ey + 10), (ex - 14, ey + 21), (ex + 14, ey + 21), (ex + 30, ey + 10))
        comp(im, mask_stroke(lower, 2.2), color=(150, 100, 72), opacity=0.55)

    # ---- eyebrows ----------------------------------------------------------
    brow_l = bez((214, 300), (238, 280), (272, 280), (296, 296))
    brow_r = bez((344, 296), (368, 280), (402, 280), (426, 300))
    comp(im, mask_stroke(brow_l, 13.5), color=(92, 98, 112))
    comp(im, mask_stroke(brow_r, 13.5), color=(92, 98, 112))
    comp(im, mask_stroke(bez((220, 296), (242, 281), (270, 281), (292, 294)), 3.6), color=(170, 176, 188), opacity=0.5)
    comp(im, mask_stroke(bez((350, 294), (372, 281), (400, 281), (420, 296)), 3.6), color=(170, 176, 188), opacity=0.5)

    # ---- nose --------------------------------------------------------------
    comp(im, mask_ellipse(332, 392, 14, 26), color=(178, 124, 82), opacity=0.30, blur=6, clip=head)
    nose_line = curve([
        ((318, 356), (316, 372), (309, 392), (310, 400)),
        ((310, 400), (312, 410), (330, 414), (340, 404)),
    ])
    comp(im, mask_stroke(nose_line, 5.0), color=(164, 108, 70), opacity=0.85)
    comp(im, mask_ellipse(337, 404, 5.2, 3.2), color=(112, 66, 40), opacity=0.75)
    comp(im, mask_ellipse(316, 390, 6, 9), color=(255, 238, 214), opacity=0.35, blur=4)

    # ---- mouth -------------------------------------------------------------
    if variant == "happy":
        mouth_pts = curve([
            ((266, 444), (288, 452), (356, 452), (378, 442)),
            ((378, 442), (372, 486), (348, 508), (322, 508)),
            ((322, 508), (296, 508), (272, 486), (266, 444)),
        ])
        mouth = mask_poly(mouth_pts)
        comp(im, mouth, color=(84, 30, 32))
        # teeth
        teeth = mask_round_rect(274, 440, 370, 474, 12)
        comp(im, teeth, grad=grad_image((255, 255, 255), (226, 232, 240), 444, 472), clip=mouth)
        comp(im, mask_stroke([(270, 471), (322, 475), (374, 471)], 2.0), color=(170, 176, 186), opacity=0.55, clip=mouth)
        # tongue
        tongue = mask_ellipse(322, 506, 36, 22)
        comp(im, tongue, grad=grad_image((232, 118, 118), (196, 82, 88), 486, 520), clip=mouth)
        comp(im, mask_stroke(mouth_pts, 5.5, closed=True), color=(104, 44, 40))
        # lip highlight
        comp(im, mask_stroke(bez((286, 512), (304, 520), (340, 520), (358, 512)), 4.0), color=(244, 156, 140), opacity=0.65)
    else:
        # lower lip
        comp(im, mask_ellipse(322, 482, 31, 11), color=(206, 126, 110), opacity=0.38, blur=2)
        smile = bez((278, 450), (298, 472), (346, 472), (366, 450))
        comp(im, mask_stroke(smile, 7.0), color=(124, 58, 52))
        comp(im, mask_ellipse(277, 449, 4.5, 4.5), color=(104, 46, 42), opacity=0.8)
        comp(im, mask_ellipse(367, 449, 4.5, 4.5), color=(104, 46, 42), opacity=0.8)
        comp(im, mask_stroke(bez((300, 488), (316, 495), (332, 495), (346, 487)), 3.0), color=(246, 190, 168), opacity=0.5)
        # philtrum hint
        comp(im, mask_stroke([(322, 420), (322, 438)], 3.0), color=(186, 130, 92), opacity=0.35)

    # ---- chin dimple -------------------------------------------------------
    comp(im, mask_stroke(bez((310, 520), (316, 524), (326, 524), (332, 520)), 3.0), color=(176, 118, 78), opacity=0.35)

    # ---- hair --------------------------------------------------------------
    # sideburns / temple hair in front of ears
    for sx in (-1, 1):
        sb = mask_poly([(320 + sx * 148, 238), (320 + sx * 166, 270), (320 + sx * 160, 318), (320 + sx * 142, 300)])
        comp(im, sb, grad=grad_image((236, 242, 250), (188, 200, 216), 230, 320))

    hair_path = curve([
        ((178, 270), (160, 250), (150, 220), (154, 190)),
        ((154, 190), (158, 148), (180, 116), (212, 104)),
        ((212, 104), (246, 78), (286, 72), (322, 74)),
        ((322, 74), (366, 76), (410, 90), (440, 116)),
        ((440, 116), (472, 138), (490, 176), (490, 216)),
        ((490, 216), (490, 236), (484, 252), (476, 264)),
        ((476, 264), (462, 252), (450, 242), (438, 230)),
        ((438, 230), (424, 210), (406, 198), (372, 188)),
        ((372, 188), (344, 178), (300, 178), (268, 188)),
        ((268, 188), (238, 198), (218, 212), (204, 232)),
        ((204, 232), (194, 246), (186, 258), (178, 270)),
    ])
    hair = mask_poly(hair_path)
    comp(im, hair, grad=grad_image((252, 254, 255), (186, 198, 216), 74, 276))
    # shadow under hair edge on forehead
    comp(im, mask_stroke(hair_path[-40:], 10), color=(150, 104, 70), opacity=0.22, blur=6)

    # hair volume shading: left cool shadow
    comp(im, mask_ellipse(190, 200, 40, 74), color=(140, 156, 180), opacity=0.42, blur=14, clip=hair)
    comp(im, mask_ellipse(470, 190, 34, 64), color=(140, 156, 180), opacity=0.36, blur=14, clip=hair)
    comp(im, mask_ellipse(330, 92, 120, 26), color=(255, 255, 255), opacity=0.65, blur=14, clip=hair)

    # swept strands
    strands_dark = [
        bez((188, 232), (198, 168), (262, 112), (346, 104)),
        bez((236, 206), (260, 150), (330, 110), (424, 128)),
        bez((300, 182), (330, 140), (390, 118), (462, 158)),
        bez((404, 196), (434, 168), (466, 168), (486, 204)),
    ]
    for s in strands_dark:
        comp(im, mask_stroke(s, 7.0), color=(126, 142, 168), opacity=0.42, blur=1.2, clip=hair)
    strands_light = [
        bez((204, 196), (218, 150), (270, 108), (336, 96)),
        bez((262, 160), (292, 122), (352, 104), (412, 116)),
        bez((346, 130), (388, 112), (432, 130), (462, 164)),
        bez((316, 172), (352, 148), (398, 146), (434, 174)),
    ]
    for s in strands_light:
        comp(im, mask_stroke(s, 7.5), color=(255, 255, 255), opacity=0.62, blur=1.0, clip=hair)
    # crisp outer edge highlight
    comp(im, mask_stroke(hair_path[:120], 3.0), color=(255, 255, 255), opacity=0.55, blur=0.8, clip=hair)


def clip_ring(mask, width):
    """Return a mask that is only the inner border ring of `mask` (for subtle iris rims)."""
    a = np.asarray(mask, dtype=np.float32)
    im = Image.fromarray((a * 255).astype(np.uint8), "L")
    inner = im.filter(ImageFilter.MinFilter(int(width * SS) * 2 + 1))
    ring = np.clip(a - np.asarray(inner, dtype=np.float32), 0, 255).astype(np.uint8)
    return Image.fromarray(ring, "L")


def render(variant: str) -> Image.Image:
    im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    draw_body(im)
    draw_head(im, variant)
    return im.resize((W, H), Image.Resampling.LANCZOS)


def render_icon(normal: Image.Image) -> Image.Image:
    """Round app icon made from the head."""
    S = 256
    bg = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    # reuse designer: crop head and place on a rounded navy tile
    tile = Image.new("RGBA", (S * 3, S * 3), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    d.rounded_rectangle([0, 0, S * 3 - 1, S * 3 - 1], radius=170, fill=(10, 38, 92, 255))
    # radial glow
    glow = Image.new("RGBA", (S * 3, S * 3), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([-40, -20, S * 3 + 40, S * 3 + 60], fill=(56, 120, 240, 120))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    tile = Image.alpha_composite(tile, Image.composite(glow, Image.new("RGBA", tile.size, (0, 0, 0, 0)), tile.getchannel("A")))
    head = normal.crop((120, 40, 520, 560)).resize((int(S * 0.86 * 3), int(S * 0.86 * 3 / 0.8)), Image.Resampling.LANCZOS)
    # scale properly to fit tile
    hw, hh = head.size
    maxh = int(S * 3 * 0.92)
    scale = maxh / hh
    head = head.resize((int(hw * scale), maxh), Image.Resampling.LANCZOS)
    layer = Image.new("RGBA", tile.size, (0, 0, 0, 0))
    layer.paste(head, ((S * 3 - head.size[0]) // 2, S * 3 - head.size[1] + 6), head)
    out = Image.alpha_composite(tile, layer).resize((S, S), Image.Resampling.LANCZOS)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    variants = {}
    for v in ("normal", "blink", "happy"):
        print("drawing Bibi:", v)
        im = render(v)
        variants[v] = im
        p = OUT / f"bibi_{v}.png"
        im.save(p, optimize=True)
        print("  wrote", p.relative_to(ROOT), p.stat().st_size // 1024, "KB")
    icon = render_icon(variants["normal"])
    icon.save(OUT / "bibi_icon.png", optimize=True)
    print("  wrote bibi_icon.png")


if __name__ == "__main__":
    main()
