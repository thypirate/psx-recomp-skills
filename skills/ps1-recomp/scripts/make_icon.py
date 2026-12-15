#!/usr/bin/env python3
"""Draw a port's app icon (.ico, .png, .svg) from plain shapes: no logo, cover or other game art goes in.

Recomp catalog sites refuse projects that ship an official logo or box art, in the repository or in a release, and a
glyph cut out of the logo counts. This script reads no image: it draws a seven-segment glyph (the port's numeral,
or any of 0-9 A b C d E F H L P S U) inside a targeting reticle on a dark rounded square, with a glow, faint scan
lines and a thin rim, then exports:

  OUT/psxrecomp.ico   16, 24, 32, 48, 64, 128, 256 px; 16-24 px drop the reticle and use a bigger, bolder glyph;
                      each entry is the smaller of 32-bit PNG and 32-bit BMP; 128/256 px colour rounded to
                      multiples of 4 (alpha untouched)
  OUT/psxrecomp.png   512 px palette PNG with alpha (window icon; linuxdeploy rejects larger AppImage icons)
  OUT/psxrecomp.svg   wraps a 256 px palette PNG (the artwork is raster)
  --preview FILE      every shipped ICO size, decoded back, on a dark and a light strip

The output is the same on every run. Change the look with the colour options, --no-reticle and --slant.

usage (needs Pillow and imagequant; with uv: uv run --with pillow --with imagequant python -I make_icon.py ...):
  make_icon.py --glyph 2 --label "Game Name" --out assets [--preview icon-preview.png] \
      [--glow 70,255,80] [--rim 80,220,90] [--tint 20,70,40] [--face 214,255,218] [--slant 0.08] [--no-reticle]

Commit the outputs and an ICON_SOURCE.md that says the icon is drawn by this script and gives the command line.
"""
from __future__ import annotations

import argparse
import base64
import io
import math
import struct

from PIL import Image, ImageChops, ImageDraw, ImageFilter

N = 1024        # master size
SS = 4          # supersampling for the shapes
R = 0.19        # corner radius as a fraction of the size
POSTER_STEP = 4

# a top, b top right, c bottom right, d bottom, e bottom left, f top left, g middle
SEGMENTS = {
    "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
    "8": "abcdefg", "9": "abcdfg", "A": "abcefg", "b": "cdefg", "C": "adef", "d": "bcdeg", "E": "adefg",
    "F": "aefg", "H": "bcefg", "L": "def", "P": "abefg", "S": "afgcd", "U": "bcdef",
}


def ints(s: str, n: int) -> tuple[int, ...]:
    v = tuple(int(p) for p in s.split(","))
    if len(v) != n:
        raise argparse.ArgumentTypeError(f"expected {n} comma-separated integers: {s}")
    return v


def solid(color, mask):
    img = Image.new("RGBA", mask.size, (*color, 0)); img.putalpha(mask); return img


def glyph_mask(ch, w, h, t, gap, slant):
    """Seven-segment glyph, centred, as an L mask of N px. w, h, t (segment thickness), gap: fractions of N."""
    S = N * SS
    m = Image.new("L", (S, S), 0); dr = ImageDraw.Draw(m)
    w, h, t, gap = w * S, h * S, t * S, gap * S
    cx = cy = S / 2
    L, Rt, T, B = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2

    def hseg(x0, x1, y):
        k = t / 2
        return [(x0, y), (x0 + k, y - k), (x1 - k, y - k), (x1, y), (x1 - k, y + k), (x0 + k, y + k)]

    def vseg(x, y0, y1):
        k = t / 2
        return [(x, y0), (x + k, y0 + k), (x + k, y1 - k), (x, y1), (x - k, y1 - k), (x - k, y0 + k)]

    if ch == "1":  # a lone right-hand pair reads off-centre: put it on the centre line
        L = Rt = cx
    segs = {"a": hseg(L + gap, Rt - gap, T), "g": hseg(L + gap, Rt - gap, cy), "d": hseg(L + gap, Rt - gap, B),
            "f": vseg(L, T + gap, cy - gap), "b": vseg(Rt, T + gap, cy - gap),
            "e": vseg(L, cy + gap, B - gap), "c": vseg(Rt, cy + gap, B - gap)}
    for k in SEGMENTS[ch]:
        dr.polygon([(x - (y - cy) * slant, y) for x, y in segs[k]], fill=255)
    return m.resize((N, N), Image.LANCZOS)


def reticle_mask():
    S = N * SS
    m = Image.new("L", (S, S), 0); dr = ImageDraw.Draw(m)
    c, r, st, tick = S / 2, 0.355 * S, 0.022 * S, 0.085 * S
    dr.ellipse((c - r, c - r, c + r, c + r), outline=255, width=int(st))
    for ang in (0, 90, 180, 270):
        dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        dr.line([(c + dx * (r - tick * .55), c + dy * (r - tick * .55)),
                 (c + dx * (r + tick * .45), c + dy * (r + tick * .45))], fill=255, width=int(st))
    k, ln, o = 0.30 * S, 0.075 * S, st * 0.8
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = c + sx * k, c + sy * k
            xs, ys = sorted((x, x - sx * ln)), sorted((y, y - sy * ln))
            dr.rectangle((xs[0] - o / 2, y - o / 2, xs[1] + o / 2, y + o / 2), fill=255)
            dr.rectangle((x - o / 2, ys[0] - o / 2, x + o / 2, ys[1] + o / 2), fill=255)
    return m.resize((N, N), Image.LANCZOS)


def masters(a) -> tuple[Image.Image, Image.Image]:
    rounded = Image.new("L", (N, N), 0)
    ImageDraw.Draw(rounded).rounded_rectangle((0, 0, N - 1, N - 1), radius=int(N * R), fill=255)
    out = []
    for small in (False, True):
        img = Image.new("RGBA", (N, N), (8, 12, 18, 255))
        halo = Image.new("L", (N, N), 0)
        ImageDraw.Draw(halo).ellipse((N * .1, N * .1, N * .9, N * .9), fill=150)
        img.alpha_composite(solid(a.tint, halo.filter(ImageFilter.GaussianBlur(N * .12))))
        lines = Image.new("L", (N, N), 0); dl = ImageDraw.Draw(lines)
        for y in range(0, N, 12):
            dl.line([(0, y), (N, y)], fill=14, width=4)
        img.alpha_composite(solid((0, 0, 0), lines))
        if small:  # 16-24 px: no reticle, bigger and bolder glyph
            gm = glyph_mask(a.glyph, 0.44, 0.70, 0.15, 0.012, a.slant * 0.75)
        else:
            if a.reticle:
                img.alpha_composite(solid(a.rim, reticle_mask().point(lambda v: v * 150 // 255)))
            gm = glyph_mask(a.glyph, 0.34, 0.56, 0.088, 0.016, a.slant)
        glow = solid(a.glow, gm.filter(ImageFilter.GaussianBlur(N * .035)))
        img.alpha_composite(glow); img.alpha_composite(glow)
        img.alpha_composite(solid((0, 0, 0), gm.filter(ImageFilter.GaussianBlur(N * .01))), (6, 8))
        img.alpha_composite(solid(a.face, gm))
        rim = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        ImageDraw.Draw(rim).rounded_rectangle((6, 6, N - 7, N - 7), radius=int(N * R) - 6,
                                              outline=(*a.rim, 200), width=12)
        img.alpha_composite(rim)
        img.putalpha(ImageChops.multiply(img.getchannel("A"), rounded))
        out.append(img)
    return out[0], out[1]


def png_bytes(img):
    buf = io.BytesIO(); img.save(buf, "PNG", optimize=True, compress_level=9); return buf.getvalue()


def palette_png(img):
    import imagequant
    return png_bytes(imagequant.quantize_pil_image(img, dithering_level=1.0, max_colors=256))


def posterize(img, step):
    lut = [min(255, round(v / step) * step) for v in range(256)]
    r, g, b, al = img.split()
    return Image.merge("RGBA", (r.point(lut), g.point(lut), b.point(lut), al))


def bmp_entry(img):
    w, h = img.size
    hdr = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    px = b"".join(img.crop((0, y, w, y + 1)).tobytes("raw", "BGRA") for y in range(h - 1, -1, -1))
    stride = (w + 31) // 32 * 4
    alpha = img.getchannel("A")
    rows = []
    for y in range(h - 1, -1, -1):
        bits = bytearray(stride)
        for x in range(w):
            if alpha.getpixel((x, y)) == 0:
                bits[x // 8] |= 0x80 >> (x % 8)
        rows.append(bytes(bits))
    return hdr + px + b"".join(rows)


def write_ico(path, entries):
    out = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    blobs = []
    for n, data in entries:
        d = n if n < 256 else 0
        out += struct.pack("<BBBBHHII", d, d, 0, 0, 1, 32, len(data), offset)
        offset += len(data); blobs.append(data)
    with open(path, "wb") as f:
        f.write(out + b"".join(blobs))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glyph", required=True, choices=sorted(SEGMENTS), help="seven-segment glyph to draw")
    ap.add_argument("--slant", type=float, default=0.08, help="lean of the glyph (0 = upright)")
    ap.add_argument("--no-reticle", dest="reticle", action="store_false", help="leave out the targeting reticle")
    ap.add_argument("--face", type=lambda s: ints(s, 3), default=(214, 255, 218), help="glyph colour")
    ap.add_argument("--glow", type=lambda s: ints(s, 3), default=(70, 255, 80))
    ap.add_argument("--rim", type=lambda s: ints(s, 3), default=(80, 220, 90))
    ap.add_argument("--tint", type=lambda s: ints(s, 3), default=(20, 70, 40))
    ap.add_argument("--label", required=True, help="game name for the SVG's aria-label")
    ap.add_argument("--out", required=True, help="folder for psxrecomp.ico/.png/.svg")
    ap.add_argument("--preview", help="PNG sheet of the shipped sizes")
    a = ap.parse_args()

    navy, small = masters(a)

    def at(n):
        return (small if n <= 24 else navy).resize((n, n), Image.LANCZOS)

    with open(f"{a.out}/psxrecomp.png", "wb") as f:
        f.write(palette_png(at(512)))
    entries = []
    for n in (16, 24, 32, 48, 64, 128, 256):
        img = at(n)
        if n >= 128:
            img = posterize(img, POSTER_STEP)
        entries.append((n, min(png_bytes(img), bmp_entry(img), key=len)))
    write_ico(f"{a.out}/psxrecomp.ico", entries)
    b64 = base64.b64encode(palette_png(at(256))).decode()
    label = a.label.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
    with open(f"{a.out}/psxrecomp.svg", "w", encoding="utf-8") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                f'viewBox="0 0 512 512" role="img" aria-label="{label}">\n'
                '  <!-- Raster icon drawn from plain shapes; see assets/ICON_SOURCE.md. -->\n'
                f'  <image width="512" height="512" xlink:href="data:image/png;base64,{b64}"/>\n</svg>\n')

    if a.preview:
        ico = Image.open(f"{a.out}/psxrecomp.ico")
        show, pad = (16, 32, 64, 128, 256), 24
        wd = sum(show) + pad * (len(show) + 1); ht = 256 + 2 * pad
        sheet = Image.new("RGBA", (wd, ht * 2), (0, 0, 0, 255))
        for row, bg in enumerate([(32, 34, 40, 255), (236, 236, 236, 255)]):
            strip = Image.new("RGBA", (wd, ht), bg); x = pad
            for n in show:
                ico.size = (n, n)
                strip.alpha_composite(ico.copy().convert("RGBA"), (x, pad + (256 - n) // 2)); x += n + pad
            sheet.alpha_composite(strip, (0, row * ht))
        sheet.save(a.preview)


if __name__ == "__main__":
    main()
