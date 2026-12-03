"""Draws the two demo notebook pages and saves the matching transcription.

The JSON next to each picture is what the vision model returns for that page
(question, each line exactly as written, and a hidden teacher note). It lets the
demo run with no API key; with a key, the app can read the picture live instead.

    python samples/make_samples.py
"""

import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
OUT_IMG = HERE.parent / "static" / "samples"

SAMPLES = {
    "1_riya_quadratic": {
        "title": "Riya - quadratic by splitting the middle term",
        "header": "Q3. Solve by factorisation:  2x² - 7x + 3 = 0",
        "written": ["2x² - 7x + 3 = 0", "2x² - 6x - x + 3 = 0", "2x(x - 3) - 1(x + 3) = 0",
                    "(2x - 1)(x + 3) = 0", "x = 1/2 ,  x = -3"],
        "reading": {
            "question": "Solve by factorisation: 2x^2 - 7x + 3 = 0",
            "question_math": "2x^2 - 7x + 3 = 0",
            "variable": "x",
            "lines": ["2x^2 - 7x + 3 = 0", "2x^2 - 6x - x + 3 = 0", "2x(x - 3) - 1(x + 3) = 0",
                      "(2x - 1)(x + 3) = 0", "x = 1/2, x = -3"],
            "first_wrong_guess": 3,
            "teacher_note": {
                "what_went_wrong": "Taking -1 common from (-x + 3) she wrote (x + 3) instead of (x - 3).",
                "misconception": "sign inside the bracket when taking a negative number common",
                "correct_line": "2x(x - 3) - 1(x - 3) = 0",
            },
        },
    },
    "2_arjun_linear": {
        "title": "Arjun - linear equation with brackets",
        "header": "Q1. Solve:  5x - 3(x - 4) = 20",
        "written": ["5x - 3(x - 4) = 20", "5x - 3x - 12 = 20", "2x - 12 = 20", "2x = 32", "x = 16"],
        "reading": {
            "question": "Solve: 5x - 3(x - 4) = 20",
            "question_math": "5x - 3(x - 4) = 20",
            "variable": "x",
            "lines": ["5x - 3(x - 4) = 20", "5x - 3x - 12 = 20", "2x - 12 = 20", "2x = 32", "x = 16"],
            "first_wrong_guess": 2,
            "teacher_note": {
                "what_went_wrong": "-3 times -4 was written as -12 instead of +12.",
                "misconception": "negative times negative when opening brackets",
                "correct_line": "5x - 3x + 12 = 20",
            },
        },
    },
}


def font(size):
    for name in ("C:/Windows/Fonts/Inkfree.ttf", "C:/Windows/Fonts/comic.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def draw_page(header, lines, path, seed):
    rnd = random.Random(seed)
    W, H, gap, top = 1100, 620, 72, 150
    img = Image.new("RGB", (W, H), (250, 248, 240))
    d = ImageDraw.Draw(img)
    for y in range(top - 40, H, gap):                      # ruled lines
        d.line([(0, y), (W, y)], fill=(170, 200, 230), width=2)
    d.line([(110, 0), (110, H)], fill=(230, 140, 140), width=3)   # margin
    d.text((140, 50), header, font=font(46), fill=(30, 30, 40))
    ink = (25, 45, 140)
    f = font(50)
    for i, t in enumerate(lines):
        x = 150 + rnd.randint(-6, 10)
        y = top + i * gap + 6 + rnd.randint(-4, 4)
        d.text((x, y), t, font=f, fill=ink)
    img = img.rotate(rnd.uniform(-1.2, 1.2), expand=False, fillcolor=(235, 233, 225))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    img.save(path)


if __name__ == "__main__":
    OUT_IMG.mkdir(parents=True, exist_ok=True)
    for i, (sid, s) in enumerate(SAMPLES.items()):
        draw_page(s["header"], s["written"], OUT_IMG / f"{sid}.png", seed=i + 7)
        (HERE / f"{sid}.json").write_text(
            json.dumps({"title": s["title"], "reading": s["reading"]}, indent=2, ensure_ascii=False),
            encoding="utf-8")
        print("wrote", sid)
