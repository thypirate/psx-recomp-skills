# MIT License. Copyright (c) the psx-recomp-skills authors
"""Find Porsche Challenge engine hook sites in the boot loader or a decoded game image by instruction templates.

Usage (python3, or python where python3 is a store stub; run with -I, the input is disc data):
  python3 -I find_sites.py SCUS_941.87 --image boot                  boot loader (PS-X EXE, address from header)
  python3 -I find_sites.py car.img --raw --load LOAD --image car         game EXE decoded with pc_unpack.py --exe (it prints LOAD)
  python3 -I find_sites.py game.img --raw --load BASE --image game   race overlay at its slot address (menu: --image menu)
  python3 -I find_sites.py FILE [--sigs FILE.json] [--only ID ...] [--area AREA] [--image KIND] [--json] [--dis N]

The game code is packed on the disc: decode CAR.EXE, MENU.BIN and GAME.BIN with pc_unpack.py first (the slot
address of the two overlays is in the game EXE's loader; references/engine-map.md says how to find it).
Signatures default to ../assets/signatures.json next to this script. A pattern is a list of instruction
templates in this script's own disassembly syntax, matched against consecutive instructions:
  "addiu a3,zero,0xc8"   exact instruction
  "lui v0,*"             "*" matches any one operand (register, immediate, offset or target)
  "sw v1,*(sp)"          memory operands are offset(base); either part can be "*"
  "jal *"                jump and branch targets are always "*" in the shipped signatures
  "*"                    any instruction
Operands are written as the disassembler prints them: registers by name, immediates in hex (signed for
addiu/slti/loads/stores, unsigned for andi/ori/xori/lui), GTE data registers gteN, control registers gtecN, GTE
commands by name (rtpt, nclip, ...). Run with --dis N to see the syntax on a real hit.

site_offset is the byte offset of the site from the pattern start; it may be negative or past the pattern
(a function entry found by the end of its prologue). expect_count is how many hits the engine has (1 for most
sites, more for repeated code such as the screen-x keep tests). A signature with "variant_of" is another game's form of a
site: no hit there is normal ("-"). "refs" decode a lui + low-half pair inside the pattern (instruction indices
"hi" and "lo") into a data address of the scanned game.

Per site it prints the id, the hit count, the address(es) with the instruction word found there in YOUR file
(use it to register a hook on the exact word), and a status:
  OK         count == expect_count
  MISSING    no hit (the site may differ in this game/region, or live in an overlay)
  AMBIGUOUS  more hits than expected
  PARTIAL    fewer hits than expected, but at least one
  -          variant signature with no hit (this game uses the other form)
A hit is a lead, not proof: disassemble it (--dis N shows N instructions around the site) and check its role.
The signatures contain no game bytes; everything printed comes from the file you scan.
Exit status: 0 after a scan (whatever it found), 2 on bad input. Writes nothing.
"""

import argparse
import json
import re
import struct
import sys
from pathlib import Path

DEFAULT_SIGS = Path(__file__).resolve().parent.parent / "assets" / "signatures.json"

REG = "zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra".split()
ITYPE = {8: "addi", 9: "addiu", 10: "slti", 11: "sltiu", 12: "andi", 13: "ori", 14: "xori"}
MEM = {32: "lb", 33: "lh", 34: "lwl", 35: "lw", 36: "lbu", 37: "lhu", 38: "lwr",
       40: "sb", 41: "sh", 42: "swl", 43: "sw", 46: "swr"}
BRANCH = {4: "beq", 5: "bne", 6: "blez", 7: "bgtz"}
SPECIAL = {0: "sll", 2: "srl", 3: "sra", 4: "sllv", 6: "srlv", 7: "srav", 8: "jr", 9: "jalr", 12: "syscall",
           13: "break", 16: "mfhi", 17: "mthi", 18: "mflo", 19: "mtlo", 24: "mult", 25: "multu", 26: "div",
           27: "divu", 32: "add", 33: "addu", 34: "sub", 35: "subu", 36: "and", 37: "or", 38: "xor", 39: "nor",
           42: "slt", 43: "sltu"}
GTE = {0x01: "rtps", 0x06: "nclip", 0x0C: "op", 0x10: "dpcs", 0x11: "intpl", 0x12: "mvmva", 0x13: "ncds",
       0x14: "cdp", 0x16: "ncdt", 0x1B: "nccs", 0x1C: "cc", 0x1E: "ncs", 0x20: "nct", 0x28: "sqr", 0x29: "dcpl",
       0x2A: "dpct", 0x2D: "avsz3", 0x2E: "avsz4", 0x30: "rtpt", 0x3D: "gpf", 0x3E: "gpl", 0x3F: "ncct"}


def fail(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(2)


def load_image(path, raw, load_addr):
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        fail(f"{path}: {e.strerror}")
    if not raw:
        if data[:8] != b"PS-X EXE":
            fail(f"{path}: not a PS-X EXE (give --raw --load ADDR for an overlay)")
        t_addr, t_size = struct.unpack_from("<II", data, 0x18)
        return t_addr, data[0x800:0x800 + t_size]
    if load_addr is None:
        fail("--raw needs --load ADDR")
    return load_addr, data


def hx(v):
    return f"-{-v:#x}" if v < 0 else f"{v:#x}"


def disasm(pc, w):
    """One instruction as text, in the syntax the signature templates use."""
    op, rs, rt, rd, sa = w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, (w >> 6) & 31
    imm = w & 0xFFFF
    simm = imm - 0x10000 if imm & 0x8000 else imm
    if w == 0:
        return "nop"
    if op == 0:
        f = SPECIAL.get(w & 63)
        if f is None:
            return "special?"
        if f in ("sll", "srl", "sra"):
            return f"{f} {REG[rd]},{REG[rt]},{sa}"
        if f in ("sllv", "srlv", "srav"):
            return f"{f} {REG[rd]},{REG[rt]},{REG[rs]}"
        if f == "jr":
            return f"jr {REG[rs]}"
        if f == "jalr":
            return f"jalr {REG[rd]},{REG[rs]}"
        if f in ("syscall", "break"):
            return f
        if f in ("mfhi", "mflo"):
            return f"{f} {REG[rd]}"
        if f in ("mthi", "mtlo"):
            return f"{f} {REG[rs]}"
        if f in ("mult", "multu", "div", "divu"):
            return f"{f} {REG[rs]},{REG[rt]}"
        return f"{f} {REG[rd]},{REG[rs]},{REG[rt]}"
    if op == 1:
        name = {0: "bltz", 1: "bgez", 16: "bltzal", 17: "bgezal"}.get(rt, "regimm?")
        return f"{name} {REG[rs]},{pc + 4 + 4 * simm:#010x}"
    if op in (2, 3):
        return f"{('j', 'jal')[op - 2]} {(pc & 0xF0000000) | ((w & 0x3FFFFFF) << 2):#010x}"
    if op in BRANCH:
        if op in (6, 7):
            return f"{BRANCH[op]} {REG[rs]},{pc + 4 + 4 * simm:#010x}"
        return f"{BRANCH[op]} {REG[rs]},{REG[rt]},{pc + 4 + 4 * simm:#010x}"
    if op in (8, 9, 10, 11):
        return f"{ITYPE[op]} {REG[rt]},{REG[rs]},{hx(simm)}"
    if op in (12, 13, 14):
        return f"{ITYPE[op]} {REG[rt]},{REG[rs]},{imm:#x}"
    if op == 15:
        return f"lui {REG[rt]},{imm:#x}"
    if op in MEM:
        return f"{MEM[op]} {REG[rt]},{hx(simm)}({REG[rs]})"
    if op == 16:
        if rs == 0:
            return f"mfc0 {REG[rt]},c0r{rd}"
        if rs == 4:
            return f"mtc0 {REG[rt]},c0r{rd}"
        if rs == 16 and (w & 63) == 16:
            return "rfe"
        return "cop0?"
    if op == 18:
        if rs in (0, 2, 4, 6):
            name = {0: "mfc2", 2: "cfc2", 4: "mtc2", 6: "ctc2"}[rs]
            return f"{name} {REG[rt]},{'gtec' if rs in (2, 6) else 'gte'}{rd}"
        if rs & 16:
            name = GTE.get(w & 63, "gte?")
            sf, lm = (w >> 19) & 1, (w >> 10) & 1
            if name == "mvmva":
                return f"mvmva sf{sf},mx{(w >> 17) & 3},v{(w >> 15) & 3},cv{(w >> 13) & 3},lm{lm}"
            return f"{name} sf{sf},lm{lm}"
        return "cop2?"
    if op in (50, 58):
        return f"{('lwc2', 'swc2')[op == 58]} gte{rt},{hx(simm)}({REG[rs]})"
    return "unknown?"


def tokens(text):
    return tuple(re.findall(r"[^,\s()]+", text))


def tmatch(tmpl, toks):
    if tmpl == ("*",):
        return True
    return len(tmpl) == len(toks) and all(t == "*" or t == k for t, k in zip(tmpl, toks))


class Image:
    def __init__(self, base, data):
        self.base, self.data = base, data
        self.words = struct.unpack(f"<{len(data) // 4}I", data)
        self.toks = [tokens(disasm(base + 4 * i, w)) for i, w in enumerate(self.words)]
        self.by_op = {}
        for i, t in enumerate(self.toks):
            self.by_op.setdefault(t[0], []).append(i)

    def scan(self, sig):
        tmpls = [tokens(t) for t in sig["pattern"]]
        if not tmpls:
            raise ValueError("empty pattern")
        off = int(sig.get("site_offset", 0))
        if off % 4:
            raise ValueError("site_offset must be a multiple of 4")
        first = next((k for k, t in enumerate(tmpls) if t[0] != "*"), None)
        if first is None:
            raise ValueError("pattern needs at least one instruction that is not '*'")
        n, hits = len(self.toks), []
        for j in self.by_op.get(tmpls[first][0], ()):
            i = j - first
            if i < 0 or i + len(tmpls) > n or not all(tmatch(t, self.toks[i + k]) for k, t in enumerate(tmpls)):
                continue
            s = i + off // 4
            if not 0 <= s < n:
                continue
            refs = {}
            for r in sig.get("refs", []):
                hi = self.words[i + r["hi"]] & 0xFFFF
                lo = self.words[i + r["lo"]] & 0xFFFF
                refs[r["name"]] = f"{((hi << 16) + (lo - 0x10000 if lo & 0x8000 else lo)) & 0xFFFFFFFF:#010x}"
            hits.append((self.base + 4 * s, self.words[s], refs))
        return hits


def status(count, expect, variant=False):
    if variant and count == 0:
        return "-"
    if count == expect:
        return "OK"
    if count == 0:
        return "MISSING"
    return "AMBIGUOUS" if count > expect else "PARTIAL"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="PS-X EXE, or a raw overlay with --raw --load ADDR")
    ap.add_argument("--raw", action="store_true", help="file has no PS-X EXE header")
    ap.add_argument("--load", type=lambda v: int(v, 0), help="load address of a raw file (hex, 0x80...)")
    ap.add_argument("--sigs", default=str(DEFAULT_SIGS), help="signatures JSON (default: %(default)s)")
    ap.add_argument("--only", nargs="+", metavar="ID", help="scan only these signature ids")
    ap.add_argument("--area", help="scan only signatures of this area (loader, pacing, renderer, widescreen, draw_distance, car_detail, input)")
    ap.add_argument("--image", help="scan only signatures written for this image: boot, car, menu or game")
    ap.add_argument("--json", action="store_true", help="print results as JSON")
    ap.add_argument("--dis", type=int, default=0, metavar="N", help="show N instructions before/after each hit")
    a = ap.parse_args()

    try:
        sigs = json.loads(Path(a.sigs).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        fail(f"{a.sigs}: {e}")
    if isinstance(sigs, dict):
        sigs = sigs.get("signatures", [])
    if a.only:
        sigs = [s for s in sigs if s.get("id") in a.only]
    if a.area:
        sigs = [s for s in sigs if s.get("area") == a.area]
    if a.image:
        sigs = [s for s in sigs if s.get("image") == a.image]
    base, data = load_image(a.file, a.raw, a.load)
    img = Image(base, data[:len(data) - len(data) % 4])

    results = []
    for s in sigs:
        try:
            hits = img.scan(s)
        except (KeyError, ValueError, TypeError) as e:
            fail(f"signature {s.get('id')}: {e}")
        expect = int(s.get("expect_count", 1))
        results.append({"id": s["id"], "area": s.get("area"), "count": len(hits), "expect_count": expect,
                        "status": status(len(hits), expect, bool(s.get("variant_of"))),
                        "hits": [dict({"address": f"{pc:#010x}", "word": f"{w:08x}"}, **({"refs": r} if r else {}))
                                 for pc, w, r in hits]})

    if a.json:
        print(json.dumps({"file": str(a.file), "load": f"{base:#010x}", "size": len(img.data),
                          "results": results}, indent=2))
        return
    print(f"{a.file}: load {base:#010x}, {len(img.data):#x} bytes, {len(sigs)} signature(s)")
    width = max((len(r["id"]) for r in results), default=10)
    for r in results:
        where = " ".join(f"{h['address']}={h['word']}" for h in r["hits"][:6])
        more = f" (+{r['count'] - 6} more)" if r["count"] > 6 else ""
        refs = r["hits"][0].get("refs") if r["hits"] else None
        refs = "  " + " ".join(f"{k}={v}" for k, v in refs.items()) if refs else ""
        print(f"{r['id']:<{width}}  {r['status']:<9} {r['count']}/{r['expect_count']}  {where}{more}{refs}")
        if a.dis:
            for h in r["hits"][:6]:
                pc0 = int(h["address"], 16)
                for pc in range(pc0 - 4 * a.dis, pc0 + 4 * a.dis + 4, 4):
                    if base <= pc < base + len(img.data):
                        w = img.words[(pc - base) // 4]
                        mark = ">" if pc == pc0 else " "
                        print(f"      {mark}{pc:#010x}: {w:08x}  {disasm(pc, w)}")
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("summary: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    main()
