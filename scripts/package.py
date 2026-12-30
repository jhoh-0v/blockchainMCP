"""Package only project source, reports and the two immutable input archives. Verify by rebuilding elsewhere."""

import json
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / "solana-research-mcp.zip"
patterns = (
    "arb/**/*.py",
    "scripts/*.py",
    "tests/*.py",
    "reports/analysis.md",
    "reports/evidence.json",
    "reports/research.xlsx",
    "examples/*.json",
    "server.py",
    "pyproject.toml",
    "README.md",
    "NOTICE.md",
    "requirements.txt",
    "setup.ps1",
    ".gitignore",
    "data/HAMX_replay.zip",
    "data/Mriya_audit.zip",
)
files = sorted(p for pattern in patterns for p in ROOT.glob(pattern) if p.is_file())
with ZipFile(out, "w") as z:
    for p in files:
        z.write(
            p,
            "solana-research-mcp/" + p.relative_to(ROOT).as_posix(),
            compress_type=ZIP_STORED if p.suffix == ".zip" else ZIP_DEFLATED,
        )
print(out, out.stat().st_size, len(files), sha256(out.read_bytes()).hexdigest(), flush=True)
with TemporaryDirectory() as tmp, ZipFile(out) as z:
    assert z.testzip() is None
    z.extractall(tmp)
    root = Path(tmp) / "solana-research-mcp"
    env = {**os.environ, "PYTHONUTF8": "1", "ARB_DATA": str(root / "data")}

    def launch(*args):
        return subprocess.check_output([sys.executable, *args], cwd=root, env=env, encoding="utf8")

    status = json.loads(launch("-m", "arb", "init"))
    assert status["evidence"]["monthly"]["unique"] == 694809
    launch("-m", "arb", "report", "--xlsx")
    for filename in ["evidence.json", "analysis.md"]:
        assert (root / "reports" / filename).read_bytes() == (ROOT / "reports" / filename).read_bytes()
    print("Rebuilt and matched report + JSON from extracted source and archives")
    print(launch("-m", "pytest", "-q", "--tb=short"))
