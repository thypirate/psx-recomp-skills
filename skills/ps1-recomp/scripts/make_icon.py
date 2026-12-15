#!/usr/bin/env python3
"""Build a port's app icon (.ico, .png, .svg) from one glyph of the game's official logo.

The glyph (a numeral for a sequel, else the first letter of the wordmark) is keyed out of a transparent logo PNG by
alpha and colour, placed on a dark rounded square with a coloured glow and a thin rim, and exported:

  OUT/psxrecomp.ico   16, 24, 32, 48, 64, 128, 256 px; 16-24 px use a bolder glyph; each entry is the smaller of
                      32-bit PNG and 32-bit BMP; 128/256 px colour rounded to multiples of 4 (alpha untouched)
  OUT/psxrecomp.png   512 px palette PNG with alpha (window icon; linuxdeploy rejects larger AppImage icons)
  OUT/psxrecomp.svg   wraps a 256 px palette PNG (the artwork is raster)
  --preview FILE      every shipped ICO size, decoded back, on a dark and a light strip

Keying, per pixel of the --box crop:
  - rows in --band (an element that crosses the glyph, such as a syringe or a bullet trail): kept when alpha >= 100
    and the column is inside --span, so the crossing stays inside the glyph's width;
  - other rows: kept when alpha >= 200 and saturation < --sat, or < --bright-sat when value > 0.6 (pale tinted
    pixels are glow, not the white outline);
  then a 3 px median, a 3 px closing, and only the largest 4-connected region is kept (drops specks of background
  art). Check the preview zoomed in: a stray speck or a hole means the thresholds or the box need adjusting.

usage (needs Pillow and imagequant; with uv: uv run --with pillow --with imagequant python -I make_icon.py ...):
  make_icon.py LOGO.png --box X0,Y0,X1,Y1 [--band Y0,Y1 --span X0,X1] --label "Game Name" --out assets \
      [--preview icon-preview.png] [--glow 70,255,80] [--rim 80,220,90] [--tint 20,70,40]

Keep the logo out of git: commit the outputs and an ICON_SOURCE.md that records the logo URL, the page it came
from, the box/band/span used and what was added.
"""
from __future__ import annotations

import argparse
import base64
import colorsys
import io
import struct

from PIL import Image, ImageChops, ImageDraw, ImageFilter

N = 1024        # master size
R = 0.19        # corner radius as a fraction of the size
POSTER_STEP = 4


def ints(s: str, n: int) -> tuple[int, ...]:
    v = tuple(int(p) for p in s.split(","))
    if len(v) != n:
        raise argparse.ArgumentTypeError(f"expected {n} comma-separated integers: {s}")
    return v


def key_glyph(logo: Image.Image, a) -> Image.Image:
    x0, y0, x1, y1 = a.box
    reg = logo.crop((x0, y0, x1, y1))
    px = reg.load(); w, h = reg.size
    keep = Image.new("L", reg.size, 0); kp = keep.load()
    for y in range(h):
        in_band = a.band and a.band[0] <= y + y0 < a.band[1]
        for x in range(w):
            r, g, b, al = px[x, y]
            if in_band:
                if a.span[0] <= x + x0 <= a.span[1] and al >= 100:
                    kp[x, y] = 255
                continue
            if al < 200:
                continue
            _, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if s < (a.bright_sat if v > 0.6 else a.sat):
                kp[x, y] = 255
    keep = keep.filter(ImageFilter.MedianFilter(3))
    keep = keep.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    kp = keep.load()
    best: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for sy in range(h):
        for sx in range(w):
            if kp[sx, sy] == 0 or (sx, sy) in seen:
                continue
            comp, stack = [], [(sx, sy)]; seen.add((sx, sy))
            while stack:
                x, y = stack.pop(); comp.append((x, y))
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and kp[nx, ny] and (nx, ny) not in seen:
                        seen.add((nx, ny)); stack.append((nx, ny))
            if len(comp) > len(best):
                best = comp
    mask = Image.new("L", reg.size, 0); mp = mask.load()
    for x, y in best:
        mp[x, y] = 255
    glyph = reg.copy(); glyph.putalpha(mask)
    return glyph


def masters(glyph: Image.Image, a) -> tuple[Image.Image, Image.Image]:
    pad = 15  # room for the glow blur
    w, h = glyph.size
    padded = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    padded.alpha_composite(glyph, (pad, pad))
    scale = (N * 0.80) / h
    g = padded.resize((int(padded.width * scale), int(padded.height * scale)), Image.LANCZOS)
    gm = g.getchannel("A")
    rounded = Image.new("L", (N, N), 0)
    ImageDraw.Draw(rounded).rounded_rectangle((0, 0, N - 1, N - 1), radius=int(N * R), fill=255)
    out = []
    for small in (False, True):
        img = Image.new("RGBA", (N, N), (8, 12, 18, 255))
        halo = Image.new("L", (N, N), 0)
        ImageDraw.Draw(halo).ellipse((N * .1, N * .1, N * .9, N * .9), fill=150)
        tint = Image.new("RGBA", (N, N), (*a.tint, 255)); tint.putalpha(halo.filter(ImageFilter.GaussianBlur(N * .12)))
        img.alpha_composite(tint)
        ox, oy = (N - g.width) // 2, (N - g.height) // 2
        glow = Image.new("RGBA", g.size, (*a.glow, 0)); glow.putalpha(gm.filter(ImageFilter.GaussianBlur(N * .03)))
        shadow = Image.new("RGBA", g.size, (0, 0, 0, 0)); shadow.putalpha(gm.filter(ImageFilter.GaussianBlur(N * .01)))
        img.alpha_composite(glow, (ox, oy)); img.alpha_composite(glow, (ox, oy))
        img.alpha_composite(shadow, (ox + 6, oy + 8))
        if small:  # bolder light body so the strokes survive 16-24 px
            bold = Image.new("RGBA", g.size, (225, 235, 230, 0))
            bold.putalpha(gm.filter(ImageFilter.MaxFilter(int(N * .03) | 1)))
            img.alpha_composite(bold, (ox, oy))
        img.alpha_composite(g, (ox, oy))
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
    ap.add_argument("logo")
    ap.add_argument("--box", type=lambda s: ints(s, 4), required=True, help="X0,Y0,X1,Y1 logo pixels around the glyph")
    ap.add_argument("--band", type=lambda s: ints(s, 2), help="Y0,Y1 rows of an element crossing the glyph")
    ap.add_argument("--span", type=lambda s: ints(s, 2), help="X0,X1 glyph width on the band rows")
    ap.add_argument("--sat", type=float, default=0.30, help="max saturation of kept pixels")
    ap.add_argument("--bright-sat", type=float, default=0.12, help="max saturation of kept bright pixels")
    ap.add_argument("--glow", type=lambda s: ints(s, 3), default=(70, 255, 80))
    ap.add_argument("--rim", type=lambda s: ints(s, 3), default=(80, 220, 90))
    ap.add_argument("--tint", type=lambda s: ints(s, 3), default=(20, 70, 40))
    ap.add_argument("--label", required=True, help="game name for the SVG's aria-label")
    ap.add_argument("--out", required=True, help="folder for psxrecomp.ico/.png/.svg")
    ap.add_argument("--preview", help="PNG sheet of the shipped sizes")
    a = ap.parse_args()
    if a.band and not a.span:
        ap.error("--band needs --span")

    navy, small = masters(key_glyph(Image.open(a.logo).convert("RGBA"), a), a)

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
                '  <!-- Raster icon; see assets/ICON_SOURCE.md. -->\n'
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
