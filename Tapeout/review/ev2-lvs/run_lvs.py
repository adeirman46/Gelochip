"""Run standalone review LVS. Usage: python run_lvs.py PATH_TO_PINNED_DECK OUTPUT_DIR."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

base = Path(__file__).resolve().parent
repository, output = [Path(arg).resolve() for arg in sys.argv[1:]]
cfg = json.loads((base / "lvs_config.json").read_text())
head = subprocess.check_output(["git", "-C", str(repository), "rev-parse", "HEAD"], text=True).strip()
if head != cfg["deck_commit"]:
    raise SystemExit(f"Wrong LVS deck revision: {head}")
if subprocess.check_output(["git", "-C", str(repository), "status", "--porcelain", "--untracked-files=no"], text=True).strip():
    raise SystemExit("LVS deck has tracked modifications")
for line in (base / "SHA256SUMS").read_text().splitlines():
    expected, name = line.split()
    if hashlib.sha256((base / name).read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Hash mismatch: {name}")
output.mkdir(parents=True, exist_ok=True)
opts = cfg["runset_options"].copy()
for key in ("input", "schematic"):
    opts[key] = str(base / opts[key])
opts.update(report=str(output / "standalone.lvsdb"), target_netlist=str(output / "standalone.cir"))
cmd = ["klayout", "-b", "-r", str(repository / cfg["runset"])]
for key, value in opts.items():
    cmd += ["-rd", f"{key}={str(value).lower() if type(value) is bool else value}"]
result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
(output / "standalone.log").write_text(result.stdout)
if result.returncode or not re.search(r"^.*INFO : Congratulations! Netlists match\.$", result.stdout, re.M) or "Netlists don't match" in result.stdout:
    raise SystemExit("LVS did not pass. See standalone.log.")
print("LVS PASS (standalone only)")
