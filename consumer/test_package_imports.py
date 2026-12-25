"""Package imports from the repository root must not need consumer/ on sys.path."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONSUMER = ROOT / "consumer"

# Modules imported or executed by .github/workflows/live-math-forecast.yml.
WORKFLOW_MODULES = (
    "consumer.verify_forecast",
    "consumer.stage_metrics",
    "consumer.metric_exports",
    "consumer.evaluate_forecasts",
    "consumer.accuracy_ledger",
    "consumer.calibration_report",
    "consumer.market_odds_status",
    "consumer.freshness",
)


def _clean_env():
    env = os.environ.copy()
    pythonpath = env.get("PYTHONPATH", "")
    kept = []
    for entry in pythonpath.split(os.pathsep):
        if not entry:
            continue
        resolved = Path(entry).resolve()
        if resolved == CONSUMER.resolve():
            continue
        kept.append(entry)
    if kept:
        env["PYTHONPATH"] = os.pathsep.join(kept)
    else:
        env.pop("PYTHONPATH", None)
    return env


class ConsumerPackageImportTests(unittest.TestCase):
    def test_workflow_modules_import_from_repo_root(self):
        imports = "\n".join(f"import {name}" for name in WORKFLOW_MODULES)
        code = f"""
import sys
from pathlib import Path
root = Path({str(ROOT)!r}).resolve()
consumer = Path({str(CONSUMER)!r}).resolve()
resolved = [Path(p).resolve() for p in sys.path if p]
assert consumer not in resolved, sys.path
from consumer.verify_forecast import validate, read_metrics
{imports}
assert callable(validate) and callable(read_metrics)
"""
        completed = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env=_clean_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)

    def test_script_imports_still_work_from_consumer_directory(self):
        code = (
            "from verify_forecast import validate, read_metrics; "
            "from freshness import classify; "
            "assert callable(validate) and callable(read_metrics) and callable(classify)"
        )
        completed = subprocess.run(
            [sys.executable, "-c", code],
            cwd=CONSUMER,
            env=_clean_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
