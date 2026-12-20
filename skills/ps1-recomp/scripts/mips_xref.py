"""Small MIPS R3000 helper for when no disassembler is installed: disassemble, find who builds an address, list
call targets, and score candidate load bases of a headerless overlay.

Usage (python3, or python where python3 is a store stub; run with -I, the input is disc data):
  python3 -I mips_xref.py dis   FILE [--load ADDR] START COUNT        disassemble COUNT words from START
  python3 -I mips_xref.py xref  FILE [--load ADDR] [--gp GP] VALUE    lui+addiu/ori/load/store pairs and jal/j to VALUE
        with --gp (the value the startup stub puts in $gp) also the accesses relative to $gp
  python3 -I mips_xref.py jals  FILE [--load ADDR] [--into LO HI]     jal targets (optionally only those in [LO, HI))
  python3 -I mips_xref.py bases OVERLAY [--top 5] [--lo ADDR --hi ADDR]
        score load bases for a headerless overlay by its own internal calls

FILE is a PS-X EXE (load address from its header) or a raw image with --load ADDR. Addresses are hex. An
EXE can be linked without the 0x80 prefix (KUSEG); dis, xref and jals accept either form of an address.

"bases" works because an overlay's own jal targets are absolute addresses: at the right base nearly every internal
jal lands on a function start (an "addiu sp,sp,-N" prologue, or the word after "jr ra" + delay slot). It votes for
base = target - offset over all prologue offsets, then scores the top candidates. On one game the right base scored
160/160, 233/234 and 241/241 for three overlays, wrong ones under 10%. It is a cross-check (inference); the loader's
code and a runtime RAM read are the evidence.

The decoder covers the R3000 integer set plus COP0/COP2 moves, enough for reading control flow; it is not a full
disassembler. Writes nothing.
"""

import argparse
import struct
import sys
from collections import Counter
from pathlib import Path

REG = ("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra").split()
SPECIAL = {0: "sll", 2: "srl", 3: "sra", 4: "sllv", 6: "srlv", 7: "srav", 8: "jr", 9: "jalr", 12: "syscall",
           13: "break", 16: "mfhi", 17: "mthi", 18: "mflo", 19: "mtlo", 24: "mult", 25: "multu", 26: "div",
           27: "divu", 32: "add", 33: "addu", 34: "sub", 35: "subu", 36: "and", 37: "or", 38: "xor", 39: "nor",
           42: "slt", 43: "sltu"}
IMM = {8: "addi", 9: "addiu", 10: "slti", 11: "sltiu", 12: "andi", 13: "ori", 14: "xori"}
MEM = {32: "lb", 33: "lh", 34: "lwl", 35: "lw", 36: "lbu", 37: "lhu", 38: "lwr", 40: "sb", 41: "sh", 42: "swl",
       43: "sw", 46: "swr", 50: "lwc2", 58: "swc2"}
BR = {4: "beq", 5: "bne", 6: "blez", 7: "bgtz"}


def phys(a):
    """The same RAM byte has a KUSEG, a KSEG0 and a KSEG1 address; compare without the segment bits."""
    return a & 0x1FFFFFFF


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def load(path, load_addr):
    data = Path(path).read_bytes()
    if data[:8] == b"PS-X EXE":
        t_addr, t_size = struct.unpack_from("<II", data, 0x18)
        return t_addr, data[0x800:0x800 + t_size]
    if load_addr is None:
        sys.exit(f"{path}: not a PS-X EXE; give --load ADDR")
    return load_addr, data


def words(base, data):
    for off in range(0, len(data) - 3, 4):
        yield base + off, struct.unpack_from("<I", data, off)[0]


def dis(pc, w):
    op, rs, rt, rd = w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
    sa, fn, imm = (w >> 6) & 31, w & 63, w & 0xFFFF
    if w == 0:
        return "nop"
    if op == 0:
        n = SPECIAL.get(fn, f"special.{fn:#x}")
        if fn in (0, 2, 3):
            return f"{n} {REG[rd]},{REG[rt]},{sa}"
        if fn == 8:
            return f"jr {REG[rs]}"
        if fn == 9:
            return f"jalr {REG[rd]},{REG[rs]}"
        if fn in (16, 18):
            return f"{n} {REG[rd]}"
        if fn in (17, 19):
            return f"{n} {REG[rs]}"
        if fn in (24, 25, 26, 27):
            return f"{n} {REG[rs]},{REG[rt]}"
        if fn in (12, 13):
            return n
        return f"{n} {REG[rd]},{REG[rs]},{REG[rt]}"
    if op == 1:
        n = ("bltz", "bgez")[rt & 1] + ("al" if rt & 0x10 else "")
        return f"{n} {REG[rs]},{pc + 4 + (s16(imm) << 2):#010x}"
    if op in (2, 3):
        return f"{('j', 'jal')[op - 2]} {(pc & 0xF0000000) | ((w & 0x3FFFFFF) << 2):#010x}"
    if op in BR:
        regs = f"{REG[rs]},{REG[rt]}" if op in (4, 5) else REG[rs]
        return f"{BR[op]} {regs},{pc + 4 + (s16(imm) << 2):#010x}"
    if op == 15:
        return f"lui {REG[rt]},{imm:#06x}"
    if op in IMM:
        v = imm if op in (12, 13, 14) else s16(imm)
        return f"{IMM[op]} {REG[rt]},{REG[rs]},{v:#x}" if v >= 0 else f"{IMM[op]} {REG[rt]},{REG[rs]},-{-v:#x}"
    if op in MEM:
        return f"{MEM[op]} {REG[rt]},{s16(imm)}({REG[rs]})"
    if op in (16, 18):
        sub = {0: "mfc", 2: "cfc", 4: "mtc", 6: "ctc"}.get(rs)
        if sub:
            return f"{sub}{op - 16 if op == 16 else 2} {REG[rt]},${rd}"
        return f"cop{0 if op == 16 else 2} {w & 0x1FFFFFF:#x}"
    return f".word {w:#010x}"


def is_prologue(w):
    return w >> 26 == 9 and (w >> 21) & 31 == 29 and (w >> 16) & 31 == 29 and s16(w & 0xFFFF) < 0


def is_jr_ra(w):
    return w == 0x03E00008


def function_starts(base, data):
    starts = set()
    ws = list(words(base, data))
    for i, (pc, w) in enumerate(ws):
        if is_prologue(w):
            starts.add(pc)
        if is_jr_ra(w) and i + 2 < len(ws):
            starts.add(ws[i + 2][0])
    return starts


def cmd_dis(a):
    base, data = load(a.file, a.load)
    for pc, w in words(base, data):
        if phys(a.start) <= phys(pc) < phys(a.start) + 4 * a.count:
            print(f"{pc:#010x}: {w:08x}  {dis(pc, w)}")


def cmd_xref(a):
    base, data = load(a.file, a.load)
    ws = list(words(base, data))
    want = phys(a.value)
    his = {(want + 0x8000) >> 16 & 0x1FFF, want >> 16}
    for i, (pc, w) in enumerate(ws):
        op = w >> 26
        if op in (2, 3) and phys((pc & 0xF0000000) | ((w & 0x3FFFFFF) << 2)) == want:
            print(f"{pc:#010x}: {dis(pc, w)}")
        if a.gp is not None and (w >> 21) & 31 == 28 and (op == 9 or op in MEM) and phys(a.gp + s16(w & 0xFFFF)) == want:
            print(f"{pc:#010x}: {dis(pc, w)}  ($gp-relative)")
        if op == 15 and w & 0x1FFF in his:
            reg = (w >> 16) & 31
            for pc2, w2 in ws[i + 1:i + 16]:  # a short window; the pair is usually close
                op2 = w2 >> 26
                if (w2 >> 21) & 31 != reg:
                    continue
                full = ((w & 0xFFFF) << 16) + (s16(w2 & 0xFFFF) if op2 != 13 else w2 & 0xFFFF)
                if (op2 in (9, 13) or op2 in MEM) and phys(full) == want:
                    print(f"{pc:#010x}: {dis(pc, w)}  ...  {pc2:#010x}: {dis(pc2, w2)}")
                    break


def cmd_jals(a):
    base, data = load(a.file, a.load)
    hits = Counter()
    for pc, w in words(base, data):
        if w >> 26 == 3:
            t = (pc & 0xF0000000) | ((w & 0x3FFFFFF) << 2)
            if a.into is None or phys(a.into[0]) <= phys(t) < phys(a.into[1]):
                hits[t] += 1
    for t, n in sorted(hits.items()):
        print(f"{t:#010x}  {n} call(s)")


def cmd_bases(a):
    data = Path(a.file).read_bytes()
    size = len(data) - len(data) % 4
    rel = function_starts(0, data[:size])
    jals = [((w & 0x3FFFFFF) << 2) | 0x80000000 for _, w in words(0, data[:size]) if w >> 26 == 3]
    if not jals or not rel:
        sys.exit("no jal or no function starts in the file: is it code?")
    votes = Counter()
    for t in jals:
        for off in rel:
            b = t - off
            if a.lo <= b < a.hi and b % 4 == 0:
                votes[b] += 1
    print(f"{len(jals)} jal(s), {len(rel)} function start(s), file size {size:#x}")
    for b, _ in votes.most_common(a.top):
        inside = [t for t in jals if b <= t < b + size]
        good = sum(1 for t in inside if t - b in rel)
        print(f"base {b:#010x}: {good}/{len(inside)} internal jals land on a function start "
              f"({100 * good / max(1, len(inside)):.0f}%), end {b + size:#010x}")


def main():
    num = lambda v: int(v, 0)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("dis")
    p.add_argument("file"), p.add_argument("--load", type=num), p.add_argument("start", type=num)
    p.add_argument("count", type=num)
    p.set_defaults(fn=cmd_dis)
    p = sub.add_parser("xref")
    p.add_argument("file"), p.add_argument("--load", type=num), p.add_argument("value", type=num)
    p.add_argument("--gp", type=num, help="value of $gp, to find $gp-relative accesses too")
    p.set_defaults(fn=cmd_xref)
    p = sub.add_parser("jals")
    p.add_argument("file"), p.add_argument("--load", type=num)
    p.add_argument("--into", type=num, nargs=2, metavar=("LO", "HI"))
    p.set_defaults(fn=cmd_jals)
    p = sub.add_parser("bases")
    p.add_argument("file"), p.add_argument("--top", type=int, default=5)
    p.add_argument("--lo", type=num, default=0x80010000), p.add_argument("--hi", type=num, default=0x80200000)
    p.set_defaults(fn=cmd_bases)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
