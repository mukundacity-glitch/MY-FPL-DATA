#!/usr/bin/env python3
"""Refresh the Auto log block of HANDOFF.md (run by .githooks/pre-commit)."""
import re, subprocess
from datetime import datetime, timezone
from pathlib import Path

def git(*args):
    return subprocess.check_output(("git",) + args, text=True).strip()

path = Path(git("rev-parse", "--show-toplevel")) / "HANDOFF.md"
files = [f for f in git("diff", "--cached", "--name-only").splitlines() if f != "HANDOFF.md"]
block = "\n".join([
    f"Updated: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC on `{git('branch', '--show-current') or 'detached HEAD'}`",
    "", "Files in this commit:", *[f"- {f}" for f in files[:30]],
    "", "Previous commits:", *[f"- {c}" for c in git("log", "-8", "--format=%h %s").splitlines()],
])
text = path.read_text(encoding="utf-8")
path.write_text(re.sub(r"(<!-- AUTO -->\n).*?(<!-- /AUTO -->)",
                       lambda m: m[1] + block + "\n" + m[2], text, flags=re.S), encoding="utf-8")
