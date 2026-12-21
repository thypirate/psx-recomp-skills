"""Regression tests for skills/ps1-recomp/scripts/smoke_boot.py with a fake clock, runtime process and debug client.

No runtime, disc or BIOS is needed: the files passed as --exe/--disc/--bios are empty placeholders.
Run: python -m unittest discover -s tests -v
"""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("smoke_boot", ROOT / "skills/ps1-recomp/scripts/smoke_boot.py")
smoke_boot = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke_boot)


class FakeClock:
    def __init__(self):
        self.t = time.time()  # real epoch: report freshness compares file mtimes with it

    def time(self):
        return self.t

    def sleep(self, dt):
        self.t += dt


class FakeProc:
    """The runtime. It exits with exit_code when told to quit, unless it hangs."""

    def __init__(self, exit_code=0, hang=False):
        self.returncode = None
        self.exit_code = exit_code
        self.hang = hang
        self.terminated = False

    def poll(self):
        return self.returncode

    def quit(self):
        if not self.hang:
            self.returncode = self.exit_code

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired("runtime", timeout)
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = 1

    def kill(self):
        self.terminate()


class FakeClient:
    """The debug server. Each "frame" call advances the game by `step` frames."""

    def __init__(self, proc, report_dir, step=10, press_reply=None, report=True, state=4):
        self.proc, self.report_dir, self.step = proc, report_dir, step
        self.press_reply = press_reply if press_reply is not None else {"ok": True}
        self.report, self.state = report, state
        self.frame = 0

    def call(self, cmd, timeout=15, **args):
        if cmd == "frame":
            self.frame += self.step
            return {"ok": True, "frame": self.frame}
        if cmd == "press":
            return dict(self.press_reply)
        if cmd == "read_ram":
            return {"ok": True, "hex": self.state.to_bytes(4, "little").hex()}
        if cmd == "quit":
            if self.report:
                (self.report_dir / "psx_last_run_report.json").write_text(
                    json.dumps({"frame": self.frame, "exit_origin": "tcp_quit"}))
            self.proc.quit()
            return {"ok": True}
        return {"ok": True}


class SmokeBootTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for name in ("runtime.exe", "game.cue", "bios.bin"):
            (self.dir / name).write_bytes(b"")
        self.out = self.dir / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def run_smoke(self, args, proc=None, **client_kw):
        proc = proc or FakeProc()
        client = FakeClient(proc, self.dir, **client_kw)
        clock = FakeClock()
        argv = ["--exe", str(self.dir / "runtime.exe"), "--disc", str(self.dir / "game.cue"),
                "--bios", str(self.dir / "bios.bin"), "--out", str(self.out), "--no-screenshots", *args]
        buf = io.StringIO()
        with mock.patch.object(smoke_boot, "time", clock), \
                mock.patch.object(smoke_boot.subprocess, "Popen", return_value=proc), \
                mock.patch.object(smoke_boot, "connect", return_value=client), \
                mock.patch.object(smoke_boot, "free_port", return_value=1), \
                contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = smoke_boot.main(argv)
        result = json.loads((self.out / "result.json").read_text())
        return code, result, buf.getvalue()

    # A run that does everything right: the control for every negative case below.
    def test_control_passes(self):
        code, r, _ = self.run_smoke(["--until-frame", "100", "--every-frames", "20", "--press", "50:0xFFF7",
                                     "--watch", "state=0x100:4", "--expect-final", "state=4", "--strict"])
        self.assertEqual(code, 0, r)
        self.assertEqual(r["completion"], "until_frame")
        self.assertEqual(r["returncode"], 0)
        self.assertEqual(r["report"], "fresh")
        self.assertEqual(r["rejected_presses"], [])
        self.assertGreaterEqual(r["last_frame"], 100)

    def test_deadline_before_until_frame_fails(self):
        code, r, out = self.run_smoke(["--until-frame", "999", "--seconds", "1", "--every-frames", "1"], step=1)
        self.assertEqual(code, 1)
        self.assertEqual(r["completion"], "deadline")
        self.assertFalse(r["goal"]["checks"]["reached_frame_999"])
        self.assertLess(r["last_frame"], 999)
        self.assertIn("reached_frame_999", out)

    def test_rejected_press_fails(self):
        code, r, _ = self.run_smoke(["--until-frame", "100", "--press", "50:0xFFF7"],
                                    press_reply={"ok": False, "error": "unknown command"})
        self.assertEqual(code, 1)
        self.assertEqual(len(r["rejected_presses"]), 1)
        bad = r["rejected_presses"][0]
        self.assertEqual((bad["asked"], bad["press"], bad["error"]), (50, "0xfff7", "unknown command"))
        self.assertGreaterEqual(bad["frame"], 50)
        self.assertFalse(r["goal"]["checks"]["presses_accepted"])

    def test_press_without_ok_is_rejected(self):
        code, r, _ = self.run_smoke(["--until-frame", "100", "--press", "50:0xFFF7"], press_reply={})
        self.assertEqual(code, 1)
        self.assertEqual(len(r["rejected_presses"]), 1)

    def test_unsent_press_fails(self):
        code, r, _ = self.run_smoke(["--until-frame", "100", "--press", "500:0xFFF7"])
        self.assertEqual(code, 1)
        self.assertFalse(r["goal"]["checks"]["all_presses_sent"])
        self.assertEqual(r["unsent_presses"], [{"asked": 500, "press": "0xfff7"}])

    def test_nonzero_exit_after_quit_fails(self):
        code, r, _ = self.run_smoke(["--until-frame", "100"], proc=FakeProc(exit_code=7))
        self.assertEqual(code, 1)
        self.assertEqual(r["returncode"], 7)
        self.assertFalse(r["liveness"]["checks"]["exit_code_0"])

    def test_forced_termination_fails(self):
        proc = FakeProc(hang=True)
        code, r, _ = self.run_smoke(["--until-frame", "100"], proc=proc)
        self.assertEqual(code, 1)
        self.assertTrue(proc.terminated)
        self.assertTrue(r["forced_stop"])
        self.assertFalse(r["liveness"]["checks"]["exited_without_terminate"])

    def test_frozen_frame_counter_fails(self):
        code, r, _ = self.run_smoke(["--seconds", "3", "--interval", "1"], step=0)
        self.assertEqual(code, 1)
        self.assertFalse(r["liveness"]["checks"]["frames_advanced"])

    def test_stalled_run_ends_early(self):
        # The counter stops at 0: the run ends after --stall-seconds, not at --seconds.
        code, r, out = self.run_smoke(["--until-frame", "100", "--seconds", "300", "--stall-seconds", "5"], step=0)
        self.assertEqual(code, 1)
        self.assertEqual(r["completion"], "stalled")
        self.assertFalse(r["liveness"]["checks"]["frames_kept_advancing"])
        self.assertTrue(r["liveness"]["checks"]["stayed_up"])
        self.assertFalse(r["goal"]["checks"]["reached_frame_100"])
        self.assertIn("frame counter stuck", out)

    def test_stall_check_can_be_turned_off(self):
        code, r, _ = self.run_smoke(["--seconds", "30", "--stall-seconds", "0", "--interval", "1"], step=0)
        self.assertEqual(r["completion"], "deadline")
        self.assertNotIn("frames_kept_advancing", r["liveness"]["checks"])

    def test_stale_report_fails(self):
        stale = self.dir / "psx_last_run_report.json"
        stale.write_text(json.dumps({"frame": 5000, "exit_origin": "tcp_quit"}))
        old = time.time() - 3600
        os.utime(stale, (old, old))
        code, r, _ = self.run_smoke(["--until-frame", "100"], report=False)
        self.assertEqual(code, 1)
        self.assertEqual(r["report"], "stale")
        self.assertFalse(r["liveness"]["checks"]["report_not_stale"])

    def test_time_only_run_still_passes(self):
        code, r, out = self.run_smoke(["--seconds", "3", "--interval", "1"])
        self.assertEqual(code, 0, r)
        self.assertEqual(r["completion"], "deadline")
        self.assertIsNone(r["goal"]["ok"])
        self.assertIn("liveness only", out)

    def test_missing_report_passes_by_default_fails_strict(self):
        code, r, _ = self.run_smoke(["--until-frame", "100"], report=False)
        self.assertEqual(code, 0, r)
        self.assertEqual(r["report"], "missing")
        code, r, _ = self.run_smoke(["--until-frame", "100", "--watch", "state=0x100:4",
                                     "--expect-final", "state=4", "--strict"], report=False)
        self.assertEqual(code, 1)
        self.assertFalse(r["liveness"]["checks"]["report_fresh"])

    def test_wrong_final_state_fails(self):
        code, r, _ = self.run_smoke(["--until-frame", "100", "--every-frames", "20",
                                     "--watch", "state=0x100:4", "--expect-final", "state=4"], state=3)
        self.assertEqual(code, 1)
        self.assertFalse(r["goal"]["checks"]["final state==0x4"])

    def test_no_debug_server_still_writes_result(self):
        proc = FakeProc()
        with mock.patch.object(smoke_boot, "connect", return_value=None):
            code, r = self.run_with_connect_patched(["--until-frame", "100"], proc)
        self.assertEqual(code, 1)
        self.assertEqual(r["completion"], "no_debug_server")
        self.assertFalse(r["liveness"]["checks"]["stayed_up"])

    def test_no_frame_number_quits_and_fails(self):
        proc = FakeProc()
        client = FakeClient(proc, self.dir)
        client.call = lambda cmd, timeout=15, **kw: (proc.quit() or {"ok": True}) if cmd == "quit" else {"ok": True}
        with mock.patch.object(smoke_boot, "connect", return_value=client):
            code, r = self.run_with_connect_patched(["--until-frame", "100"], proc)
        self.assertEqual(code, 1)
        self.assertEqual(r["completion"], "no_frame_number")
        self.assertFalse(r["forced_stop"])  # it was told to quit instead of being left to the terminate timeout

    def run_with_connect_patched(self, args, proc):
        argv = ["--exe", str(self.dir / "runtime.exe"), "--disc", str(self.dir / "game.cue"),
                "--bios", str(self.dir / "bios.bin"), "--out", str(self.out), "--no-screenshots", *args]
        with mock.patch.object(smoke_boot, "time", FakeClock()), \
                mock.patch.object(smoke_boot.subprocess, "Popen", return_value=proc), \
                mock.patch.object(smoke_boot, "free_port", return_value=1), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = smoke_boot.main(argv)
        return code, json.loads((self.out / "result.json").read_text())

    def test_strict_needs_expect_final(self):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            smoke_boot.main(["--exe", str(self.dir / "runtime.exe"), "--disc", str(self.dir / "game.cue"),
                             "--bios", str(self.dir / "bios.bin"), "--strict"])
        self.assertEqual(e.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
