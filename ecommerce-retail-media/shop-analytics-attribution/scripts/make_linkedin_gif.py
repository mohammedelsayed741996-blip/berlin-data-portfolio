"""Animated summary for a LinkedIn post (outputs/figures/linkedin_post.gif).

All numbers are read from outputs/, so the animation cannot drift from the README.
Run from the project folder:  python scripts/make_linkedin_gif.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

W = H = 800
S = 2      # draw at double size, then shrink for smooth edges
FONTS = Path("/usr/share/fonts/opentype/inter")
NAVY, PAPER, INK, MUTED, GRID = (16, 30, 58), (252, 252, 251), (25, 25, 25), (102, 102, 102), (230, 229, 225)
BLUE, ORANGE, YELLOW, GREY = (37, 125, 224), (244, 114, 48), (242, 166, 0), (185, 184, 180)
SUMMARY = json.loads(Path("outputs/summary.json").read_text())
PAGES = pd.read_csv("outputs/payment_pages_before_repair.csv")


def font(weight: str, size: int):
    p = FONTS / f"Inter-{weight}.otf"
    return ImageFont.truetype(str(p if p.exists() else "DejaVuSans.ttf"), size * S)


class Frame:
    def __init__(self, bg=PAPER):
        self.im = Image.new("RGB", (W * S, H * S), bg)
        self.d = ImageDraw.Draw(self.im)
        light = bg == NAVY
        self.text((48, 752), "Simulated shop · github.com/mohammedelsayed741996-blip", "Medium", 18, (170, 182, 205) if light else MUTED, "ls")

    def text(self, xy, s, weight, size, fill=INK, anchor="ls"):
        self.d.text((xy[0] * S, xy[1] * S), s, font=font(weight, size), fill=fill, anchor=anchor)

    def bar(self, x, y, w, h, fill):
        if w > 1:
            self.d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=5 * S, fill=fill)

    def dot(self, x, y, fill, r=11):
        self.d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=fill)

    def line(self, x0, x1, y, fill=GREY):
        self.d.line([x0 * S, y * S, x1 * S, y * S], fill=fill, width=4 * S)

    def done(self):
        return self.im.resize((W, H), Image.LANCZOS)


def ease(x):
    x = min(max(x, 0), 1)
    return 1 - (1 - x) ** 3


def hook():
    f = Frame(NAVY)
    for i, (s, c) in enumerate([("This shop's best", "white"), ("marketing channel", "white"), ("was a payment page.", YELLOW)]):
        f.text((48, 300 + i * 78), s, "ExtraBold", 60, c)
    f.text((48, 540), "At least that is what the", "Medium", 30, (205, 214, 232))
    f.text((48, 580), "last-click report said.", "Medium", 30, (205, 214, 232))
    return f.done()


def pages(t):
    f = Frame()
    f.text((48, 90), "Payment pages took the credit", "ExtraBold", 38)
    f.text((48, 126), "Last-click revenue by source, November, before the fix", "Medium", 21, MUTED)
    top = PAGES.revenue_net_kept.max()
    names = {"Payment pages": "PayPal + Klarna", "Paid Search Brand": "Brand search", "Organic Search": "Organic"}
    for i, r in enumerate(PAGES.head(7).itertuples()):
        y = 175 + i * 66
        w = 400 * r.revenue_net_kept / top * ease(t * 1.6 - i * 0.08)
        f.text((232, y + 30), names.get(r.channel_before_repair, r.channel_before_repair), "Medium", 22, INK, "rs")
        f.bar(248, y, w, 42, ORANGE if i == 0 else BLUE)
        if t > 0.75:
            f.text((258 + w, y + 30), f"€{r.revenue_net_kept / 1000:.1f}k", "SemiBold", 22)
    if t > 0.85:
        f.text((48, 695), f"{SUMMARY['payment_page_order_share']:.0%} of trackable orders came back from a payment page.", "SemiBold", 23)
    return f.done()


def roas(t):
    f = Frame()
    f.text((48, 90), "Then I checked the ads", "ExtraBold", 38)
    f.text((48, 126), "Revenue per euro of ad spend", "Medium", 21, MUTED)
    last, true = SUMMARY["roas_last_click"], SUMMARY["roas_true"]
    order = sorted(true, key=lambda c: -true[c])
    x = lambda v: 304 + v * 52
    f.dot(60, 170, ORANGE)
    f.text((80, 178), "Last click says", "Medium", 21)
    f.dot(270, 170, BLUE)
    f.text((290, 178), "Ads really caused", "Medium", 21)
    for i, c in enumerate(order):
        y = 240 + i * 74
        a, b = last[c], true[c]
        now = a + (b - a) * ease((t - 0.25) * 1.8)
        f.text((232, y + 8), c.replace("Paid ", ""), "Medium", 22, INK, "rs")
        f.line(x(min(a, now)), x(max(a, now)), y)
        f.dot(x(a), y, ORANGE)
        if t > 0.25:
            f.dot(x(now), y, BLUE)
        if t > 0.9:
            hi, lo = max(a, b), min(a, b)
            f.text((x(hi) + 20, y + 8), f"{hi:.2f}", "SemiBold", 21)
            f.text((x(lo) - 20, y + 8), f"{lo:.2f}", "SemiBold", 21, INK, "rs")
    return f.done()


def closing():
    f = Frame(NAVY)
    f.text((48, 230), f"{SUMMARY['misplaced_credit_mean']['last_click']:.0%}", "ExtraBold", 130, YELLOW)
    for i, s in enumerate(["of the ad credit sat on", "the wrong channel."]):
        f.text((48, 310 + i * 50), s, "Bold", 40, "white")
    for i, s in enumerate([f"{SUMMARY['events'] / 1000:.0f}k GA4-style events", "dbt models in BigQuery SQL", "7 attribution models against a known truth"]):
        f.text((48, 480 + i * 44), s, "Medium", 27, (205, 214, 232))
    return f.done()


def main() -> None:
    frames, ms = [hook()], [2600]
    for scene, hold in ((pages, 3400), (roas, 4200)):
        for i in range(24):
            frames.append(scene(i / 23))
            ms.append(60)
        ms[-1] = hold
    frames.append(closing())
    ms.append(3600)
    pal = [f.quantize(96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    out = Path("outputs/figures/linkedin_post.gif")
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=ms, loop=0, disposal=1)
    print(out, f"{out.stat().st_size / 1e6:.2f} MB, {sum(ms) / 1000:.0f} s")
    sheet = Image.new("RGB", (W * 2, H * 2))
    for k, i in enumerate((0, 24, 48, 49)):
        sheet.paste(frames[i], ((k % 2) * W, (k // 2) * H))
    Path("workdir").mkdir(exist_ok=True)
    sheet.save("workdir/gif_check.png")


if __name__ == "__main__":
    main()
