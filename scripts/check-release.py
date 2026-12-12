#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fail closed unless the reviewed public snapshot is unchanged."""
import pathlib
import subprocess

REVIEWED = "84b854a5086611e7b990ee52853a73c27f8edd33"
ADDITIONS = {".github/workflows/ci.yml", "VERSION", "RELEASE_NOTES.md", "scripts/check-release.py"}

def tree(ref):
    raw = subprocess.check_output(["git", "ls-tree", "-r", "-z", ref])
    return {path.decode(): meta.decode() for meta, path in
            (row.split(b"\t", 1) for row in raw.split(b"\0") if row)}

baseline = tree(REVIEWED)
current = tree("HEAD")
if set(current) != set(baseline) | ADDITIONS:
    raise SystemExit("Unexpected tracked paths; review required")
if any(current[p] != meta for p, meta in baseline.items()):
    raise SystemExit("Reviewed snapshot changed; independent review required")
if any(not current[p].startswith("100644 blob ") for p in ADDITIONS):
    raise SystemExit("Unexpected release-control file mode")
if pathlib.Path("VERSION").read_text().strip() != "0.1.0-preview":
    raise SystemExit("New version requires a new reviewed release baseline")
if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"]):
    raise SystemExit("Tracked working tree differs from commit")
print(f"Privacy/review gate: {len(baseline)} unchanged reviewed public files, {len(ADDITIONS)} release-control files")
