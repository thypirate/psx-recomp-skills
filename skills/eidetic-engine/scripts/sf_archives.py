# MIT License. Copyright (c) the psx-recomp-skills authors
"""List (and optionally extract) Syphon Filter level packs (.FOG) and DLF.RFF object-handler archives.

Read-only on its inputs; the inputs are files from the user's own disc, so run with -I and write any output to a
gitignored folder.

  python3 -I sf_archives.py fog PACK.FOG [PACK.FOG ...] [--extract DIR] [--json]
  python3 -I sf_archives.py dlf DLF.RFF [--json]

fog: header of four LE32 words (tag, end of the indexed area in 2048-byte sectors including the header sector,
two words that are zero on disc), then up to --slots records of 28 bytes from offset 0x10:
{char name[20] NUL-terminated and padded; u32 start_sector; u32 sector_count}. A record whose name does not start
with a printable character is an unused slot; a named record with extent (0,0) is an absent member. Sizes are
sector allocations (members are padded to the sector boundary). The script checks that every extent lies inside
the indexed area and reports overlaps and gaps. Extraction checks all destinations before writing. Use a fresh
folder for each run. Duplicate names (including case variants), duplicate pack stems and existing files are refused.

dlf: the SF2 layout. A 0xB8-byte header; +0x2C = offset the header is copied to at load; +0x6C = handler directory
offset; +0x70 = byte size of the directory with its payload. Directory (offsets relative to its start): +4 count N,
+8 offset table (N+1 LE32 payload-relative offsets; the last one ends the last member), +0xC name table (N
consecutive NUL-terminated names), +0x10 payload. Other header words are printed raw for comparison. The layout
was observed in RAM on SF2; SF3's files parse the same way (static only); SF1 is unchecked. The script refuses
rather than guesses when a file does not fit.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

SECTOR = 2048
FOG_RECORD = struct.Struct("<20sII")
FOG_HEADER = struct.Struct("<4I")


def parse_fog(data, slots, file_bytes=None):
    if file_bytes is None:
        file_bytes = len(data)
    if len(data) < SECTOR:
        raise ValueError("shorter than one sector")
    _tag, end_sectors, _w2, _w3 = FOG_HEADER.unpack_from(data)
    if not 1 <= end_sectors <= file_bytes // SECTOR:
        raise ValueError(f"indexed area of {end_sectors} sectors does not fit a {file_bytes}-byte file")
    if slots < 1 or FOG_HEADER.size + slots * FOG_RECORD.size > SECTOR:
        raise ValueError("--slots must be positive and fit in the header sector")
    members = []
    for i in range(slots):
        pos = FOG_HEADER.size + i * FOG_RECORD.size
        raw, start, count = FOG_RECORD.unpack_from(data, pos)
        if not 0x21 <= raw[0] <= 0x7E:
            continue
        name, nul, _pad = raw.partition(b"\0")
        if not nul or any(not 0x20 <= b <= 0x7E for b in name):
            raise ValueError(f"record {i} at 0x{pos:x}: name is not NUL-terminated printable ASCII")
        if (start, count) != (0, 0) and not (1 <= start and 1 <= count and start + count <= end_sectors):
            raise ValueError(f"{name.decode()}: extent {start}+{count} outside sectors 1..{end_sectors}")
        members.append({"slot": i, "name": name.decode("ascii"), "start_sector": start, "sectors": count,
                        "offset": start * SECTOR, "size": count * SECTOR, "absent": (start, count) == (0, 0)})
    stored = sorted((m for m in members if not m["absent"]), key=lambda m: m["start_sector"])
    notes, cursor = [], 1
    for m in stored:
        if m["start_sector"] < cursor:
            notes.append(f"overlap: {m['name']} starts at sector {m['start_sector']} before {cursor}")
        elif m["start_sector"] > cursor:
            notes.append(f"gap: sectors {cursor}..{m['start_sector'] - 1} not in any member")
        cursor = max(cursor, m["start_sector"] + m["sectors"])
    if cursor != end_sectors:
        notes.append(f"members end at sector {cursor}, indexed area ends at {end_sectors}")
    return {"end_sectors": end_sectors, "file_bytes": file_bytes, "members": members, "notes": notes}


def parse_dlf(data):
    header_len = 0xB8
    if len(data) < header_len:
        raise ValueError("shorter than the 0xB8-byte header")
    word = lambda off: struct.unpack_from("<I", data, off)[0]
    copy_to = word(0x2C)
    if not header_len <= copy_to <= len(data):
        raise ValueError(f"header copy offset 0x{copy_to:x} outside the file")
    start, size = word(0x6C), word(0x70)
    out = {"header_words": {f"+0x{o:02x}": f"0x{word(o):x}" for o in range(0, 0x74, 4)},
           "header_copy_to": copy_to, "directory": start, "directory_size": size, "handlers": []}
    if size == 0:
        return out
    end = start + size
    if not (header_len <= start and start + 0x14 <= end <= len(data)):
        raise ValueError("handler directory outside the file")
    count, offs_at, names_at, payload_at = struct.unpack_from("<4I", data, start + 4)
    if not 0x14 <= offs_at <= names_at <= payload_at <= size or offs_at + 4 * (count + 1) > names_at:
        raise ValueError("directory tables out of order or overlapping")
    offs = struct.unpack_from(f"<{count + 1}I", data, start + offs_at)
    names = data[start + names_at:start + payload_at].split(b"\0")[:count]
    if len(names) != count or any(not n for n in names):
        raise ValueError("name table shorter than the member count")
    for i, name in enumerate(names):
        lo, hi = offs[i], offs[i + 1]
        if not lo <= hi or start + payload_at + hi > end:
            raise ValueError(f"member {i} extent out of order or past the directory")
        out["handlers"].append({"name": name.decode("ascii", "replace"), "offset": start + payload_at + lo,
                                "size": hi - lo})
    return out


def extraction_plan(packs, root):
    stems = set()
    plan = []
    for pack, info in packs:
        folder = root / pack.stem
        if pack.stem in (".", "..") or pack.stem.casefold() in stems or folder.is_symlink():
            raise ValueError(f"duplicate or invalid output folder: {folder}")
        stems.add(pack.stem.casefold())
        used = {p.name.casefold() for p in folder.iterdir()} if folder.exists() else set()
        for m in info["members"]:
            if m["absent"]:
                continue
            name = m["name"]
            if any(c in name for c in "/\\:") or name.endswith((".", " ")) or name.casefold() in used:
                raise ValueError(f"{pack}: duplicate, existing or invalid output name: {name}")
            used.add(name.casefold())
            plan.append((pack, m, folder / name))
    return plan


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fog", help="list FOG pack members")
    f.add_argument("packs", nargs="+", type=Path)
    f.add_argument("--slots", type=int, default=20, help="record slots to scan (SF2 scans 20)")
    f.add_argument("--extract", type=Path, help="write each stored member to DIR/<pack>/<name>")
    f.add_argument("--json", action="store_true")
    d = sub.add_parser("dlf", help="list DLF.RFF handler members (SF2/SF3 layout)")
    d.add_argument("dlf", type=Path)
    d.add_argument("--json", action="store_true")
    a = ap.parse_args()
    status = 0
    if a.cmd == "fog":
        packs = []
        for pack in a.packs:
            try:
                with pack.open("rb") as src:
                    r = parse_fog(src.read(SECTOR), a.slots, pack.stat().st_size)
            except (OSError, ValueError) as e:
                print(f"{pack}: REFUSED: {e}", file=sys.stderr)
                status = 1
                continue
            packs.append((pack, r))
        if a.extract:
            if status:
                return status
            try:
                for pack, m, dest in extraction_plan(packs, a.extract):
                    with pack.open("rb") as src:
                        src.seek(m["offset"])
                        data = src.read(m["size"])
                    if len(data) != m["size"]:
                        raise ValueError(f"{pack}: short read for {dest.name}")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("xb") as out:
                        out.write(data)
            except (OSError, ValueError) as e:
                print(f"REFUSED: {e}", file=sys.stderr)
                return 1
        for pack, r in packs:
            if a.json:
                print(json.dumps({"pack": str(pack), **r}, indent=2))
                continue
            print(f"{pack}: {len(r['members'])} named records, indexed area {r['end_sectors']} sectors")
            for m in r["members"]:
                ext = "absent" if m["absent"] else f"0x{m['offset']:08x} {m['size']:>9}"
                print(f"  {m['slot']:2} {m['name']:<20} {ext}")
            for n in r["notes"]:
                print(f"  note: {n}")
    else:
        try:
            r = parse_dlf(a.dlf.read_bytes())
        except ValueError as e:
            print(f"{a.dlf}: REFUSED: {e}", file=sys.stderr)
            return 1
        if a.json:
            print(json.dumps(r, indent=2))
        else:
            print(f"{a.dlf}: header copied to +0x{r['header_copy_to']:x}; directory +0x{r['directory']:x} "
                  f"({r['directory_size']} bytes), {len(r['handlers'])} handlers")
            for h in r["handlers"]:
                print(f"  {h['name']:<20} +0x{h['offset']:06x} {h['size']:>7}")
    return status


if __name__ == "__main__":
    sys.exit(main())
