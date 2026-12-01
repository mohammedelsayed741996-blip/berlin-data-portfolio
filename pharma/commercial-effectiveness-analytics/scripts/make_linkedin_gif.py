"""Animated summary for a LinkedIn post (outputs/figures/linkedin_post.gif). Numbers come from outputs/results.json.

Run from the project folder:  PYTHONPATH=src python scripts/make_linkedin_gif.py
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from commex.config import OUTPUTS

W = H = 800
FONT_DIR = Path("/usr/share/fonts/opentype/inter")
NAVY, INK, PAPER, MUTED, LINE = (16, 30, 58), (11, 11, 11), (252, 252, 251), (82, 81, 78), (228, 227, 223)
BLUE, ORANGE, GREEN, YELLOW, AMBER = (42, 120, 214), (235, 104, 52), (27, 175, 122), (237, 161, 0), (255, 246, 224)
WHITE, CARD, USER = (255, 255, 255), (244, 243, 240), (226, 236, 250)


def font(w, s):
    p = FONT_DIR / f"Inter-{w}.otf"
    return ImageFont.truetype(str(p if p.exists() else "DejaVuSans.ttf"), s)


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def mix(c, bg, a):
    return tuple(int(c[k] * a + bg[k] * (1 - a)) for k in range(3))


def frame(bg=PAPER):
    im = Image.new("RGB", (W, H), bg)
    return im, ImageDraw.Draw(im)


def footer(d, light=False):
    d.text((40, H - 40), "Fictional company, synthetic data · github.com/mohammedelsayed741996-blip", font=font("Medium", 17),
           fill=(180, 190, 210) if light else MUTED, anchor="ls")


def bubble(d, x, y, w, text, fill, f, color=INK, width=40):
    lines = textwrap.wrap(text, width)
    h = 24 + 30 * len(lines)
    d.rounded_rectangle((x, y, x + w, y + h), 16, fill=fill)
    for i, ln in enumerate(lines):
        d.text((x + 18, y + 14 + 30 * i), ln, font=f, fill=color)
    return y + h





PURPLE = (138, 92, 209)


def scene_title(n=28):
    out = []
    for i in range(n):
        im, d = frame(NAVY)
        a = ease(i / 8)
        for k, (txt, col) in enumerate([("Which doctors does", WHITE), ("the field force visit?", WHITE), ("Not the right ones.", YELLOW)]):
            d.text((60, 220 + 64 * k), txt, font=font("ExtraBold", 46), fill=mix(col, NAVY, a))
        b = ease((i - 10) / 8)
        d.text((60, 470), "Segmentation, territories and AI in pharma sales,", font=font("Medium", 25), fill=mix((200, 205, 215), NAVY, b))
        d.text((60, 506), "on synthetic, pseudonymous data.", font=font("Medium", 25), fill=mix((200, 205, 215), NAVY, b))
        footer(d, light=True)
        out.append(im)
    return out


def scene_alloc(al, n=52):
    out = []
    for i in range(n):
        im, d = frame()
        d.text((40, 44), "Potential vs calls", font=font("ExtraBold", 36), fill=INK)
        d.text((40, 98), "Share of patients (grey) and share of calls made (orange)", font=font("Medium", 21), fill=MUTED)
        for k, r in enumerate(al):
            a = ease((i - k * 4) / 8)
            y = 170 + k * 110
            d.text((40, y), f"Segment {r['segment']}", font=font("SemiBold", 24), fill=mix(INK, PAPER, a))
            for j, (key, col) in enumerate([("share_of_patients", (154, 152, 147)), ("share_of_calls_actual", ORANGE)]):
                w = int(560 * r[key] * 1.6 * a)
                d.rounded_rectangle((200, y + 4 + j * 36, 200 + max(w, 4), y + 30 + j * 36), 6, fill=mix(col, PAPER, a))
                d.text((210 + w, y + 17 + j * 36), f"{r[key]:.0%}", font=font("Bold", 20), fill=mix(INK, PAPER, a), anchor="lm")
        e = ease((i - 30) / 8)
        d.text((40, 620), "17% of calls go to doctors with no call plan.", font=font("SemiBold", 24), fill=mix(INK, PAPER, e))
        d.text((40, 656), "Top-potential doctors get barely more than anyone.", font=font("Medium", 22), fill=mix(MUTED, PAPER, e))
        footer(d)
        out.append(im)
    return out


def scene_terr(t, n=50):
    out = []
    for i in range(n):
        im, d = frame()
        d.text((40, 44), "Fair territories", font=font("ExtraBold", 36), fill=INK)
        d.text((40, 98), "Planned workload per representative, 24 territories", font=font("Medium", 21), fill=MUTED)
        a, e, f = ease(i / 8), ease((i - 12) / 8), ease((i - 26) / 8)
        d.text((40, 170), "Busiest vs quietest territory", font=font("Medium", 24), fill=mix(MUTED, PAPER, a))
        d.text((40, 210), f"{t['max_min_ratio_before']:.0f}x", font=font("ExtraBold", 60), fill=mix(ORANGE, PAPER, a))
        d.text((240, 230), "->", font=font("ExtraBold", 40), fill=mix(MUTED, PAPER, e))
        d.text((330, 210), f"{t['max_min_ratio_after']:.1f}x", font=font("ExtraBold", 60), fill=mix(GREEN, PAPER, e))
        d.text((40, 330), "Every rep within 10% of the regional mean", font=font("SemiBold", 24), fill=mix(INK, PAPER, e))
        d.text((40, 420), "The price:", font=font("SemiBold", 24), fill=mix(INK, PAPER, f))
        d.text((40, 462), f"{t['bricks_moved']} of 420 bricks move,", font=font("Medium", 23), fill=mix(MUTED, PAPER, f))
        d.text((40, 498), f"{t['hcps_changing_rep']:,} doctors get a new representative,", font=font("Medium", 23), fill=mix(MUTED, PAPER, f))
        d.text((40, 534), f"travel rises from {t['mean_km_before']:.0f} to {t['mean_km_after']:.0f} km.", font=font("Medium", 23), fill=mix(MUTED, PAPER, f))
        footer(d)
        out.append(im)
    return out


def scene_response(r, n=44):
    out = []
    for i in range(n):
        im, d = frame()
        d.text((40, 44), "Do calls move share?", font=font("ExtraBold", 36), fill=INK)
        d.text((40, 98), "Share points per log unit of call intensity", font=font("Medium", 21), fill=MUTED)
        rows = [("Simple regression", r["pooled_beta"] * 100, ORANGE), ("With brick and month effects", r["fe_beta"] * 100, BLUE), ("Built into the data", 3.5, (154, 152, 147))]
        for k, (lab, v, col) in enumerate(rows):
            a = ease((i - k * 5) / 8)
            y = 180 + k * 100
            d.text((40, y), lab, font=font("SemiBold", 23), fill=mix(INK, PAPER, a))
            w = int(80 * v * a)
            d.rounded_rectangle((40, y + 40, 40 + max(w, 4), y + 72), 8, fill=mix(col, PAPER, a))
            d.text((52 + w, y + 56), f"{v:.2f}", font=font("Bold", 22), fill=mix(INK, PAPER, a), anchor="lm")
        e = ease((i - 22) / 8)
        d.text((40, 520), "The naive number nearly doubles the effect,", font=font("Medium", 23), fill=mix(MUTED, PAPER, e))
        d.text((40, 556), "because calls and share both rose over time.", font=font("Medium", 23), fill=mix(MUTED, PAPER, e))
        footer(d)
        out.append(im)
    return out


def scene_llm(c, m, n=50):
    out = []
    for i in range(n):
        im, d = frame()
        d.text((40, 44), "Call notes into the CRM", font=font("ExtraBold", 36), fill=INK)
        d.text((40, 98), "Keyword rules, all fields right", font=font("Medium", 21), fill=MUTED)
        a, e, f = ease(i / 8), ease((i - 10) / 8), ease((i - 24) / 8)
        d.text((40, 160), "Notes in the expected wording", font=font("Medium", 23), fill=mix(MUTED, PAPER, a))
        d.text((40, 196), f"{c['all_fields']:.0%}", font=font("ExtraBold", 56), fill=mix(GREEN, PAPER, a))
        d.text((40, 300), "Notes the way reps type: \"Pat. klagt über Brechreiz\"", font=font("Medium", 23), fill=mix(MUTED, PAPER, e))
        d.text((40, 336), f"{m['all_fields']:.0%}", font=font("ExtraBold", 56), fill=mix(ORANGE, PAPER, e))
        d.text((40, 450), f"{m['adverse_events_missed']} possible adverse events missed.", font=font("ExtraBold", 28), fill=mix(INK, PAPER, f))
        d.text((40, 496), "Each must reach drug safety within 24 hours,", font=font("Medium", 23), fill=mix(MUTED, PAPER, f))
        d.text((40, 532), "so any LLM has to miss zero before it ships.", font=font("Medium", 23), fill=mix(MUTED, PAPER, f))
        footer(d)
        out.append(im)
    return out


def scene_end(n=40):
    out = []
    for i in range(n):
        im, d = frame(NAVY)
        a = ease(i / 8)
        d.text((60, 140), "Commercial effectiveness", font=font("ExtraBold", 48), fill=mix(WHITE, NAVY, a))
        items = ["Potential x adoption segmentation", "Territory KPIs in SQL and Power BI", "Territory alignment with a disruption trade-off",
                 "Call response with fixed effects", "German prompts with a compliance check", "Privacy: pseudonymous IDs, brick-level sales"]
        for k, t in enumerate(items):
            b = ease((i - 4 - k * 2) / 5)
            d.ellipse((62, 254 + k * 50, 74, 266 + k * 50), fill=mix(YELLOW, NAVY, b))
            d.text((92, 260 + k * 50), t, font=font("Medium", 24), fill=mix((215, 215, 215), NAVY, b), anchor="lm")
        e = ease((i - 18) / 6)
        d.text((60, 640), "Code and Colab notebooks:", font=font("Medium", 22), fill=mix((200, 200, 200), NAVY, e))
        d.text((60, 676), "github.com/mohammedelsayed741996-blip/", font=font("Bold", 25), fill=mix(YELLOW, NAVY, e))
        d.text((60, 710), "berlin-data-portfolio", font=font("Bold", 25), fill=mix(YELLOW, NAVY, e))
        out.append(im)
    return out


def main():
    r = json.loads((OUTPUTS / "results.json").read_text())
    frames = (scene_title() + scene_alloc(r["call_allocation"]) + scene_terr(r["territory"]) + scene_response(r["response"])
              + scene_llm(r["llm_baseline"]["clean_notes"], r["llm_baseline"]["messy_notes"]) + scene_end())
    path = OUTPUTS / "figures" / "linkedin_post.gif"
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=64) for f in frames]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=90, loop=0, optimize=True, disposal=1)
    print(f"{path} {len(frames)} frames, {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
