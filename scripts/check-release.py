#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fail closed unless reviewed code and explicitly approved documentation match."""
import pathlib
import subprocess

REVIEWED = "84b854a5086611e7b990ee52853a73c27f8edd33"
# Exact documentation-only refresh; the released tag and original baseline remain unchanged.
DOC_REFRESH = {
    "README.md": "100644 blob 689897de1d5e24a1e62be4399c64fffd7f73ec79",
    "docs/installation.md": "100644 blob 9612aec13f1128e29cefa7b4dc1620e358b56ff6",
    "docs/protocols.md": "100644 blob 114d8ab6777ab8dfe3f9e7964bdaa1d00cef3b23",
    "docs/README.pl.md": "100644 blob 293c39c8b15a1cbc2a2d8af9b4dc32c346d8678a",
}
ADDITIONS = {".github/workflows/ci.yml", "VERSION", "RELEASE_NOTES.md", "scripts/check-release.py"}
OPTIONAL_REVIEWED = {
    ".github/workflows/vulnerability-scan.yml": "100644 blob 6c495ea6d65396a4bb782c861adc24749b07b607",
    ".github/workflows/secret-scan.yml": "100644 blob 768217092e1bad316421abb5ad251017de97b1a7",
}

def tree(ref):
    raw = subprocess.check_output(["git", "ls-tree", "-r", "-z", ref])
    return {path.decode(): meta.decode() for meta, path in
            (row.split(b"\t", 1) for row in raw.split(b"\0") if row)}

baseline = tree(REVIEWED)
current = tree("HEAD")
optional_present = set(current) & set(OPTIONAL_REVIEWED)
if set(current) != set(baseline) | ADDITIONS | optional_present:
    raise SystemExit("Unexpected tracked paths; review required")
if any(current[p] != DOC_REFRESH.get(p, meta) for p, meta in baseline.items()):
    raise SystemExit("Reviewed snapshot changed; independent review required")
if any(current[p] != OPTIONAL_REVIEWED[p] for p in optional_present):
    raise SystemExit("Unexpected reviewed workflow metadata; review required")
if any(not current[p].startswith("100644 blob ") for p in ADDITIONS):
    raise SystemExit("Unexpected release-control file mode")
if pathlib.Path("VERSION").read_text().strip() != "0.1.0-preview":
    raise SystemExit("New version requires a new reviewed release baseline")
if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"]):
    raise SystemExit("Tracked working tree differs from commit")
print(f"Privacy/review gate: {len(baseline)-len(DOC_REFRESH)} unchanged reviewed public files, {len(DOC_REFRESH)} exact documentation refreshes, {len(ADDITIONS)} release-control files")
