from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).resolve().parents[1] / "skills/product-manager-toolkit/scripts/customer_interview_analyzer.py"


def run_cli(tmp_path: Path, transcript: str, *args: str) -> str:
    path = tmp_path / "interview.txt"
    path.write_text(transcript, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPT), str(path), *args],
        capture_output=True,
        encoding="utf-8",
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_smart_apostrophe_negations_are_not_feature_requests(tmp_path: Path) -> None:
    transcript = (
        "I don’t want to add another dashboard.\n"
        "Please remember that CSV export isn’t a priority.\n"
        "Please remember that a dashboard wasn’t needed.\n"
        "I don't want to enable notifications.\n"
        "Please add support for Excel."
    )
    report = json.loads(run_cli(tmp_path, transcript, "json"))

    assert report["summary"]["feature_request_count"] == 1
    assert report["feature_requests"] == ["Please add support for Excel."]
    assert report["key_quotes"] == ["Please add support for Excel."]


def test_smart_apostrophe_blockers_keep_original_quotes_and_priority(tmp_path: Path) -> None:
    blocker = "I can’t export reports."
    request = "I can’t export my report, please fix this."
    report = json.loads(run_cli(tmp_path, f"{blocker}\n{request}", "json"))

    assert report["pain_point_findings"] == [
        {"text": blocker, "severity": "high"},
        {"text": request, "severity": "high"},
    ]
    assert report["feature_request_findings"] == [{"text": request, "priority": "high"}]
    assert report["key_quotes"] == [request, blocker]


def test_markdown_handles_both_apostrophes_without_rewriting_quotes(tmp_path: Path) -> None:
    transcript = "I can't export reports.\nI can’t import files.\nI don’t want to add a dashboard."
    markdown = run_cli(tmp_path, transcript)

    assert "- [high] I can't export reports." in markdown
    assert "- [high] I can’t import files." in markdown
    assert "- Feature requests: 0" in markdown
    assert "I don’t want to add a dashboard." not in markdown
