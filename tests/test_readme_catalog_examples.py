import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_readme_search_examples_return_catalog_results():
    for path in ("README.md", "README_CN.md"):
        text = (ROOT / path).read_text(encoding="utf-8")
        example = re.search(
            r"^python3 scripts/validate_skills\.py search ([\w -]+)$", text, re.M
        )
        assert example, path
        result = subprocess.run(
            [sys.executable, "scripts/validate_skills.py", "search", *example[1].split()],
            cwd=ROOT, text=True, capture_output=True, check=True,
        )
        assert result.stdout.strip(), path
