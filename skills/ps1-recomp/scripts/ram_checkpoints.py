"""RAM checkpoints for build-to-build identity: hash guest RAM at fixed frames, then compare two runs.

Usage (python3, or the toolchain's own python where python3 is a store stub; run with -I):
  python3 -I ram_checkpoints.py run --exe <runtime> --disc <game.cue> --bios <bios.bin> --out A.json \
      --at 300,600,900 [--slot N] [--memcard-dir DIR] [--ready ADDR:SIZE=VALUE] [--press FRAME:MASK[:HOLD] ...] \
      [--exclude LO-HI ...] [--dump-dir DIR] [--env K=V ...] [--arg EXTRA ...] [--port 0] [--timeout 600]
  python3 -I ram_checkpoints.py compare A.json B.json [--words 20]

"run" starts one build headless and muted with the debug server on (PSX_DEBUG_SERVER=1; --headless, --no-launcher,
--bios, --disc, --debug-port and, with --slot, PSX_LOAD_SLOT: names of the PSXRecomp runtime at the time of writing,
check yours). It waits for the first frame and, with --ready, until a word holds its value (for example the
game-state word reading "gameplay" after a savestate load); that only gates the start. Frames are the debug server's
frame counter, absolute from process start: a frame number taken when a poll happens to notice a change varies with
wall-clock timing, so never anchor checkpoints to it. For every --at frame it pauses the host, reads main RAM (2 MB at 0x80000000) and the 1 KB scratchpad, zeroes the --exclude ranges, and
records a SHA-256 of the whole and of each 64 KB block, plus the frame it really stopped at. --press steps are sent
while paused at their frame (PS1 active-low mask, 0 = pressed; HOLD frames, default 2). At the end it sends "quit"
and stops only the process it started.

"compare" pairs the checkpoints of two runs by index. A pair whose stop frames differ is reported as OFFSET, not as a
difference: a host pause can land a frame or two late, and that alone changes RAM. Re-run those, or add exact-frame
pausing to the runtime. A pair with equal frames and different hashes lists the differing 64 KB blocks and, when
both runs kept --dump-dir dumps, the first differing words. Exit 0 = all pairs identical, 1 = a difference, 2 = only
offsets or missing checkpoints (not decided), 3 = usage or run error.

What a pass means: these two builds left guest RAM identical at these frames, for this start and input. It says
nothing about frames, inputs and levels you did not run, or about what is drawn. See references/ram-equivalence.md.

The script contains no game data. Its outputs (hashes, dumps) are game output: keep them in a gitignored folder.
The debug commands it uses (frame, host_pause, read_ram, press, quit) existed in the framework version it was
written against; check yours.
"""

import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

QUIET = {
    "SDL_AUDIO_DRIVER": "dummy", "SDL_AUDIODRIVER": "dummy",
    "SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS": "0", "SDL_XINPUT_ENABLED": "0", "SDL_JOYSTICK_RAWINPUT": "0",
    "SDL_JOYSTICK_HIDAPI": "0", "SDL_JOYSTICK_WGI": "0", "SDL_DIRECTINPUT_ENABLED": "0",
    "SDL_JOYSTICK_DIRECTINPUT": "0", "SDL_JOYSTICK_GAMEINPUT": "0",
    # Some pads (a Steam Controller) get past the driver switches: ignore every device but one that does not exist.
    "SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT": "0x0001/0x0001",
}
RAM_BASE, RAM_SIZE, BLOCK = 0x80000000, 2 * 1024 * 1024, 64 * 1024
SCRATCH_BASE, SCRATCH_SIZE = 0x1F800000, 1024


def call(port, cmd, timeout=60, **args):
    """One JSON command per connection, as the PSXRecomp debug server expects; the reply is one JSON line."""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.sendall((json.dumps({"cmd": cmd, "id": 1, **args}) + "\n").encode())
        buf = b""
        while True:
            chunk = sock.recv(1 << 20)
            if not chunk:
                break
            buf += chunk
            line = buf.split(b"\n", 1)[0].strip()
            if b"\n" in buf and line.startswith(b"{"):
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    pass
        return json.loads(buf.strip() or b"{}")


def frame(port):
    return int(call(port, "frame", timeout=10).get("frame") or 0)


def read(port, addr, size):
    return bytes.fromhex(call(port, "read_ram", addr=f"0x{addr:08X}", len=size)["hex"])


def wait(pred, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if pred():
                return True
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.03)
    return False


def settle(port):
    """Frame number once the paused host has stopped advancing."""
    a = frame(port)
    while True:
        time.sleep(0.02)
        b = frame(port)
        if b == a:
            return b
        a = b


def pause_at(port, target, seconds):
    if not wait(lambda: frame(port) >= target - 2, seconds):
        raise TimeoutError(f"frame {target} not reached")
    call(port, "host_pause", on=1)
    got = settle(port)
    while got < target:  # step until the target; may overshoot by a frame on some versions
        call(port, "host_pause", on=0)
        call(port, "host_pause", on=1)
        got = settle(port)
    return got


def parse_range(s):
    lo, hi = (int(x, 0) for x in s.split("-"))
    if not RAM_BASE <= lo < hi <= RAM_BASE + RAM_SIZE:
        raise argparse.ArgumentTypeError(f"exclude range {s} is not inside main RAM")
    return lo, hi


def snapshot(port, excludes):
    ram = bytearray(read(port, RAM_BASE, RAM_SIZE))
    for lo, hi in excludes:
        ram[lo - RAM_BASE:hi - RAM_BASE] = bytes(hi - lo)
    scratch = read(port, SCRATCH_BASE, SCRATCH_SIZE)
    blocks = [hashlib.sha256(ram[i:i + BLOCK]).hexdigest()[:16] for i in range(0, RAM_SIZE, BLOCK)]
    return bytes(ram), scratch, {
        "ram": hashlib.sha256(ram).hexdigest(), "scratchpad": hashlib.sha256(scratch).hexdigest()[:16],
        "blocks": blocks}


def free_port():
    """A loopback port nobody listens on now, chosen by the OS (bind to port 0).

    The runtime may bind its debug port exclusively (SO_EXCLUSIVEADDRUSE on Windows): on an occupied port its
    server does not start, and a client on that port talks to whatever holds it.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run(a):
    exe = Path(a.exe).resolve()
    if a.port == 0:
        a.port = free_port()
    steps = sorted([(f, "check", None) for f in a.at] + [(p[0], "press", p[1:]) for p in a.press])
    env = {**os.environ, **QUIET, "PSX_DEBUG_SERVER": "1"}
    if a.slot is not None:
        env["PSX_LOAD_SLOT"] = str(a.slot)
    env.update(dict(kv.split("=", 1) for kv in a.env))
    cmd = [str(exe), "--headless", "--no-launcher", "--bios", a.bios, "--disc", a.disc, "--debug-port", str(a.port)]
    if a.memcard_dir:
        cmd += ["--memcard-dir", a.memcard_dir]
    cmd += a.arg
    try:
        socket.create_connection(("127.0.0.1", a.port), timeout=1).close()
        sys.exit(f"port {a.port} is already in use: pick another --port; never stop a process you did not start")
    except OSError:
        pass
    out = Path(a.out)
    dump = Path(a.dump_dir) if a.dump_dir else None
    if dump:
        dump.mkdir(parents=True, exist_ok=True)
    res = {"exe": str(exe), "exe_sha256": hashlib.sha256(exe.read_bytes()).hexdigest(), "slot": a.slot,
           "ready": a.ready, "excludes": [f"0x{lo:08X}-0x{hi:08X}" for lo, hi in a.exclude], "env": a.env,
           "port": a.port, "checkpoints": [], "presses": []}
    log = open(out.with_suffix(".log"), "w")
    proc = subprocess.Popen(cmd, cwd=exe.parent, env=env, stdout=log, stderr=subprocess.STDOUT)
    res["pid"] = proc.pid
    try:
        if not wait(lambda: frame(a.port) > 0, a.timeout):
            raise TimeoutError("no frame from the debug server")
        if a.ready:
            addr_size, value = a.ready.split("=")
            addr, size = (int(x, 0) for x in addr_size.split(":"))
            want = int(value, 0)
            if not wait(lambda: int.from_bytes(read(a.port, addr, size), "little") == want, a.timeout):
                raise TimeoutError(f"--ready {a.ready} never held")
        res["ready_seen_at"] = frame(a.port)  # informational: depends on polling, not used as an anchor
        base = 0
        for rel, kind, extra in steps:
            got = pause_at(a.port, base + rel, a.timeout)
            if kind == "check":
                ram, scratch, h = snapshot(a.port, a.exclude)
                row = {"want": rel, "got": got - base, **h}
                if dump:
                    stem = dump / f"{out.stem}-{rel}"
                    stem.with_suffix(".ram").write_bytes(ram)
                    stem.with_suffix(".spad").write_bytes(scratch)
                    row["dump"] = str(stem.with_suffix(".ram"))
                res["checkpoints"].append(row)
            else:
                mask, hold = extra
                r = call(a.port, "press", buttons=mask, frames=hold)
                res["presses"].append({"want": rel, "got": got - base, "mask": f"0x{mask:04X}", "ok": r.get("ok", r)})
            call(a.port, "host_pause", on=0)
            print(json.dumps({"step": kind, "want": rel, "got": got - base}), flush=True)
    except Exception as e:  # recorded, then the run is stopped cleanly
        res["error"] = repr(e)
        print("ERROR", repr(e), flush=True)
    finally:
        try:
            call(a.port, "quit", timeout=5)
            proc.wait(30)
        except Exception:
            proc.terminate()  # only the process this script started
            try:
                proc.wait(20)
            except subprocess.TimeoutExpired:
                proc.kill()
        res["exit"] = proc.returncode
        log.close()
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps({"out": str(out), "checkpoints": len(res["checkpoints"]), "error": res.get("error"),
                      "exit": res["exit"]}))
    return 3 if "error" in res else 0


def compare(a):
    ja, jb = (json.loads(Path(p).read_text()) for p in (a.a, a.b))
    ca, cb = ja.get("checkpoints", []), jb.get("checkpoints", [])
    same = diff = offset = 0
    if ja.get("excludes") != jb.get("excludes"):
        print("WARNING: the runs excluded different ranges")
    for i in range(max(len(ca), len(cb))):
        if i >= len(ca) or i >= len(cb):
            print(f"#{i}: MISSING in {'A' if i >= len(ca) else 'B'}")
            offset += 1
            continue
        x, y = ca[i], cb[i]
        tag = f"#{i} frame {x['want']}"
        if x["got"] != y["got"]:
            print(f"{tag}: OFFSET (A stopped at {x['got']}, B at {y['got']}): not comparable, re-run")
            offset += 1
        elif x["ram"] == y["ram"] and x["scratchpad"] == y["scratchpad"]:
            print(f"{tag}: identical")
            same += 1
        else:
            diff += 1
            blocks = [f"0x{RAM_BASE + k * BLOCK:08X}" for k, (p, q) in enumerate(zip(x["blocks"], y["blocks"])) if p != q]
            sp = "" if x["scratchpad"] == y["scratchpad"] else " + scratchpad"
            print(f"{tag}: DIFFERS in 64 KB blocks {' '.join(blocks) or '(none)'}{sp}")
            if x.get("dump") and y.get("dump") and Path(x["dump"]).exists() and Path(y["dump"]).exists():
                ra, rb = Path(x["dump"]).read_bytes(), Path(y["dump"]).read_bytes()
                words = [o for o in range(0, min(len(ra), len(rb)), 4) if ra[o:o + 4] != rb[o:o + 4]]
                print(f"    {len(words)} differing words; first {min(a.words, len(words))}:")
                for o in words[:a.words]:
                    print(f"    0x{RAM_BASE + o:08X}: A {int.from_bytes(ra[o:o + 4], 'little'):08X}"
                          f"  B {int.from_bytes(rb[o:o + 4], 'little'):08X}")
    print(json.dumps({"identical": same, "differ": diff, "offset_or_missing": offset}))
    return 1 if diff else (2 if offset else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("run")
    r.add_argument("--exe", required=True)
    r.add_argument("--disc", required=True)
    r.add_argument("--bios", required=True)
    r.add_argument("--out", required=True, help="JSON output; a .log of the runtime's output is written beside it")
    r.add_argument("--at", required=True, type=lambda s: [int(x, 0) for x in s.split(",")],
                   help="checkpoint frames, absolute debug-server frame numbers (comma-separated)")
    r.add_argument("--slot", type=int, help="savestate file slot to load at start (PSX_LOAD_SLOT)")
    r.add_argument("--memcard-dir")
    r.add_argument("--ready", help="ADDR:SIZE=VALUE that must hold before the first step (size 1, 2 or 4, little-endian)")
    r.add_argument("--press", action="append", default=[],
                   type=lambda s: [int(x, 0) for x in s.split(":")] + ([2] if s.count(":") == 1 else []),
                   help="FRAME:MASK[:HOLD] (absolute frame)")
    r.add_argument("--exclude", action="append", default=[], type=parse_range,
                   help="LO-HI main-RAM range zeroed before hashing (for example a known host-timing word)")
    r.add_argument("--dump-dir", help="also keep raw RAM dumps (game data: gitignored folder only)")
    r.add_argument("--env", action="append", default=[], help="extra environment K=V (options pinned per run)")
    r.add_argument("--arg", action="append", default=[], help="extra runtime argument")
    r.add_argument("--port", type=int, default=0,
                   help="debug port; 0 (default) picks a free one, so a game already on a fixed port is never involved")
    r.add_argument("--timeout", type=float, default=600)
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--words", type=int, default=20)
    a = ap.parse_args()
    return run(a) if a.mode == "run" else compare(a)


if __name__ == "__main__":
    sys.exit(main())
