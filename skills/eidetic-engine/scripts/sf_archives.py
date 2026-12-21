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
the indexed area and reports overlaps and gaps.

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


def parse_fog(data, slots):
    if len(data) < SECTOR:
        raise ValueError("shorter than one sector")
    _tag, end_sectors, _w2, _w3 = FOG_HEADER.unpack_from(data)
    if not 1 <= end_sectors <= len(data) // SECTOR:
        raise ValueError(f"indexed area of {end_sectors} sectors does not fit a {len(data)}-byte file")
    if FOG_HEADER.size + slots * FOG_RECORD.size > SECTOR:
        raise ValueError("--slots runs past the header sector")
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
    return {"end_sectors": end_sectors, "file_bytes": len(data), "members": members, "notes": notes}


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
        for pack in a.packs:
            data = pack.read_bytes()
            try:
                r = parse_fog(data, a.slots)
            except ValueError as e:
                print(f"{pack}: REFUSED: {e}", file=sys.stderr)
                status = 1
                continue
            if a.extract:
                outdir = a.extract / pack.stem
                outdir.mkdir(parents=True, exist_ok=True)
                for m in r["members"]:
                    if not m["absent"]:
                        (outdir / Path(m["name"]).name).write_bytes(data[m["offset"]:m["offset"] + m["size"]])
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
