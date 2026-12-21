"""Refuse a release package (zip, tar, or a staged folder) that holds game data, BIOS files, saves, generated code,
private notes or account files, or anything outside the kit's manifest.

Usage:
  python3 audit_release.py PACKAGE.zip|PACKAGE.tar.gz|FOLDER [--manifest FILE] [--allow REGEX ...] [--deny REGEX ...]
      [--max-size-mb N]

Two checks, both applied to every file path in the package (zip and tar paths are normalised to '/'):

1. Allowlist (--manifest FILE): every file must match one of the manifest's glob patterns, or it is refused as
   "not in manifest". One pattern per line, '#' starts a comment, patterns are matched case-sensitively against the
   whole path inside the package and '*' also crosses '/' (so 'Game-1.0/psxrecomp/*' takes the whole framework).
   Write the manifest from what the packaging script means to ship (its git archive roots, launcher, licences), not
   from what one built package happened to hold. Packaging from an allowlist is the real protection; this check
   proves the package matches it.
2. Deny list (built in, plus any --deny; case-insensitive): even a manifest pattern cannot let these through.
   A path that matches an --allow pattern is accepted by this check (for a bundled open-source BIOS and the
   framework's generated OpenBIOS code: --allow '(^|/)bios/openbios\\.bin$' --allow '(^|/)generated/openbios_').

Built-in deny list: disc images and their sidecars (.bin .cue .iso .img .chd .ccd .sub .mds .mdf .pbp .ecm), retail
BIOS files and BIOS code (SCPH*.bin/.rom/.img/.c/.h; SCPH*.toml configs are fine), memory cards and savestates
(.mcr .mcd .mc .gme .pst .sav .state), replays (.psxrpl), the project's generated/extracted/evidence/analysis/disc/
saves folders at the package root or in its single top folder (deeper ones are third-party sources), generated
game C wherever it sits (*_dispatch.c outside test folders, *_full.c and numbered *_full_NN.c shards,
*_full.ranges, overlays_static*.c, sources named after a PS-EXE such as ABCD_123.45_decls.h; the framework's
generated OpenBIOS code needs an --allow), private project notes at the package root or in its single top folder
(scratchpad.md, plan.md, why.md, handoff.md; framework docs deeper down are fine), and account or secret files
(.env, credentials*, secrets*, auth.json, token(s).json, .netrc, .git-credentials, .npmrc, .pypirc, SSH keys,
.pem/.key/.p12, a local agent settings file). Every .bin is refused unless allowed: games and BIOSes both use it.

Exit 0 = clean, 1 = refused (offending paths printed with the rule that caught them), 2 = usage error.

In Git Bash on Windows, run with MSYS_NO_PATHCONV=1 when a pattern contains '/', or MSYS rewrites it as a path.
"""

import argparse
import fnmatch
import re
import sys
import tarfile
import zipfile
from pathlib import Path

DENY = [
    r"\.(bin|cue|iso|img|chd|ccd|sub|mds|mdf|pbp|ecm)$",
    r"(^|/)scph[^/]*\.(bin|rom|img|c|h)$",
    r"\.(mcr|mcd|mc|gme|pst|sav|state)$",
    r"\.psxrpl$",
    # The project's own data folders, at the package root or in its single top folder. Deeper folders with these
    # names are third-party sources (a disassembler's analysis/ and generated/ headers, a test ROM's disc/).
    r"^([^/]+/)?(generated|extracted|evidence|analysis|disc|prepared_disc|saves|gameplay-recording)/",
    # Generated game C, wherever a copy step put it.
    r"^(?!(.*/)?tests?/).*_dispatch\.c$",
    r"_full(_[0-9]+)?\.c$",
    r"_full\.ranges$",
    r"(^|/)overlays_static(_[0-9]+)?\.c$",
    r"(^|/)[a-z]{4}[_-][0-9]{3}\.?[0-9]{2}[^/]*\.(c|h|ranges)$",
    # Private project notes: only at the package root or in its single top folder.
    r"^([^/]+/)?(scratchpad|plan|why|handoff)\.md$",
    # Accounts and secrets.
    r"(^|/)\.env(\..*)?$",
    r"(^|/)(credentials|secrets)[^/]*$",
    r"(^|/)(auth|tokens?)\.json$",
    r"(^|/)\.(netrc|git-credentials|npmrc|pypirc)$",
    r"(^|/)id_(rsa|dsa|ecdsa|ed25519)(\.pub)?$",
    r"\.(pem|key|p12)$",
    r"(^|/)\.claude/settings\.local\.json$",
]


def list_paths(target):
    """{path: size} for every file in a folder, zip or tar package."""
    if target.is_dir():
        return {p.relative_to(target).as_posix(): p.stat().st_size for p in target.rglob("*") if p.is_file()}
    if zipfile.is_zipfile(target):
        with zipfile.ZipFile(target) as z:
            return {i.filename.replace("\\", "/"): i.file_size for i in z.infolist() if not i.is_dir()}
    if tarfile.is_tarfile(target):
        with tarfile.open(target) as t:
            return {m.name.replace("\\", "/").removeprefix("./"): m.size for m in t.getmembers() if m.isfile()}
    raise ValueError(f"{target} is neither a folder, a zip nor a tar file")


def read_manifest(path):
    pats = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            pats.append(line)
    if not pats:
        raise ValueError(f"manifest {path} has no patterns")
    return pats


def audit(paths, deny, allow, manifest=None, max_bytes=0):
    """[(path, [reasons])] for every path that must not ship."""
    bad = []
    for p in sorted(paths):
        hits = []
        if manifest is not None and not any(fnmatch.fnmatchcase(p, m) for m in manifest):
            hits.append("not in manifest")
        if not any(r.search(p) for r in allow):
            hits += [r.pattern for r in deny if r.search(p)]
        if max_bytes and paths[p] > max_bytes:
            hits.append(f"> {max_bytes / 1048576:g} MB")
        if hits:
            bad.append((p, hits))
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path)
    ap.add_argument("--manifest", type=Path, help="allowlist: glob patterns, one per line, every file must match one")
    ap.add_argument("--allow", action="append", default=[], metavar="REGEX",
                    help="exempt matching paths from the deny list")
    ap.add_argument("--deny", action="append", default=[], metavar="REGEX")
    ap.add_argument("--max-size-mb", type=float, default=0,
                    help="also refuse any single file larger than this (0 = no limit); disc data is large")
    a = ap.parse_args(argv)
    if not a.target.exists():
        print(f"{a.target} does not exist", file=sys.stderr)
        return 2
    try:
        paths = list_paths(a.target)
        deny = [re.compile(p, re.I) for p in DENY + a.deny]
        allow = [re.compile(p, re.I) for p in a.allow]
        manifest = read_manifest(a.manifest) if a.manifest else None
    except (OSError, ValueError, re.error, tarfile.TarError, zipfile.BadZipFile) as e:
        print(e, file=sys.stderr)
        return 2
    if not paths:
        print(f"REFUSED: {a.target} holds no files")
        return 1

    bad = audit(paths, deny, allow, manifest, int(a.max_size_mb * 1048576))
    if bad:
        print(f"REFUSED: {len(bad)} of {len(paths)} files must not ship:")
        for p, hits in bad:
            print(f"  {p}    ({'; '.join(hits)})")
        return 1
    print(f"OK: {len(paths)} files, nothing on the deny list" + (", all in the manifest" if manifest else
                                                                  " (no --manifest: deny list only)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
