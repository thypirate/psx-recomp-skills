"""Refuse a release zip (or a staged release folder) that contains game data, BIOS files, saves or generated code.

Usage:
  python3 audit_release.py PACKAGE.zip|FOLDER [--allow REGEX ...] [--deny REGEX ...] [--max-size-mb N]

Every path in the package is checked (case-insensitive) against the deny patterns below plus any --deny. A path that
matches an --allow pattern is accepted anyway (for example a bundled open-source BIOS:
--allow '(^|/)bios/openbios\\.bin$'). Exit 0 = clean, 1 = refused (offending paths printed), 2 = usage error.

Deny list (built in): disc images and their sidecars (.bin .cue .iso .img .chd .ccd .sub .mds .mdf .pbp .ecm),
retail BIOS names (SCPH*), memory cards and savestates (.mcr .mcd .mc .gme .pst .sav .state), replays (.psxrpl),
generated/extracted/evidence/analysis/disc/saves folders, generated C next to a dispatch table, scratch notes
(scratchpad.md), and .env/credential files. Every .bin is refused unless allowed: games and BIOSes both use it.

In Git Bash on Windows, run with MSYS_NO_PATHCONV=1 when a pattern contains '/', or MSYS rewrites it as a path.

This is a backstop, not a substitute for packaging from an allowlist. Review what the package should contain.
"""

import argparse
import re
import sys
import zipfile
from pathlib import Path

DENY = [
    r"\.(bin|cue|iso|img|chd|ccd|sub|mds|mdf|pbp|ecm)$",
    r"(^|/)scph[^/]*$",
    r"\.(mcr|mcd|mc|gme|pst|sav|state)$",
    r"\.psxrpl$",
    r"(^|/)(generated|extracted|evidence|analysis|disc|saves|gameplay-recording)/",
    r"(^|/)scratchpad\.md$",
    r"(^|/)\.env(\..*)?$",
    r"(^|/)(credentials|secrets)[^/]*$",
    r"_dispatch\.c$",
]


def list_paths(target):
    if target.is_dir():
        return [p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()], {}
    if zipfile.is_zipfile(target):
        with zipfile.ZipFile(target) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            return [i.filename for i in infos], {i.filename: i.file_size for i in infos}
    raise ValueError(f"{target} is neither a folder nor a zip file")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path)
    ap.add_argument("--allow", action="append", default=[], metavar="REGEX")
    ap.add_argument("--deny", action="append", default=[], metavar="REGEX")
    ap.add_argument("--max-size-mb", type=float, default=0,
                    help="also refuse any single file larger than this (0 = no limit); disc data is large")
    a = ap.parse_args()
    if not a.target.exists():
        print(f"{a.target} does not exist", file=sys.stderr)
        return 2
    try:
        paths, sizes = list_paths(a.target)
        deny = [re.compile(p, re.I) for p in DENY + a.deny]
        allow = [re.compile(p, re.I) for p in a.allow]
    except (ValueError, re.error) as e:
        print(e, file=sys.stderr)
        return 2
    if a.target.is_dir():
        sizes = {p: (a.target / p).stat().st_size for p in paths}

    bad = []
    for p in sorted(paths):
        if any(r.search(p) for r in allow):
            continue
        hits = [r.pattern for r in deny if r.search(p)]
        if a.max_size_mb and sizes.get(p, 0) > a.max_size_mb * 1024 * 1024:
            hits.append(f"> {a.max_size_mb} MB")
        if hits:
            bad.append((p, hits))
    if bad:
        print(f"REFUSED: {len(bad)} of {len(paths)} files must not ship:")
        for p, hits in bad:
            print(f"  {p}    ({'; '.join(hits)})")
        return 1
    print(f"OK: {len(paths)} files, nothing on the deny list")
    return 0


if __name__ == "__main__":
    sys.exit(main())
