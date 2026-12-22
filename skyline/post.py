"""Finish the Blender frames: bloom, HUD with the stats, CV-style detection boxes, rounded corners.

usage: python post.py DATA.json FRAMES_DIR OUT.webp [--still OUT.png]
"""
import argparse
import datetime as dt
import glob
import json
import math
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = lambda name, size: ImageFont.truetype(os.path.join(HERE, "fonts", name), size)
# Sizes are for a 1120 px image shown ~600 px wide on the profile, so small text stays legible.
F_BIG = FONT("Unbounded-Black.ttf", 40)
F_NUM = FONT("Unbounded-Black.ttf", 26)
F_TAG = FONT("JetBrainsMono-Bold.ttf", 17)
F_LBL = FONT("JetBrainsMono-Bold.ttf", 16)
F_SMALL = FONT("JetBrainsMono-Medium.ttf", 16)

EMERALD = (0, 214, 110)
AMBER = (255, 138, 28)
INK = (4, 18, 11)
WHITE = (236, 239, 245)
MUTED = (126, 140, 164)
DIM = (106, 120, 145)   # 4.7:1 on the dark floor; (92, 104, 126) was 3.7:1, under WCAG AA


def glow(img, strength=0.85, k1=7, k2=35):
    """Bloom only saturated, bright pixels (the emissive roofs, trim and sparks)."""
    h, w = img.shape[:2]
    small = cv2.resize(img, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    mask = cv2.inRange(cv2.cvtColor(small, cv2.COLOR_BGR2HSV), (0, 70, 120), (180, 255, 255))
    bright = cv2.bitwise_and(small, small, mask=mask)
    bl = cv2.addWeighted(cv2.GaussianBlur(bright, (k1, k1), 0), 0.5, cv2.GaussianBlur(bright, (k2, k2), 0), 0.9, 0)
    return cv2.addWeighted(img, 1.0, cv2.resize(bl, (w, h), interpolation=cv2.INTER_LINEAR), strength, 0)


def vignette(h, w, amount=0.36):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = ((x - w / 2) / (w / 2)) ** 2 * 0.8 + ((y - h / 2) / (h / 2)) ** 2 * 0.55
    return (np.clip(1 - amount * d, 0, 1) * 255).astype(np.uint8)


def rounded_alpha(h, w, r):
    a = np.zeros((h * 4, w * 4), np.uint8)
    R = r * 4
    cv2.rectangle(a, (R, 0), (w * 4 - R, h * 4), 255, -1)
    cv2.rectangle(a, (0, R), (w * 4, h * 4 - R), 255, -1)
    for cx, cy in ((R, R), (w * 4 - R, R), (R, h * 4 - R), (w * 4 - R, h * 4 - R)):
        cv2.circle(a, (cx, cy), R, 255, -1)
    return cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)


def tag_size(draw, text, font=F_TAG, pad=(8, 4)):
    l, t, r, b = draw.textbbox((0, 0), text, font=font)
    return r - l + 2 * pad[0], font.size * 0.92 + 2 * pad[1]


def tag(draw, x, y, text, bg, fg=INK, font=F_TAG, pad=(8, 4), anchor="ls", bounds=None):
    """Filled label like a detector's class tag; (x, y) is its bottom-left (or bottom-right with anchor rs).
    Returns the drawn rectangle, kept inside `bounds` (width) when given."""
    w, h = tag_size(draw, text, font, pad)
    if anchor == "rs":
        x -= w
    if bounds:
        x = min(max(x, 12), bounds - 12 - w)
    draw.rectangle((x, y - h, x + w, y), fill=bg)
    draw.text((x + pad[0], y - pad[1]), text, font=font, fill=fg, anchor="ls")
    return x, y - h, x + w, y


def brackets(draw, box, color, length=13, width=2, pad=7):
    x0, y0, x1, y1 = box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad
    for cx, sx in ((x0, 1), (x1, -1)):
        for cy, sy in ((y0, 1), (y1, -1)):
            draw.line([(cx, cy + sy * length), (cx, cy), (cx + sx * length, cy)], fill=color, width=width)
    draw.rectangle((x0, y0, x1, y1), outline=(*color[:3], 70), width=1)
    return x0, y0, x1, y1


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def static_hud(size, data):
    W, H = size
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # soft dark band under the stats so they stay legible over floor reflections
    band = np.zeros((H, W), np.uint8)
    ys = np.arange(H)
    band[:] = (np.clip((ys - (H - 150)) / 90, 0, 1) * 150).astype(np.uint8)[:, None]
    layer.putalpha(Image.fromarray(band))
    d = ImageDraw.Draw(layer)
    # left: total
    tag(d, 32, H - 74, "contributions · last 12 months", EMERALD)
    d.text((30, H - 26), f"{data['total_last_year']:,}", font=F_BIG, fill=WHITE, anchor="ls")
    # right: streaks
    x = W - 32
    blocks = [("current streak", plural(data["current_streak"], "day")),
              ("longest streak" + (" · 12 mo" if data.get("longest_streak_scope") == "last-year" else ""),
               plural(data["longest_streak"], "day"))]
    for label, value in blocks:
        wl = d.textlength(label.upper(), font=F_LBL)
        wv = d.textlength(value, font=F_NUM)
        bw = max(wl, wv)
        d.text((x - bw, H - 62), label.upper(), font=F_LBL, fill=MUTED, anchor="ls")
        d.text((x - bw, H - 30), value, font=F_NUM, fill=WHITE, anchor="ls")
        x -= bw + 44
    # centre: freshness
    when = dt.date.fromisoformat(data["today"]).strftime("%-d %b %Y")
    d.text((W / 2, H - 22), f"updated {when}", font=F_SMALL, fill=DIM, anchor="ms")
    return layer


def frame_overlay(size, data, proj, phase):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pulse = 0.78 + 0.22 * math.sin(phase)
    # month labels under the plinth edge
    last_x = -99
    for name, x, y in proj["months"]:
        if x - last_x < 40 or not (16 < x < size[0] - 16):
            continue
        d.text((x, y + 20), name, font=F_SMALL, fill=(*MUTED, 210), anchor="ms")
        last_x = x
    # detections
    peak = data["peak"]
    pdate = dt.date.fromisoformat(peak["date"]).strftime("%b %-d")
    amber = tuple(int(c * pulse) for c in AMBER) + (255,)
    x0, y0, _, _ = brackets(d, proj["peak"], amber)
    peak_tag = tag(d, x0, y0 - 3, f"peak_day {peak['count']} · {pdate}", amber, bounds=size[0])
    today_count = data["days"][-1]["count"]
    if data["today"] != peak["date"] and today_count > 0:
        green = tuple(int(c * pulse) for c in EMERALD) + (255,)
        bx0, by0, bx1, by1 = brackets(d, proj["today"], green, length=10, pad=6)
        text = f"today {today_count}"
        w, h = tag_size(d, text)
        y = by0 - 3
        overlaps = not (bx1 - w > peak_tag[2] or bx1 < peak_tag[0] or y < peak_tag[1] or y - h > peak_tag[3])
        tag(d, bx1, by1 + h + 3 if overlaps else y, text, green, anchor="rs", bounds=size[0])
    return layer


def finish(frame_bgr, alpha, vig, hud, overlay):
    img = glow(frame_bgr)
    img = cv2.multiply(img, cv2.merge([vig] * 3), scale=1 / 255.0)
    im = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).convert("RGBA")
    im.alpha_composite(hud)
    im.alpha_composite(overlay)
    arr = np.array(im)
    # hairline border, then rounded corners
    h, w = alpha.shape
    inner = np.zeros_like(alpha)
    inner[1:-1, 1:-1] = rounded_alpha(h - 2, w - 2, 21)
    edge = (np.clip(alpha.astype(np.int16) - inner, 0, 255).astype(np.float32) / 255 * (30 / 255))[:, :, None]
    arr[:, :, :3] = (arr[:, :, :3] * (1 - edge) + 255 * edge).astype(np.uint8)
    arr[:, :, 3] = alpha
    return Image.fromarray(arr)


def check(frames, size):
    """Fail loudly if the render came out dead.

    fetch.py guards the numbers; nothing guarded the picture. If a Blender upgrade broke a
    material or the camera, post.py would composite black frames and the workflow would
    force-push them over a good image, reporting success. Measured on a real render: the
    skyline half is 0.37 lit and a quarter-turn moves 13 levels; with the 3D pass dead only
    the HUD survives, leaving that half at 0.000.
    """
    W, H = size
    first = np.asarray(frames[0].convert("RGB"))
    lit = (first[: H // 2].max(axis=2) > 12).mean()
    if lit < 0.05:
        raise RuntimeError(f"the skyline half of the frame is empty ({lit:.3f} lit): the 3D render failed")
    if len(frames) > 2:
        ref = first.astype(np.int16)
        moved = max(np.abs(np.asarray(f.convert("RGB")).astype(np.int16) - ref).mean()
                    for f in (frames[len(frames) // 4], frames[len(frames) // 2], frames[-1]))
        if moved < 1.0:
            raise RuntimeError(f"every frame is identical ({moved:.2f} mean difference): the animation did not run")


def verify_written(path, frames, size):
    """Re-open what was just written.

    check() inspects frames in memory; this inspects the file, so a truncated or corrupt
    encode fails the run instead of being force-pushed over a good image. Measured: Pillow
    raises on open() for both a truncated file and one with corrupt later frames, so today
    that call alone is what catches it. The seek is kept so the check states its intent —
    that the file decodes end to end — rather than resting on open() staying eager.
    """
    with Image.open(path) as im:
        if im.size != tuple(size):
            raise RuntimeError(f"{path}: wrote {im.size}, expected {tuple(size)}")
        n = getattr(im, "n_frames", 1)
        if n != len(frames):
            raise RuntimeError(f"{path}: wrote {n} frames, expected {len(frames)}")
        im.seek(n - 1)
        im.convert("RGB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("frames")
    ap.add_argument("out")
    ap.add_argument("--still")
    ap.add_argument("--still-webp", help="single-frame WebP for prefers-reduced-motion")
    ap.add_argument("--quality", type=int, default=82)
    a = ap.parse_args()
    data = json.load(open(a.data))
    proj = json.load(open(os.path.join(a.frames, "projections.json")))
    files = sorted(glob.glob(os.path.join(a.frames, "f_*.png")))
    W, H = proj["size"]
    alpha, vig, hud = rounded_alpha(H, W, 22), vignette(H, W), static_hud((W, H), data)
    n = max(len(proj["frames"]), 1)
    frames = []
    for f in files:
        i = int(os.path.basename(f)[2:5])
        phase = 2 * math.pi * 2 * i / max(n, 48)
        frames.append(finish(cv2.imread(f), alpha, vig, hud, frame_overlay((W, H), data, proj["frames"][str(i)], phase)))
    check(frames, (W, H))
    if a.still:
        frames[0].save(a.still)
        verify_written(a.still, frames[:1], (W, H))
    if a.still_webp:
        frames[0].save(a.still_webp, quality=88, method=6)
        verify_written(a.still_webp, frames[:1], (W, H))
    frames[0].save(a.out, save_all=True, append_images=frames[1:], duration=67, loop=0,
                   quality=a.quality, method=4, minimize_size=True)
    verify_written(a.out, frames, (W, H))
    for f in (a.out, a.still, a.still_webp):
        if f:
            print(f, os.path.getsize(f) // 1024, "KB")


if __name__ == "__main__":
    main()
