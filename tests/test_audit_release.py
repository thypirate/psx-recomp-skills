"""Regression tests for skills/ps1-recomp/scripts/audit_release.py on synthetic packages.

Every case runs on a folder, a zip and a tar.gz with the same paths. File contents are a few placeholder bytes:
no game data is used. Run: python -m unittest discover -s tests -v
"""

import contextlib
import importlib.util
import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("audit_release", ROOT / "skills/ps1-recomp/scripts/audit_release.py")
audit_release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit_release)

OPENBIOS = ["--allow", r"(^|/)bios/openbios\.bin$", "--allow", r"(^|/)generated/openbios_"]

# A clean kit: what a build kit holds, third-party folders with risky-looking names included.
CLEAN = [
    "kit/README.md", "kit/notes.txt", "kit/game.toml", "kit/src/hooks.c",
    "kit/bios/openbios.bin", "kit/psxrecomp/generated/OpenBIOS_full.c", "kit/psxrecomp/bios/SCPH1001.toml",
    "kit/psxrecomp/docs/internal/PLAN.md", "kit/recomp-ui/docs/HANDOFF.md",
    "kit/psxrecomp/lib/disasm/include/analysis/Tracker.h", "kit/psxrecomp/lib/disasm/include/generated/Enum.h",
    "kit/psxrecomp/tools/testrom/disc/SYSTEM.CNF", "kit/psxrecomp/core/tests/oracle_dispatch.c",
    "kit/shaders/crisp.pfx",
]

# Each must be refused on its own, added to the clean kit.
MUST_REFUSE = [
    "kit/lib/game_full_01.c", "kit/lib/GAME_FULL_01.C", "kit/src/game_full.c", "kit/src/game_dispatch.c",
    "kit/src/game_full.ranges", "kit/src/overlays_static_03.c", "kit/src/ABCD_123.45_decls.h",
    "kit/generated/foo.c", "kit/Generated/foo.c", "kit/disc/test.txt", "kit/analysis/log.txt",
    "kit/plan.md", "kit/why.md", "kit/Why.MD", "kit/scratchpad.md", "kit/handoff.md", "plan.md",
    "kit/auth.json", "kit/config/token.json", "kit/.env", "kit/.netrc", "kit/.git-credentials",
    "kit/.ssh/id_ed25519", "kit/certs/server.pem", "kit/.claude/settings.local.json", "kit/credentials.txt",
    "kit/game.cue", "kit/game.BIN", "kit/SCPH1001.BIN", "kit/saves/card1.mcd", "kit/state.STATE",
    "kit/replay.psxrpl", "kit/psxrecomp/generated/SCPH1001_full.c",
]


def build(base, kind, paths):
    """A package of `kind` (dir, zip, tar) holding `paths` with placeholder content, or {path: bytes}."""
    files = paths if isinstance(paths, dict) else {p: b"x" for p in paths}
    if kind == "dir":
        root = base / "pkg"
        for p in paths:
            f = root / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(files[p])
        return root
    if kind == "zip":
        root = base / "pkg.zip"
        with zipfile.ZipFile(root, "w") as z:
            for p in paths:
                z.writestr(p, files[p])
        return root
    root = base / "pkg.tar.gz"
    with tarfile.open(root, "w:gz") as t:
        for p in paths:
            info = tarfile.TarInfo(p)
            info.size = len(files[p])
            t.addfile(info, io.BytesIO(files[p]))
    return root


class AuditReleaseTest(unittest.TestCase):
    def run_audit(self, paths, *args, kind="dir"):
        with tempfile.TemporaryDirectory() as d:
            target = build(Path(d), kind, paths)
            extra = []
            for a in args:  # a manifest is given as its lines; write it next to the package
                if isinstance(a, list):
                    m = Path(d) / "manifest.txt"
                    m.write_text("\n".join(a) + "\n")
                    extra += ["--manifest", str(m)]
                else:
                    extra.append(a)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                code = audit_release.main([str(target), *extra])
            return code, buf.getvalue()

    def test_clean_kit_passes_with_openbios_allowed(self):
        for kind in ("dir", "zip", "tar"):
            with self.subTest(kind=kind):
                code, out = self.run_audit(CLEAN, *OPENBIOS, kind=kind)
                self.assertEqual(code, 0, out)

    def test_openbios_needs_allow(self):
        code, out = self.run_audit(CLEAN)
        self.assertEqual(code, 1)
        self.assertIn("kit/bios/openbios.bin", out)
        self.assertIn("kit/psxrecomp/generated/OpenBIOS_full.c", out)

    def test_each_forbidden_file_is_refused(self):
        for kind in ("dir", "zip", "tar"):
            for bad in MUST_REFUSE:  # one at a time, so case-only twins never share a case-insensitive disk
                with self.subTest(kind=kind, path=bad):
                    code, out = self.run_audit(CLEAN + [bad], *OPENBIOS, kind=kind)
                    self.assertEqual(code, 1, out)
                    self.assertIn(bad, out)
                    self.assertIn("REFUSED: 1 of", out)

    def test_backslash_zip_names_are_normalised(self):
        with tempfile.TemporaryDirectory() as d:
            z = Path(d) / "pkg.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("kit\\lib\\game_full_01.c", b"x")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(audit_release.main([str(z)]), 1)
            self.assertIn("kit/lib/game_full_01.c", buf.getvalue())

    def test_tar_links_refused_even_without_content_scan(self):
        for kind in (tarfile.LNKTYPE, tarfile.SYMTYPE):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                path = Path(d) / "kit.tar"
                with tarfile.open(path, "w") as archive:
                    archive.addfile(tarfile.TarInfo("kit/README"))
                    link = tarfile.TarInfo("kit/save.mcr")
                    link.type, link.linkname = kind, "kit/README"
                    archive.addfile(link)
                manifest = Path(d) / "manifest"
                manifest.write_text("kit/README\n")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(audit_release.main([str(path), "--no-content", "--manifest", str(manifest)]), 1)

    def test_duplicate_normalized_name_and_parent_components(self):
        for bad in ["./kit/readme", "kit//readme", "kit/../readme", "/kit/readme"]:
            with self.subTest(bad=bad):
                self.assertEqual(self.run_audit(["kit/readme", bad], kind="zip")[0], 1)

    def test_zip_symlink_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "links.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("kit/README", b"test")
                link = zipfile.ZipInfo("kit/alias")
                link.create_system = 3
                link.external_attr = 0o120777 << 16
                archive.writestr(link, b"README")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(audit_release.main([str(path)]), 1)

    def test_manifest_refuses_unlisted_files(self):
        manifest = ["kit/README.md", "kit/game.toml", "kit/src/*", "kit/psxrecomp/*", "kit/recomp-ui/*",
                     "kit/bios/openbios.bin", "kit/shaders/*.pfx"]
        for kind in ("dir", "zip", "tar"):
            with self.subTest(kind=kind):
                code, out = self.run_audit(CLEAN, manifest, *OPENBIOS, kind=kind)
                self.assertEqual(code, 1)
                self.assertIn("kit/notes.txt    (not in manifest)", out)
                code, out = self.run_audit(CLEAN, manifest + ["kit/notes.txt"], *OPENBIOS, kind=kind)
                self.assertEqual(code, 0, out)
                self.assertIn("all in the manifest", out)

    def test_manifest_cannot_override_deny_list(self):
        code, out = self.run_audit(["kit/README.md", "kit/plan.md"], ["kit/*"])
        self.assertEqual(code, 1)
        self.assertIn("kit/plan.md", out)

    def test_empty_package_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pkg").mkdir()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(audit_release.main([str(Path(d) / "pkg")]), 1)

    def test_usage_errors(self):
        with tempfile.TemporaryDirectory() as d:
            junk = Path(d) / "junk.txt"
            junk.write_text("not an archive")
            empty_manifest = Path(d) / "m.txt"
            empty_manifest.write_text("# nothing\n")
            (Path(d) / "pkg").mkdir()
            (Path(d) / "pkg" / "a.txt").write_text("x")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(audit_release.main([str(Path(d) / "missing.zip")]), 2)
                self.assertEqual(audit_release.main([str(junk)]), 2)
                self.assertEqual(audit_release.main([str(Path(d) / "pkg"), "--manifest", str(empty_manifest)]), 2)
                self.assertEqual(audit_release.main([str(Path(d) / "pkg"), "--deny", "("]), 2)


# Content cases. The user path is put together at run time so this file passes the public-content lint.
PACKAGER = "testpackager"
OWN_PATH = ("C:" + "/" + "Users/" + PACKAGER + "/AppData/Local/Temp/setup-host").encode()
OTHER_PATH = ("C:" + "/" + "Users/" + "teammate.one" + "/Documents/kits").encode()
CONTENT_REFUSE = {
    "kit/tools/GAME_123.45": b"PS-X EXE" + bytes(64),
    "kit/tools/publish.cmd": b"set GH_TOKEN=ghp_" + b"a1B2" * 9 + b"\r\n",
    "kit/launcher/paths.toml": b'disc = "' + OWN_PATH + b'/game.cue"\n',
    "kit/Setup.exe": b"MZ" + bytes(32) + OWN_PATH.decode().encode("utf-16-le") + bytes(8),
}
CONTENT_FINE = {
    "kit/README.md": b"Set GH_TOKEN in your own shell, never in a file. Paths look like C:/" + b"Users/<name>/.\n",
    "kit/psxrecomp/tests/fixture.elf": b"\x7fELF" + ("/" + "home/" + "upstreamdev/src/x.c").encode(),
    "kit/ci.log": ("C:" + "/" + "Users/runneradmin/AppData/Local/Temp/build").encode(),
    "kit/docs/disc.md": b"A game executable starts with PS-X EXE; this text does not.",
}


class AuditContentTest(unittest.TestCase):
    def run_audit(self, files, *args, kind="dir"):
        with tempfile.TemporaryDirectory() as d:
            target = build(Path(d), kind, files)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                code = audit_release.main([str(target), "--user-name", PACKAGER, *args])
            return code, buf.getvalue()

    def test_look_alikes_pass(self):
        for kind in ("dir", "zip", "tar"):
            with self.subTest(kind=kind):
                code, out = self.run_audit(CONTENT_FINE, kind=kind)
                self.assertEqual(code, 0, out)
                self.assertIn("contents clean", out)

    def test_each_content_problem_is_refused(self):
        for kind in ("dir", "zip", "tar"):
            for path, data in CONTENT_REFUSE.items():
                with self.subTest(kind=kind, path=path):
                    code, out = self.run_audit({**CONTENT_FINE, path: data}, kind=kind)
                    self.assertEqual(code, 1, out)
                    self.assertIn(path, out)
                    self.assertIn("content:", out)

    def test_allow_and_no_content(self):
        files = {**CONTENT_FINE, "kit/tools/GAME_123.45": CONTENT_REFUSE["kit/tools/GAME_123.45"]}
        self.assertEqual(self.run_audit(files, "--allow", r"(^|/)tools/GAME_")[0], 0)
        self.assertEqual(self.run_audit(files, "--no-content")[0], 0)

    def test_look_alikes_give_no_warning(self):
        self.assertNotIn("WARN", self.run_audit(CONTENT_FINE)[1])

    def test_other_users_path_near_the_root_warns(self):
        other = b'disc = "' + OTHER_PATH + b'/game.cue"\n'
        for kind in ("dir", "zip", "tar"):
            with self.subTest(kind=kind):
                code, out = self.run_audit({**CONTENT_FINE, "kit/launcher/last_paths.toml": other}, kind=kind)
                self.assertEqual(code, 0, out)
                self.assertIn("WARN: kit/launcher/last_paths.toml", out)
                self.assertIn("teammate", out)
                self.assertIn("1 warning(s)", out)
        # Deeper files (vendored sources, framework docs) are not reported; --allow and --no-content silence it.
        self.assertNotIn("WARN", self.run_audit({**CONTENT_FINE, "kit/psxrecomp/docs/perf.json": other})[1])
        self.assertNotIn("WARN", self.run_audit({**CONTENT_FINE, "kit/launcher/last_paths.toml": other},
                                                "--allow", r"last_paths")[1])
        self.assertNotIn("WARN", self.run_audit({**CONTENT_FINE, "kit/launcher/last_paths.toml": other},
                                                "--no-content")[1])

    def test_warning_depth_without_a_top_folder(self):
        other = OTHER_PATH + b"/x"
        out = self.run_audit({"launcher/a.toml": other, "psxrecomp/docs/b.md": other, "README.md": b"x"})[1]
        self.assertIn("WARN: launcher/a.toml", out)
        self.assertNotIn("psxrecomp/docs/b.md", out)

    def test_mixed_encodings_in_one_file(self):
        files = {"kit/launcher": OWN_PATH + b"\n" + OTHER_PATH.decode().encode("utf-16-le")}
        code, out = self.run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertIn("teammate.one", out)
        self.assertIn(PACKAGER, out)

    def test_warning_does_not_hide_refusals(self):
        files = {**CONTENT_FINE, "kit/launcher/last_paths.toml": OTHER_PATH,
                 "kit/tools/GAME_123.45": CONTENT_REFUSE["kit/tools/GAME_123.45"]}
        code, out = self.run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertIn("WARN: kit/launcher/last_paths.toml", out)
        self.assertIn("REFUSED", out)

    def test_other_names_and_generic_names_are_not_refused(self):
        self.assertEqual(audit_release.content_hits(OWN_PATH, {"someoneelse"}), [])
        self.assertEqual(audit_release.content_hits(OWN_PATH, {PACKAGER}),
                         ["content: local user path with your user name (testpackager)"])
        self.assertNotIn("runneradmin", audit_release.own_names(["RunnerAdmin"]))


if __name__ == "__main__":
    unittest.main()
