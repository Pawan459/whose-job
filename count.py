"""Recounts every table from the raw runs: python3 count.py"""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
for title, f in (("PILOT 5, SHORT TABLE AND TESTS", "pilot5/summary.py"), ("PILOT 5, ALL TABLES (by the fixed word list)", "pilot5/count.py"),
                 ("PILOTS 1 TO 4", "earlier/count.py")):
    print(f"\n{'=' * 20} {title} {'=' * 20}\n", flush=True)
    subprocess.run([sys.executable, "-B", os.path.join(here, f)], check=True)
