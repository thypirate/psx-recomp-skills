#!/usr/bin/env bash
# Print the Semantic Version of a commit, worked out from its commit subjects (feat: / fix: / chore:).
#
#   version.sh [-C REPO] [REV]          X.Y.Z            (default REPO = current directory, REV = HEAD)
#   version.sh [-C REPO] --full [REV]   X.Y.Z+<short sha>
#
# The base is the newest version tag vX.Y.Z reachable from REV (tag the commit where this scheme starts, for example
# v0.1.0). Without one it is the VERSION file at REV (one line, X.Y.Z). Every non-merge commit after the base,
# parents before children (also the commits a pull request merge commit brings in), then bumps the version by its
# subject, so each commit has its own version:
#   type!: ... or a "BREAKING CHANGE:" line in the body   major (minor while the major is 0, as SemVer allows 0.x)
#   feat: ...                                             minor, patch reset to 0
#   fix: ...                                              patch
#   chore: ... and anything else                          no change (same version, different build)
# A scope is allowed: feat(ui): ... counts as feat.
# Example: v0.1.0, then fix -> 0.1.1, feat -> 0.2.0, chore -> 0.2.0, fix -> 0.2.1.
set -euo pipefail

REPO="."
FULL=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        -C) REPO="${2:?-C needs a path}"; shift 2 ;;
        --full) FULL=1; shift ;;
        -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
        *) break ;;
    esac
done
REV="${1:-HEAD}"
ROOT="$(git -C "$REPO" rev-parse --show-toplevel 2>/dev/null)" || { echo "version.sh: $REPO is not a git repository" >&2; exit 2; }
git -C "$ROOT" rev-parse --verify --quiet "$REV^{commit}" >/dev/null || { echo "version.sh: no commit $REV" >&2; exit 2; }

BASE_TAG="$(git -C "$ROOT" describe --tags --abbrev=0 --match 'v[0-9]*.[0-9]*.[0-9]*' "$REV" 2>/dev/null || true)"
if [[ -n "$BASE_TAG" ]]; then
    VER="${BASE_TAG#v}"
    RANGE="$BASE_TAG..$REV"
else
    VER="$(git -C "$ROOT" show "$REV:VERSION" 2>/dev/null | tr -d '[:space:]' || true)"
    [[ -n "$VER" ]] || { echo "version.sh: no vX.Y.Z tag reachable from $REV and no VERSION file at $REV" >&2; exit 2; }
    RANGE=""
fi
VER="${VER%%[-+]*}"
[[ "$VER" =~ ^([0-9]+)\.([0-9]+)\.([0-9]+)$ ]] || { echo "version.sh: base '$VER' is not X.Y.Z" >&2; exit 2; }
MAJ=${BASH_REMATCH[1]} MIN=${BASH_REMATCH[2]} PAT=${BASH_REMATCH[3]}

if [[ -n "$RANGE" ]]; then
    # One record per commit: subject, then body, NUL-terminated. Not --first-parent: with merge-commit pull requests
    # the first-parent line holds only the merges, which --no-merges drops, so nothing would count.
    while IFS= read -r -d '' rec; do
        rec="${rec#$'\n'}"   # git ends each record with a newline, so the next one starts with it
        subject="${rec%%$'\n'*}"
        if [[ "$subject" =~ ^[a-z]+(\([^\)]*\))?!: ]] || grep -qE '^BREAKING[ -]CHANGE:' <<<"$rec"; then
            if (( MAJ == 0 )); then MIN=$((MIN + 1)); else MAJ=$((MAJ + 1)); MIN=0; fi
            PAT=0
        elif [[ "$subject" =~ ^feat(\([^\)]*\))?: ]]; then
            MIN=$((MIN + 1)); PAT=0
        elif [[ "$subject" =~ ^fix(\([^\)]*\))?: ]]; then
            PAT=$((PAT + 1))
        fi
    done < <(git -C "$ROOT" log --reverse --topo-order --no-merges --format='%s%n%b%x00' "$RANGE")
fi

if (( FULL )); then
    echo "$MAJ.$MIN.$PAT+$(git -C "$ROOT" rev-parse --short=7 "$REV")"
else
    echo "$MAJ.$MIN.$PAT"
fi
