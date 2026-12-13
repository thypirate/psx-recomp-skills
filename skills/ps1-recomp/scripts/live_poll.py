"""Record a playtester's own session through the runtime's debug server, without slowing it down.

Usage (python3, or the toolchain's own python where python3 is a store stub; run with -I):
  python3 -I live_poll.py --port 4390 --out session.jsonl \
      [--cmd '{"cmd":"mod_cmd","name":"my_mod","args":"trace 150"}' ...] [--every 1.0] \
      [--gone-after 20] [--max-minutes 20]

Start it before the player launches the game (from a kit script that sets PSX_DEBUG_SERVER=1 and --debug-port on
a port no other tool uses). It waits for the debug server, then once per --every seconds sends each --cmd (one JSON
request per connection, as the PSXRecomp debug server expects at the time of writing; check yours) and appends one
JSON line {"t": seconds since start, "replies": [...]} to --out. It stops --gone-after seconds after the game stops
answering, or after --max-minutes.

Without --cmd it asks only for "ping" (frame counter). Add cheap commands only: counters, game-state words, a
ring-buffer trace. Never screenshots or bursts: they make the host late and change the run you are recording.
A reply that carries a growing counter plus the last N trace entries can be merged later by the counter.

MIT License, the psx-recomp-skills authors.
"""
import argparse
import json
import socket
import time


def call(port, req, timeout):
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.sendall((json.dumps(req) + "\n").encode())
        buf = b""
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf += chunk
            text = buf.strip()
            for candidate in (text, text.split(b"\n", 1)[0].strip()):
                if candidate.startswith(b"{") and candidate.endswith(b"}"):
                    try:
                        return json.loads(candidate)
                    except json.JSONDecodeError:
                        pass
        return json.loads(buf.strip() or b"{}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cmd", action="append", default=[], help="a JSON request object; repeat for several")
    ap.add_argument("--every", type=float, default=1.0)
    ap.add_argument("--gone-after", type=float, default=20.0)
    ap.add_argument("--max-minutes", type=float, default=20.0)
    ap.add_argument("--timeout", type=float, default=3.0)
    a = ap.parse_args()
    cmds = [json.loads(c) for c in a.cmd] or [{"cmd": "ping"}]
    t0 = time.monotonic()
    seen, gone_at, next_id = False, None, 1
    with open(a.out, "a", encoding="utf-8") as f:
        while time.monotonic() - t0 < a.max_minutes * 60:
            replies = []
            try:
                for c in cmds:
                    req = dict(c, id=next_id)
                    next_id += 1
                    replies.append(call(a.port, req, a.timeout))
                f.write(json.dumps({"t": round(time.monotonic() - t0, 2), "replies": replies}) + "\n")
                f.flush()
                seen, gone_at = True, None
            except OSError:
                if seen:
                    gone_at = gone_at or time.monotonic()
                    if time.monotonic() - gone_at > a.gone_after:
                        break
            time.sleep(a.every)


if __name__ == "__main__":
    main()
