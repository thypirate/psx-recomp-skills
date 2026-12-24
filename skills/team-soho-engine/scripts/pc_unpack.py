# MIT License. Copyright (c) the psx-recomp-skills authors
"""Decode a Porsche Challenge packed file (sector-chunked LZ) into a RAM image for analysis.

Usage (run with python3 -I: the input is disc data; write the output to a gitignored folder):
  python3 -I pc_unpack.py SRC/CAR.EXE  car.img  --exe          PS-X EXE: packed payload after the 0x800 header
  python3 -I pc_unpack.py SRC/MENU.BIN menu.img                 headerless overlay: payload at offset 0
  python3 -I pc_unpack.py FILE OUT [--offset N] [--sector 2048] [--distance-bits 11] [--min-match 3]
                                   [--end-word 0xffff]

Format, as the game's own decompressor reads it (references/engine-map.md, "Packed code"):
  - At the payload start a little-endian u32 gives the decoded size.
  - The payload is cut into 2048-byte sectors; each sector holds one independent stream (the first starts right
    after the size word). A stream never continues into the next sector.
  - A stream is a flag byte read most significant bit first, then one item per bit: 0 = one literal byte;
    1 = a big-endian 16-bit word w. w == end word ends the stream (the rest of the sector is unused). Otherwise
    copy (w >> distance_bits) + min_match bytes, one at a time, from (w & mask) + 1 bytes back in the output
    (earlier sectors included; a copy may overlap its own output).
  - Decoding stops after the stream whose output reaches the declared size; the total must match exactly.
With --exe the input is a PS-X EXE header (0x800 bytes) followed by the packed payload; the script prints the load
address and entry from the header. It refuses input that breaks any rule above. Writes only OUT.
"""

import argparse
import struct
import sys
from pathlib import Path


def fail(msg):
    print(f"pc_unpack: {msg}", file=sys.stderr)
    sys.exit(2)


def decode(data, offset, sector, dbits, min_match, end_word):
    if offset < 0 or sector <= 4 or not 1 <= dbits <= 16 or min_match < 1 or not 0 <= end_word <= 65535:
        fail("invalid offset, sector size or match parameters")
    if offset + 4 > len(data):
        fail("file too short for the size word")
    size = struct.unpack_from("<I", data, offset)[0]
    out = bytearray()
    mask = (1 << dbits) - 1
    pos, sec_start = offset + 4, offset
    while len(out) < size:
        sec_end = min(sec_start + sector, len(data))
        if pos >= sec_end:
            fail(f"ran out of input at {len(out)} of {size} bytes")
        ended = False
        while not ended:
            if pos >= sec_end:
                fail(f"stream runs past its sector at file offset {pos:#x}")
            flags = data[pos]
            pos += 1
            for bit in range(7, -1, -1):
                if flags >> bit & 1 == 0:
                    if pos >= sec_end:
                        fail(f"literal past the sector end at {pos:#x}")
                    if len(out) >= size:
                        fail(f"literal exceeds declared size {size}")
                    out.append(data[pos])
                    pos += 1
                    continue
                if pos + 2 > sec_end:
                    fail(f"match word past the sector end at {pos:#x}")
                w = data[pos] << 8 | data[pos + 1]
                pos += 2
                if w == end_word:
                    ended = True
                    break
                n, back = (w >> dbits) + min_match, (w & mask) + 1
                if back > len(out):
                    fail(f"match reaches before the first output byte at {pos - 2:#x}")
                if len(out) + n > size:
                    fail(f"match exceeds declared size {size}")
                for _ in range(n):
                    out.append(out[-back])
        sec_start += sector
        pos = sec_start
    if len(out) != size:
        fail(f"decoded {len(out)} bytes, the header says {size}")
    if sec_start < len(data):
        fail(f"{len(data) - sec_start} bytes left after the last stream's sector")
    return bytes(out)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--exe", action="store_true", help="input is a PS-X EXE header + packed payload")
    p.add_argument("--offset", type=lambda s: int(s, 0), default=None, help="payload offset (default 0, or 0x800 with --exe)")
    p.add_argument("--sector", type=lambda s: int(s, 0), default=2048)
    p.add_argument("--distance-bits", type=int, default=11)
    p.add_argument("--min-match", type=int, default=3)
    p.add_argument("--end-word", type=lambda s: int(s, 0), default=0xFFFF)
    a = p.parse_args()
    try:
        data = a.src.read_bytes()
    except OSError as e:
        fail(f"{a.src}: {e.strerror}")
    offset = a.offset if a.offset is not None else (0x800 if a.exe else 0)
    if a.exe:
        if data[:8] != b"PS-X EXE":
            fail(f"{a.src}: not a PS-X EXE")
        if len(data) < 0x10 + 12:
            fail(f"{a.src}: truncated PS-X EXE header")
        entry, _gp, load = struct.unpack_from("<3I", data, 0x10)
        print(f"PS-X EXE header: load {load:#010x}, entry {entry:#010x}")
    img = decode(data, offset, a.sector, a.distance_bits, a.min_match, a.end_word)
    a.out.write_bytes(img)
    print(f"{a.out}: {len(img):#x} bytes")


if __name__ == "__main__":
    main()
