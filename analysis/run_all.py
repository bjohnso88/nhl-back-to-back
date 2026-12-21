"""Every number, figure and table, from the built database: uv run python -m analysis.run_all"""
import subprocess
import sys

for script in ("checks", "sample", "baseline", "charest", "where", "matched", "win_models", "figures", "report"):
    print(f"== {script}", flush=True)
    subprocess.run([sys.executable, "-m", f"analysis.{script}"], check=True, stdout=None if script == "checks" else subprocess.DEVNULL)
