"""Boot smoke test for a PSXRecomp build: launch the runtime headless and muted, watch it over the debug server.

Usage:
  python3 smoke_boot.py --exe <runtime> --disc <game.cue> --bios <bios.bin> \
      [--watch state=0x80xxxxxx:4 ...] [--expect state=4 ...] [--seconds 90] [--interval 10] \
      [--port 4370] [--out analysis/smoke] [--env PSX_BIOS_HLE=0 ...] [--arg EXTRA_RUNTIME_ARG ...]

Starts the runtime with --headless --no-launcher --bios --disc --debug-port (flags of the PSXRecomp runtime at the
time of writing; check yours), with SDL's dummy audio driver, external controllers blocked and PSX_DEBUG_SERVER=1
(Release builds open the debug server only with it). Every --interval seconds it records the frame counter, the
--watch words (little-endian, size 1/2/4) and a screenshot, then sends "quit" and reads the runtime's
psx_last_run_report.json from the executable's folder (the runtime's working directory).

PASS (exit 0) when: the runtime stayed up for the whole window, the frame counter advanced, it quit cleanly over TCP
(when the run report says so), and every --expect NAME=VALUE was seen at least once in the samples.

Find the watch addresses yourself (a game-state variable in the main loop, confirmed by watching it change); this
script contains no game data. Never point --out at a committed folder: screenshots and logs are game output.
"""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

# Test runs make no sound (SDL3 reads SDL_AUDIO_DRIVER, SDL2 SDL_AUDIODRIVER) and take no input from pads that
# happen to be connected (a background pad otherwise feeds input into hidden or headless runs on some systems).
QUIET = {
    "SDL_AUDIO_DRIVER": "dummy", "SDL_AUDIODRIVER": "dummy",
    "SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS": "0", "SDL_XINPUT_ENABLED": "0", "SDL_JOYSTICK_RAWINPUT": "0",
    "SDL_JOYSTICK_HIDAPI": "0", "SDL_JOYSTICK_WGI": "0", "SDL_DIRECTINPUT_ENABLED": "0",
    "SDL_JOYSTICK_DIRECTINPUT": "0", "SDL_JOYSTICK_GAMEINPUT": "0",
}


class Client:
    """One JSON command per connection, as the PSXRecomp debug server expects."""

    def __init__(self, port):
        self.port = port
        self.next_id = 1
        socket.create_connection(("127.0.0.1", port), timeout=5).close()  # reachability probe

    def call(self, cmd, timeout=15, **args):
        req = {"cmd": cmd, "id": self.next_id, **args}
        self.next_id += 1
        with socket.create_connection(("127.0.0.1", self.port), timeout=timeout) as sock:
            sock.sendall((json.dumps(req) + "\n").encode())
            buf = b""
            while True:
                chunk = sock.recv(65536)
                buf += chunk
                # Try the whole buffer first: some replies span several lines, and one line of them can be valid
                # JSON on its own without being the reply.
                whole = buf.strip()
                if whole.startswith(b"{"):
                    try:
                        return json.loads(whole)
                    except json.JSONDecodeError:
                        pass
                first = whole.split(b"\n", 1)[0].strip()
                if first.startswith(b"{") and first.endswith(b"}") and b"\n" in whole:
                    try:
                        return json.loads(first)  # one-line reply followed by unsolicited lines
                    except json.JSONDecodeError:
                        pass
                if not chunk:
                    raise ConnectionError(f"no complete reply to {cmd}: {buf[:200]!r}")


def read_le(client, addr, size):
    r = client.call("read_ram", addr=f"0x{addr:08X}", len=size)
    hexdata = r.get("hex") or r.get("data") or ""
    return int.from_bytes(bytes.fromhex(hexdata[: size * 2]), "little") if hexdata else None


def parse_watch(spec):
    try:
        name, rest = spec.split("=", 1)
        addr, size = (rest.split(":", 1) + ["4"])[:2]
        size = int(size, 0)
        if size not in (1, 2, 4):
            raise ValueError("size must be 1, 2 or 4")
        return name, (int(addr, 0), size)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"--watch {spec!r}: expected NAME=ADDR[:SIZE] ({e})")


def parse_expect(spec):
    try:
        name, value = spec.split("=", 1)
        return name, int(value, 0)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--expect {spec!r}: expected NAME=VALUE")


def connect(port, proc, deadline):
    while time.time() < deadline:
        if proc.poll() is not None:
            return None
        try:
            return Client(port)
        except OSError:
            time.sleep(0.5)
    return None


def port_in_use(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        return True
    except OSError:
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", type=Path, required=True, help="the recompiled runtime executable")
    ap.add_argument("--disc", type=Path, required=True, help="the user's disc (.cue)")
    ap.add_argument("--bios", type=Path, required=True, help="the user's BIOS file")
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--interval", type=float, default=10)
    ap.add_argument("--port", type=int, default=4370, help="debug port; use a free one per agent")
    ap.add_argument("--out", type=Path, default=Path("analysis/smoke"), help="output folder (gitignored)")
    ap.add_argument("--watch", type=parse_watch, action="append", default=[], metavar="NAME=ADDR[:SIZE]")
    ap.add_argument("--expect", type=parse_expect, action="append", default=[], metavar="NAME=VALUE")
    ap.add_argument("--env", action="append", default=[], metavar="K=V",
                    help="extra runtime environment, e.g. PSX_BIOS_HLE=0 for the full LLE BIOS boot")
    ap.add_argument("--arg", action="append", default=[], metavar="ARG", help="extra runtime argument")
    ap.add_argument("--no-screenshots", action="store_true")
    a = ap.parse_args()

    watch = dict(a.watch)
    for name, _ in a.expect:
        if name not in watch:
            ap.error(f"--expect {name}=... needs a matching --watch {name}=ADDR[:SIZE]")
    for p in (a.exe, a.disc, a.bios):
        if not p.exists():
            ap.error(f"{p} does not exist")
    if port_in_use(a.port):
        ap.error(f"port {a.port} already answers: another runtime (maybe a stale run or another agent) owns it; "
                 "pick another --port rather than killing processes you did not start")

    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    exe = a.exe.resolve()
    cmd = [str(exe), "--headless", "--no-launcher", "--bios", str(a.bios.resolve()),
           "--disc", str(a.disc.resolve()), "--debug-port", str(a.port), *a.arg]
    env = {**os.environ, **QUIET, "PSX_DEBUG_SERVER": "1"}
    for kv in a.env:
        k, _, v = kv.partition("=")
        env[k] = v
    log = (out / "runtime.log").open("w")
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=exe.parent, stdout=log, stderr=subprocess.STDOUT, env=env)
    samples, stayed_up = [], False
    try:
        client = connect(a.port, proc, time.time() + 30)
        if client is None:
            print("FAIL: debug server never answered (Release build without PSX_DEBUG_SERVER=1? wrong flags?)",
                  file=sys.stderr)
            return 1
        try:
            print("bios_info:", json.dumps(client.call("bios_info"))[:300])
        except (OSError, ConnectionError) as e:
            print("bios_info unavailable:", e)
        start = time.time()
        while time.time() - start < a.seconds:
            if proc.poll() is not None:
                print(f"FAIL: runtime exited with {proc.returncode} at {time.time() - start:.0f}s")
                break
            ping = client.call("ping")
            row = {"t": round(time.time() - start, 1), "frame": ping.get("frame")}
            row.update({k: read_le(client, addr, n) for k, (addr, n) in watch.items()})
            if not a.no_screenshots:
                shot = out / f"sample_{len(samples):02d}.png"
                row["shot"] = client.call("screenshot_file", path=str(shot)).get("ok")
            samples.append(row)
            print(json.dumps(row))
            time.sleep(a.interval)
        else:
            stayed_up = True
        try:
            client.call("quit", timeout=5)
        except (OSError, ConnectionError):
            pass
    finally:
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.terminate()  # only the process this script started
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        log.close()
        (out / "samples.json").write_text(json.dumps(samples, indent=1))

    report = exe.parent / "psx_last_run_report.json"
    rep = {}
    if report.exists() and report.stat().st_mtime >= t0 - 1:  # not a report left by an earlier run
        shutil.copy(report, out / "psx_last_run_report.json")
        rep = json.loads(report.read_text(errors="replace"))
    frames = [s["frame"] for s in samples if isinstance(s.get("frame"), int)]
    checks = {
        "stayed_up": stayed_up,
        "frames_advanced": (len(frames) >= 2 and frames[-1] > frames[0]) or (rep.get("frame") or 0) > 0,
    }
    if rep:
        checks["clean_quit"] = rep.get("exit_origin") in (None, "tcp_quit")
    for name, value in a.expect:
        checks[f"{name}=={value:#x}"] = any(s.get(name) == value for s in samples)
    ok = all(checks.values())
    print(json.dumps({"checks": checks, "report_frame": rep.get("frame"),
                      "seen": {k: sorted({s.get(k) for s in samples}, key=str) for k in watch}}))
    print("PASS" if ok else "FAIL", f"({len(samples)} samples, output in {out})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
