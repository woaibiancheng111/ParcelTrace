"""Create a source release from the Git tree, never from runtime state."""

from pathlib import Path
import subprocess
import sys
import hashlib

root = Path(__file__).resolve().parents[1]
name = sys.argv[1] if len(sys.argv) > 1 else "local"
import re

if not re.fullmatch(r"[\w.-]+", name):
    raise SystemExit("invalid release name")
out = root / "dist"
out.mkdir(exist_ok=True)
zipfile = out / f"ParcelTrace-{name}.zip"
subprocess.run(
    [
        "git",
        "archive",
        "HEAD",
        "--format=zip",
        "--prefix=ParcelTrace/",
        "-o",
        str(zipfile),
    ],
    cwd=root,
    check=True,
)
digest = hashlib.sha256(zipfile.read_bytes()).hexdigest()
zipfile.with_suffix(".sha256").write_text(
    f"{digest}  {zipfile.name}\n", encoding="ascii"
)
print(zipfile, digest)
