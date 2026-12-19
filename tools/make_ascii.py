# Turn a photo into ASCII art: python tools/make_ascii.py <photo> <font.woff2> > card/ascii.txt

import argparse
import io
import sys

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

CELL_W, CELL_H = 12, 25
CHARS = [chr(c) for c in range(32, 127)]


def load_font(path, size):
    font = TTFont(path)
    font.flavor = None
    buf = io.BytesIO()
    font.save(buf)
    buf.seek(0)
    return ImageFont.truetype(buf, size)


def glyph_stack(font, chars):
    ascent, _ = font.getmetrics()
    maps = []
    for ch in chars:
        img = Image.new("L", (CELL_W, CELL_H), 0)
        ImageDraw.Draw(img).text((0, CELL_H * 0.8 - ascent), ch, fill=255, font=font)
        maps.append(np.asarray(img, dtype=np.float32) / 255.0)
    return np.stack(maps)


def blur(a, radius):
    x = np.arange(-int(radius * 3), int(radius * 3) + 1)
    k = np.exp(-(x ** 2) / (2 * radius ** 2))
    k /= k.sum()
    pad = len(x) // 2
    a = np.pad(a, pad, mode="reflect")
    a = np.apply_along_axis(lambda m: np.convolve(m, k, mode="same"), 0, a)
    a = np.apply_along_axis(lambda m: np.convolve(m, k, mode="same"), 1, a)
    return a[pad:-pad, pad:-pad].astype(np.float32)


def darkness(photo, cols, rows, crop, floor, gamma, local, radius, levels=None, median=0):
    img = Image.open(photo).convert("L")
    w, h = img.size
    cut = int(w * crop)
    img = ImageOps.autocontrast(img.crop((cut, 0, w - cut, h)), cutoff=1)
    if median:
        img = img.filter(ImageFilter.MedianFilter(median))
    img = img.resize((cols * CELL_W, rows * CELL_H), Image.LANCZOS)
    lum = np.asarray(img, dtype=np.float32) / 255.0
    mean = blur(lum, radius)
    std = np.sqrt(np.maximum(blur((lum - mean) ** 2, radius), 0.0)) + 0.04
    contrast = 1.0 / (1.0 + np.exp(-1.6 * (lum - mean) / std))
    bright = local * contrast + (1.0 - local) * lum
    if levels:
        xs, ys = zip(*levels)
        return np.interp(bright * 255.0, xs, ys).astype(np.float32)
    dark = 1.0 - bright
    return np.clip((dark - floor) / (1.0 - floor), 0.0, 1.0) ** gamma


def convert(dark, glyphs, chars, cols, rows, gain, tone_w, shape_w):
    means = glyphs.mean(axis=(1, 2))
    stds = glyphs.std(axis=(1, 2)) + 1e-6
    zs = (glyphs - means[:, None, None]) / stds[:, None, None]
    lines = []
    for r in range(rows):
        row = []
        for c in range(cols):
            block = dark[r * CELL_H:(r + 1) * CELL_H, c * CELL_W:(c + 1) * CELL_W]
            bm, bs = block.mean(), block.std()
            score = tone_w * ((means - bm * gain) / gain) ** 2
            if bs > 0.02:
                corr = (zs * ((block - bm) / bs)).mean(axis=(1, 2))
                score += shape_w * min(1.0, bs / 0.12) * (1.0 - corr)
            row.append(chars[int(score.argmin())])
        lines.append("".join(row).rstrip())
    return lines


def main():
    p = argparse.ArgumentParser()
    p.add_argument("photo")
    p.add_argument("font")
    p.add_argument("--cols", type=int, default=48)
    p.add_argument("--rows", type=int, default=24)
    p.add_argument("--crop", type=float, default=0.02)
    p.add_argument("--floor", type=float, default=0.18)
    p.add_argument("--gamma", type=float, default=1.0)
    p.add_argument("--gain", type=float, default=0.4)
    p.add_argument("--tone", type=float, default=6.0)
    p.add_argument("--shape", type=float, default=0.6)
    p.add_argument("--local", type=float, default=0.6)
    p.add_argument("--radius", type=float, default=18)
    p.add_argument("--median", type=int, default=0)
    p.add_argument("--chars", default="".join(CHARS))
    p.add_argument("--levels", default="", help="lum:dark pairs, e.g. 0:1,20:0.9,30:0.4")
    a = p.parse_args()

    chars = list(dict.fromkeys(" " + a.chars))
    glyphs = glyph_stack(load_font(a.font, 20), chars)
    levels = [tuple(map(float, x.split(":"))) for x in a.levels.split(",")] if a.levels else None
    dark = darkness(a.photo, a.cols, a.rows, a.crop, a.floor, a.gamma, a.local, a.radius, levels, a.median)
    lines = convert(dark, glyphs, chars, a.cols, a.rows, a.gain, a.tone, a.shape)
    sys.stdout.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
