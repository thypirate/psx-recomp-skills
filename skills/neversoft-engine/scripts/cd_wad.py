# MIT License. Copyright (c) the psx-recomp-skills authors
"""List, extract and relocate members of the CD.HED / CD.WAD archive of Spider-Man (Neversoft, PS1).

Usage (run with -I, the input is disc data; write only to a gitignored folder):
  python3 -I cd_wad.py CD.HED CD.WAD                                list the members and check the index
  python3 -I cd_wad.py CD.HED CD.WAD --extract OUT [--ext bin,rel]  write members to OUT
  python3 -I cd_wad.py CD.HED CD.WAD --module NAME                  check the relocations of one code module
  python3 -I cd_wad.py CD.HED CD.WAD --module NAME --base ADDR --out FILE
                                                                    the module as it is in RAM at ADDR, a raw image

Index: per member a NUL-terminated name padded to 4 bytes, a 32-bit offset and a 32-bit size; one 0xFF byte ends it.
A code module is two members: NAME.bin, linked at base 0, and NAME.rel. NAME.rel is a list of words, each a byte
offset with the kind in its low two bits: 0 = word, 1 = high half (one more word follows: the addend), 2 = low half,
3 = jump target. A word with all bits set ends the list.

The game picks the base when it loads the module, so read it from the resident module list in RAM (engine-map.md).
Scan the relocated image with find_sites.py --raw --load ADDR and your own signatures.
Existing files are never overwritten. Exit status: 0 done, 1 the data is not as expected, 2 bad arguments or input.
"""

import argparse
import struct
import sys
from pathlib import Path

END = 0xFFFFFFFF


class Bad(Exception):
    pass


def parse_index(hed):
    out, seen, i = [], set(), 0
    while True:
        if i >= len(hed):
            raise Bad("index: no end byte")
        if hed[i] == 0xFF:
            break
        j = hed.find(b"\0", i)
        if j <= i:
            raise Bad(f"index: no member name at byte {i}")
        try:
            name = hed[i:j].decode("ascii")
        except UnicodeDecodeError:
            raise Bad(f"index: member name at byte {i} is not ASCII") from None
        i = (j + 4) & ~3
        if i + 8 > len(hed):
            raise Bad(f"index: entry of {name!r} is cut off")
        if name.lower() in seen:
            raise Bad(f"index: {name!r} appears twice")
        if not all(c.isalnum() or c in "_-." for c in name) or name.startswith("."):
            raise Bad(f"index: {name!r} is not a plain file name")
        seen.add(name.lower())
        out.append((name, *struct.unpack_from("<II", hed, i)))
        i += 8
    if i != len(hed) - 1:
        raise Bad(f"index: {len(hed) - 1 - i} bytes after the end byte")
    return out


def relocations(rel, size):
    if len(rel) % 4:
        raise Bad("relocations: size is not a multiple of 4")
    words, out, i = struct.unpack(f"<{len(rel) // 4}I", rel), [], 0
    while i < len(words) and words[i] != END:
        kind, off, addend = words[i] & 3, words[i] & ~3, 0
        i += 1
        if off + 4 > size:
            raise Bad(f"relocations: site {off:#x} is past the image")
        if kind == 1:
            if i >= len(words):
                raise Bad("relocations: an addend is missing")
            addend = words[i]
            i += 1
        out.append((kind, off, addend))
    if i != len(words) - 1:
        raise Bad("relocations: no end word, or data after it")
    return out


def relocate(image, relocs, base):
    out = bytearray(image)
    for kind, off, addend in relocs:
        w = struct.unpack_from("<I", out, off)[0]
        if kind == 0:
            w = w + base
        elif kind == 1:
            if w >> 26 != 15:
                raise Bad(f"relocations: high half at {off:#x} is not a lui")
            w = w & ~0xFFFF | (addend + base + 0x8000) >> 16 & 0xFFFF
        elif kind == 2:
            w = w & ~0xFFFF | w + base & 0xFFFF
        else:
            if w >> 26 not in (2, 3):
                raise Bad(f"relocations: jump at {off:#x} is not j or jal")
            w = w & ~0x3FFFFFF | ((w & 0x3FFFFFF) + (base >> 2)) & 0x3FFFFFF
        struct.pack_into("<I", out, off, w & END)
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("hed", type=Path)
    ap.add_argument("wad", type=Path)
    ap.add_argument("--extract", type=Path, metavar="OUT")
    ap.add_argument("--ext", help="with --extract: only these extensions, separated by commas")
    ap.add_argument("--module", metavar="NAME", help="module name without extension")
    ap.add_argument("--base", type=lambda v: int(v, 0), help="load address of the module")
    ap.add_argument("--out", type=Path, metavar="FILE")
    a = ap.parse_args()
    if a.module and (a.base is None) != (a.out is None):
        ap.error("--base and --out go together")
    if a.extract and a.module or (a.base is not None or a.out) and not a.module:
        ap.error("use --extract, or --module with --base and --out")
    if a.base is not None and a.base % 4:
        ap.error("--base must be a multiple of 4")
    try:
        members = parse_index(a.hed.read_bytes())
        size = a.wad.stat().st_size
        for name, off, length in members:
            if off + length > size:
                raise Bad(f"{name}: runs past the end of the archive")
        with a.wad.open("rb") as wad:
            def read(name):
                for n, off, length in members:
                    if n.lower() == name.lower():
                        wad.seek(off)
                        return wad.read(length)
                raise Bad(f"no member {name!r}")

            if a.module:
                image = read(a.module + ".bin")
                relocs = relocations(read(a.module + ".rel"), len(image))
                placed = relocate(image, relocs, a.base or 0)
                print(f"{a.module}: {len(image)} bytes, {len(relocs)} relocations")
                if a.out:
                    with a.out.open("xb") as f:
                        f.write(placed)
                    print(f"written: {a.out}")
            elif a.extract:
                exts = {e.strip().lower().lstrip(".") for e in a.ext.split(",")} if a.ext else None
                chosen = [n for n, _, _ in members if exts is None or n.rsplit(".", 1)[-1].lower() in exts]
                taken = [n for n in chosen if (a.extract / n).exists()]
                if taken:
                    raise Bad(f"{len(taken)} files exist already in {a.extract}, first: {taken[0]}")
                a.extract.mkdir(parents=True, exist_ok=True)
                for n in chosen:
                    (a.extract / n).write_bytes(read(n))
                print(f"{len(chosen)} members written to {a.extract}")
            else:
                for name, off, length in members:
                    print(f"{off:>10} {length:>9}  {name}")
                print(f"{len(members)} members")
    except Bad as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: {e.filename}: {e.strerror}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
