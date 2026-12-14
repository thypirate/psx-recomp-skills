"""Find one-frame flashes in a sequence of frames (burst captures of presented frames, or frames from a video).

Usage:
  python3 flash_detect.py FRAMES_DIR [--glob "*.png"] [--dark] [--diff 40] [--agree 12] [--min-flash 20]
                          [--drop-outliers 0.25] [--crops 12] [--ignore x0,y0,x1,y1 ...] [--out DIR]

Needs numpy and Pillow. Frames are sorted by the last number in the file name (burst_0.png, burst_1.png, ...).
Names with another number after the frame index (a frame-kind suffix such as burst_12_f0.png) sort wrongly: rename
them to f_0000.png, f_0001.png, ... first.

A flash pixel differs from BOTH neighbouring frames by more than --diff (max over RGB channels) while those two
neighbours agree within --agree: something drawn for one frame only (a black strip at the screen edge, a sliver at a
wall, a mis-placed in-between). With --dark only pixels darker than both neighbours by --diff count, which skips
texture shimmer on moving surfaces and finds holes. A frame "flashes" when it has at least --min-flash such pixels.

--drop-outliers F skips frames where more than fraction F of all pixels differ from both neighbours: a whole frame
out of order (capture tools can do that) is not a flash, and it would also hide real ones next to it. Fix the
capture tool if this happens regularly.

--ignore x0,y0,x1,y1 masks a rectangle (inclusive-exclusive, pixels), e.g. a debug marker in a corner.

Output (in --out, default FRAMES_DIR/flash): flash.json (summary + per-frame rows) and crops/flash_NNN.png
(previous | frame | next, side by side) for the worst frames. Check what dark pixels are before calling them holes:
a dark doorway that appears for one frame is content.
"""

import argparse
import json
import re
import sys
from pathlib import Path


def frame_key(p):
    nums = re.findall(r"\d+", p.stem)
    return (int(nums[-1]) if nums else -1, p.name)


def parse_rect(s):
    try:
        x0, y0, x1, y1 = (int(v) for v in s.split(","))
        return x0, y0, x1, y1
    except ValueError:
        raise argparse.ArgumentTypeError(f"--ignore {s!r}: expected x0,y0,x1,y1")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("frames", type=Path)
    ap.add_argument("--glob", default="*.png")
    ap.add_argument("--diff", type=int, default=40, help="channel difference to both neighbours")
    ap.add_argument("--agree", type=int, default=12, help="neighbours agree within this")
    ap.add_argument("--min-flash", type=int, default=20, help="pixels for a frame to count as flashing")
    ap.add_argument("--dark", action="store_true", help="count only flashes darker than both neighbours")
    ap.add_argument("--drop-outliers", type=float, default=0.25, metavar="F",
                    help="skip frames where more than this fraction of pixels differ from both neighbours (0 = off)")
    ap.add_argument("--ignore", type=parse_rect, action="append", default=[], metavar="x0,y0,x1,y1")
    ap.add_argument("--crops", type=int, default=12)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()

    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        sys.exit("flash_detect.py needs numpy and Pillow (pip install numpy pillow, ideally in a venv)")

    files = sorted(a.frames.glob(a.glob), key=frame_key)
    if len(files) < 3:
        sys.exit(f"need at least 3 frames matching {a.glob!r} in {a.frames}, found {len(files)}")
    frames = [np.asarray(Image.open(f).convert("RGB"), dtype=np.int16) for f in files]
    h, w, _ = frames[0].shape
    if any(f.shape != frames[0].shape for f in frames):
        sys.exit("frames differ in size; capture them at one resolution")
    ignore = np.zeros((h, w), dtype=bool)
    for x0, y0, x1, y1 in a.ignore:
        ignore[max(0, y0):min(h, y1), max(0, x0):min(w, x1)] = True

    out = (a.out or a.frames / "flash").resolve()
    crops = out / "crops"
    crops.mkdir(parents=True, exist_ok=True)
    for old in crops.glob("flash_*.png"):
        old.unlink()

    rows, dropped = [], []
    for i in range(1, len(frames) - 1):
        p, c, n = frames[i - 1], frames[i], frames[i + 1]
        d_pc = np.abs(c - p).max(axis=2)
        d_cn = np.abs(c - n).max(axis=2)
        both = (d_pc > a.diff) & (d_cn > a.diff)
        if a.drop_outliers and both.mean() > a.drop_outliers:
            dropped.append(i)
            rows.append({"i": i, "file": files[i].name, "flash": 0, "dropped": True})
            continue
        m = both & (np.abs(p - n).max(axis=2) <= a.agree) & ~ignore
        if a.dark:
            m &= c.mean(axis=2) < np.minimum(p.mean(axis=2), n.mean(axis=2)) - a.diff
        cnt = int(m.sum())
        row = {"i": i, "file": files[i].name, "flash": cnt}
        if cnt:
            ys, xs = np.nonzero(m)
            row["bbox"] = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
            row["darker_share"] = round(float((c[m].mean(axis=1) < p[m].mean(axis=1)).mean()), 2)
            row["left_edge_px"] = int((xs < w * 0.03).sum())
            row["right_edge_px"] = int((xs >= w * 0.97).sum())
        rows.append(row)

    worst = sorted((r for r in rows if r["flash"] >= a.min_flash), key=lambda r: -r["flash"])[: a.crops]
    for r in worst:
        x0, y0, x1, y1 = r["bbox"]
        pad = 24
        x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad + 1), min(h, y1 + pad + 1)
        trip = [frames[r["i"] + k][y0:y1, x0:x1].astype(np.uint8) for k in (-1, 0, 1)]
        Image.fromarray(np.concatenate(trip, axis=1)).save(crops / f"flash_{r['i']:03d}.png")

    flashing = [r for r in rows if r["flash"] >= a.min_flash]
    summary = {
        "frames": len(frames), "size": [w, h], "settings": {k: v for k, v in vars(a).items()
                                                             if k in ("diff", "agree", "min_flash", "dark")},
        "flash_px_total": sum(r["flash"] for r in rows),
        "frames_with_flash": len(flashing),
        "frames_dropped_as_outliers": dropped,
        "worst": [{k: r.get(k) for k in ("i", "file", "flash", "bbox", "darker_share")} for r in worst],
    }
    (out / "flash.json").write_text(json.dumps({"summary": summary, "frames": rows}, indent=1))
    print(json.dumps(summary, indent=1))
    print(f"output in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
