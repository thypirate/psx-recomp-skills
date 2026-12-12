#!/usr/bin/env python3
"""Check the repository for content that must never be published.

This repository is public. It must not carry disc-derived data (game addresses, instruction words, byte dumps),
game or BIOS files, or personal data. This lint catches the common slips; it does not replace a careful review.

Checks, on every file tracked by git:
  hex      hex constants of 5 or more digits (0x12345) that are not in tools/hex-allowlist.txt
  dump     runs of 8 or more hex byte pairs ("27 bd ff e0 ...") and bare 8-digit hex words in text files
  personal e-mail addresses and local user paths (C:/Users/..., /Users/..., /home/...)
  files    disc, BIOS, executable, savestate and memory-card files, and any file over 1 MiB

Usage: python tools/lint_public.py [--root DIR]
Exit code 0 when clean, 1 when something was found.
"""
from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

HEX = re.compile(r"\b0[xX]([0-9a-fA-F]{5,8})\b")
BYTE_RUN = re.compile(r"\b(?:[0-9a-fA-F]{2}[ ,]+){7,}[0-9a-fA-F]{2}\b")
BARE_WORD = re.compile(r"(?<![0-9a-zA-Z_./#-])[0-9a-fA-F]{8}(?![0-9a-zA-Z_])")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
USER_PATH = re.compile(r"(?i)(?:\b[a-z]:[\\/]+users[\\/]+|(?<![\w.~])/users/|(?<![\w.])/home/)(?!<|\{|\$|\.\.\.|you|user|name)")
OK_EMAIL = re.compile(r"(?i)(noreply|no-reply|example\.(com|org)|users\.noreply\.github\.com)")

BAD_FILES = ["*.bin", "*.cue", "*.iso", "*.img", "*.chd", "*.pbp", "*.ecm", "*.exe", "*.dll", "*.elf", "*.mcd",
             "*.mcr", "*.srm", "*.sav", "*.state", "*.sstate", "*.ss", "SCPH*", "*.zip", "*.7z"]
MAX_BYTES = 1024 * 1024
TEXT_SUFFIXES = {".md", ".json", ".txt", ".toml", ".yml", ".yaml"}
SELF = {"tools/lint_public.py", "tools/hex-allowlist.txt"}


def load_allowlist(path: Path) -> dict[str, set[str]]:
    """Map lower-case hex digits (no 0x) to the set of path globs they are allowed in."""
    allowed: dict[str, set[str]] = {}
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2 or not HEX.fullmatch(parts[0]):
            sys.exit(f"{path}:{n}: expected '0xVALUE path-glob  # reason'")
        allowed.setdefault(parts[0][2:].lower(), set()).add(parts[1])
        if "#" not in raw:
            sys.exit(f"{path}:{n}: every entry needs a '# reason'")
    return allowed


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True)
    return [p for p in out.stdout.decode("utf-8").split("\0") if p]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = ap.parse_args()
    root: Path = args.root
    allowed = load_allowlist(root / "tools" / "hex-allowlist.txt")
    problems: list[str] = []

    for rel in tracked_files(root):
        path = root / rel
        if not path.is_file():
            continue
        name = path.name
        if any(fnmatch.fnmatch(name.lower(), pat.lower()) for pat in BAD_FILES):
            problems.append(f"{rel}: files: game, BIOS, binary or save file type must not be committed")
            continue
        if path.stat().st_size > MAX_BYTES:
            problems.append(f"{rel}: files: larger than 1 MiB")
            continue
        if rel in SELF:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            problems.append(f"{rel}: files: not UTF-8 text (binary files do not belong here)")
            continue
        is_text_doc = path.suffix.lower() in TEXT_SUFFIXES
        for n, line in enumerate(text.splitlines(), 1):
            for m in HEX.finditer(line):
                digits = m.group(1).lower().lstrip("0") or "0"
                globs = allowed.get(m.group(1).lower(), set()) | allowed.get(digits, set())
                if not any(fnmatch.fnmatch(rel, g) for g in globs):
                    problems.append(f"{rel}:{n}: hex: {m.group(0)} is not in tools/hex-allowlist.txt "
                                    "(game address or instruction word? describe it by role or mnemonic)")
            if is_text_doc:
                if BYTE_RUN.search(line):
                    problems.append(f"{rel}:{n}: dump: looks like a byte dump; describe the code with mnemonics")
                for m in BARE_WORD.finditer(line):
                    if not m.group(0).isdigit():
                        problems.append(f"{rel}:{n}: dump: bare 8-digit hex word {m.group(0)}")
            for m in EMAIL.finditer(line):
                if not OK_EMAIL.search(m.group(0)):
                    problems.append(f"{rel}:{n}: personal: e-mail address")
            if USER_PATH.search(line):
                problems.append(f"{rel}:{n}: personal: local user path; use a placeholder such as <project>")

    for p in problems:
        print(p)
    print(f"lint_public: {len(problems)} problem(s)" if problems else "lint_public: clean")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
