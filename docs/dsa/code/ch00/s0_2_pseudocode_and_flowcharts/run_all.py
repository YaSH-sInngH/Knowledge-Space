# File: ch00/run_all.py
# Run:  python run_all.py
#
# Runs every example script in this chapter folder, one after another.
# New sections add new s0_*/ folders; this file finds them automatically.

import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
scripts = sorted(here.glob("s0_*/*.py"))

for script in scripts:
    print(f"\n=== {script.relative_to(here)} ===")
    result = subprocess.run([sys.executable, str(script)], cwd=script.parent)
    if result.returncode != 0:
        print(f"FAILED: {script.name}")
        sys.exit(result.returncode)

print(f"\nAll {len(scripts)} scripts finished.")
