"""Smoke-test two shipped CLIs that previously lost their executable bit."""

import os
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.name != "posix", reason="direct shebang execution is a POSIX contract")
@pytest.mark.parametrize("script", [
    "skills/github-trending/scripts/fetch_trending.py",
    "skills/threads/scripts/analyze_run_log.py",
])
def test_cli_can_launch_directly(script):
    subprocess.run([str(ROOT / script), "--help"], check=True, capture_output=True, timeout=15)
