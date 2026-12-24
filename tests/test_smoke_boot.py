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

    def __init__(self, proc, report_dir, step=10, press_reply=None, report=True, state=4, state_fn=None, ram=None):
        self.proc, self.report_dir, self.step = proc, report_dir, step
        self.press_reply = press_reply if press_reply is not None else {"ok": True}
        self.report, self.state = report, state
        self.state_fn, self.ram = state_fn, ram  # a changing value; or a value per address
        self.frame = 0

    def call(self, cmd, timeout=15, **args):
        if cmd == "frame":
            self.frame += self.step
            return {"ok": True, "frame": self.frame}
        if cmd == "press":
            return dict(self.press_reply)
        if cmd == "read_ram":
            if self.ram is not None:
                value = self.ram.get(int(args["addr"], 16), 0)
            else:
                value = self.state_fn() if self.state_fn else self.state
            return {"ok": True, "hex": value.to_bytes(4, "little").hex()}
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

    def run_smoke(self, args, proc=None, log_text="", **client_kw):
        proc = proc or FakeProc()

        def popen(cmd, cwd, stdout, stderr, env):
            stdout.write(log_text)
            return proc
        client = FakeClient(proc, self.dir, **client_kw)
        clock = FakeClock()
        argv = ["--exe", str(self.dir / "runtime.exe"), "--disc", str(self.dir / "game.cue"),
                "--bios", str(self.dir / "bios.bin"), "--out", str(self.out), "--no-screenshots", *args]
        buf = io.StringIO()
        with mock.patch.object(smoke_boot, "time", clock), \
                mock.patch.object(smoke_boot.subprocess, "Popen", side_effect=popen), \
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

    def test_immediate_rerun_cannot_reuse_clean_report(self):
        args = ["--strict", "--watch", "state=256", "--expect-final", "state=4", "--seconds", "3", "--interval", "1"]
        self.assertEqual(self.run_smoke(args)[0], 0)
        code, result, _ = self.run_smoke(args, report=False)
        self.assertEqual(code, 1)
        self.assertEqual(result["report"], "stale")

    def test_invalid_report_still_writes_a_failed_verdict(self):
        call = FakeClient.call

        def malformed(client, cmd, **kwargs):
            reply = call(client, cmd, **kwargs)
            if cmd == "quit":
                (self.dir / "psx_last_run_report.json").write_text("{")
            return reply

        with mock.patch.object(FakeClient, "call", malformed):
            code, result, _ = self.run_smoke(["--seconds", "3", "--interval", "1"])
        self.assertEqual(code, 1)
        self.assertEqual(result["report"], "invalid")
        self.assertEqual(result["last_sample_age_seconds"], 1)

    def test_changed_report_with_same_timestamp_is_fresh(self):
        report = self.dir / "psx_last_run_report.json"
        report.write_text(json.dumps({"frame": 999, "exit_origin": "tcp_quit"}))
        stamp = report.stat().st_mtime_ns
        quit_call = FakeClient.call

        def fixed_timestamp(client, cmd, **kwargs):
            reply = quit_call(client, cmd, **kwargs)
            if cmd == "quit":
                os.utime(report, ns=(stamp, stamp))
            return reply

        with mock.patch.object(FakeClient, "call", fixed_timestamp):
            code, result, _ = self.run_smoke(["--clean-quit", "--seconds", "3", "--interval", "1"])
        self.assertEqual(code, 0, result)
        self.assertEqual(result["report_frame"], result["last_frame"])

    def test_unmet_expect_checked_only_once_per_sample(self):
        with mock.patch.object(smoke_boot, "holds", wraps=smoke_boot.holds) as holds:
            code, result, _ = self.run_smoke(["--seconds", "1", "--max-seconds", "30", "--interval", "2",
                                              "--watch", "state=256", "--expect", "state=3"])
        self.assertEqual(code, 1)
        self.assertEqual(holds.call_count, result["samples"])

    def test_reserved_and_duplicate_watches_are_usage_errors(self):
        for names in [("frame",), ("t",), ("shot",), ("state", "state")]:
            with self.subTest(names=names), self.assertRaises(SystemExit) as exc:
                self.run_smoke(["--seconds", "1"] + ["--watch=" + name + "=256" for name in names])
            self.assertEqual(exc.exception.code, 2)

    def test_streak_reset_and_first_index_during_extension(self):
        states = iter([4, 3, 4, 4, 4])
        code, result, _ = self.run_smoke(["--seconds", "2", "--max-seconds", "6", "--interval", "1",
                                           "--watch", "state=256", "--expect", "state=4", "--expect", "state=4"],
                                          state_fn=lambda: next(states))
        self.assertEqual(code, 0, result)
        self.assertEqual(result["first_met_at_sample"], {"state==0x4": 2})
        self.assertEqual(result["samples"], 4)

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


    # Options the ports' own copies had (a slow PC, compound goals, a strict quit without a final state).
    def test_max_seconds_extends_until_expect_met(self):
        client_state = iter([1] * 40 + [4] * 1000)
        code, r, out = self.run_smoke(["--seconds", "10", "--max-seconds", "600", "--interval", "1",
                                       "--watch", "state=0x100:4", "--expect", "state=4"],
                                      state_fn=lambda: next(client_state))
        self.assertEqual(code, 0, r)
        self.assertEqual(r["completion"], "deadline")
        self.assertIn("not met after 10s", out)
        self.assertGreater(r["samples"], 10)
        self.assertLess(r["samples"], 100)

    def test_max_seconds_gives_up_and_fails(self):
        code, r, _ = self.run_smoke(["--seconds", "5", "--max-seconds", "20", "--interval", "1",
                                     "--watch", "state=0x100:4", "--expect", "state=4"], state=3)
        self.assertEqual(code, 1)
        self.assertFalse(r["goal"]["checks"]["state==0x4 x2"])
        self.assertLessEqual(r["samples"], 21)

    def test_without_max_seconds_the_run_ends_at_seconds(self):
        code, r, _ = self.run_smoke(["--seconds", "5", "--interval", "1",
                                     "--watch", "state=0x100:4", "--expect", "state=4"], state=3)
        self.assertEqual(code, 1)
        self.assertLessEqual(r["samples"], 6)

    def test_compound_expect_needs_every_condition_in_one_sample(self):
        args = ["--seconds", "5", "--interval", "1", "--consecutive", "1",
                "--watch", "step=0x100:4", "--watch", "count=0x104:4", "--expect", "step=22,count>=20"]
        code, r, _ = self.run_smoke(args, ram={0x100: 22, 0x104: 25})
        self.assertEqual(code, 0, r)
        self.assertTrue(r["goal"]["checks"]["step==0x16&count>=0x14 x1"])
        code, r, _ = self.run_smoke(args, ram={0x100: 21, 0x104: 25})
        self.assertEqual(code, 1)
        code, r, _ = self.run_smoke(args, ram={0x100: 22, 0x104: 19})
        self.assertEqual(code, 1)

    def test_clean_quit_needs_a_report_without_expect_final(self):
        code, r, _ = self.run_smoke(["--seconds", "3", "--interval", "1", "--clean-quit"], report=False)
        self.assertEqual(code, 1)
        self.assertFalse(r["liveness"]["checks"]["clean_quit"])
        self.assertFalse(r["liveness"]["checks"]["report_fresh"])
        code, r, _ = self.run_smoke(["--seconds", "3", "--interval", "1", "--clean-quit"])
        self.assertEqual(code, 0, r)

    def test_quit_wait_is_passed_to_the_wait(self):
        proc = FakeProc(hang=True)
        waits = []
        orig = proc.wait

        def wait(timeout=None):
            waits.append(timeout)
            return orig(timeout)
        proc.wait = wait
        self.run_smoke(["--seconds", "3", "--interval", "1", "--quit-wait", "120"], proc=proc)
        self.assertEqual(waits[0], 120)

    def test_log_grep_copies_matching_lines(self):
        code, r, _ = self.run_smoke(["--seconds", "3", "--interval", "1", "--log-grep", "bios_backend=",
                                     "--log-grep", "bios phase:"],
                                    log_text="noise\nbios_backend=hle\nbios phase: done\n")
        self.assertEqual(code, 0, r)
        self.assertEqual(r["log"], ["bios_backend=hle", "bios phase: done"])

    def test_max_seconds_needs_expect(self):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            smoke_boot.main(["--exe", str(self.dir / "runtime.exe"), "--disc", str(self.dir / "game.cue"),
                             "--bios", str(self.dir / "bios.bin"), "--max-seconds", "60"])
        self.assertEqual(e.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
