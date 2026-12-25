"""Checks locked files, self-tests the judge, then verifies the eval run. Run from the repo root."""
import hashlib, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
for line in (root / "verify/LOCK4.sha256").read_text().split("\n"):
    if line.strip():
        want, name = line.split()
        if hashlib.sha256((root / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() != want:
            sys.exit(f"LOCKED FILE CHANGED: {name}")
for script in ("selftest_phase4.py", "verify_phase4.py"):
    code = subprocess.call([sys.executable, str(root / "verify" / script), *(sys.argv[1:] if script.startswith("verify") else [])])
    if code: sys.exit(code)
