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


def test_explicit_breakage_and_dislike_are_high_severity(tmp_path: Path) -> None:
    findings = ["The invoice export is broken.", "It’s broken again.", "I hate retyping every order."]
    controls = ["The export isn't broken.", "I don't hate the redesign.", "The chain is unbroken."]
    transcript = "\n".join(findings + controls)
    report = json.loads(run_cli(tmp_path, transcript, "json"))

    assert report["summary"]["pain_point_count"] == len(findings)
    assert report["pain_point_findings"] == [{"text": line, "severity": "high"} for line in findings]
    assert set(report["key_quotes"]) == set(findings)
    assert report["feature_requests"] == []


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


def test_interviewer_questions_do_not_become_customer_findings(tmp_path: Path) -> None:
    prompt = "Interviewer: Could you describe how you export reports? Is it slow or confusing?"
    answer = "Customer: It is fast and easy. Please add monthly filters."
    report = json.loads(run_cli(tmp_path, f"{prompt}\n{answer}", "json"))

    assert report == json.loads(run_cli(tmp_path, answer, "json"))
    assert report["summary"]["sentiment"]["label"] == "positive"
    assert report["pain_points"] == []
    assert report["feature_requests"] == report["key_quotes"] == ["Please add monthly filters."]


def test_interviewer_turn_ends_at_next_speaker_or_new_line(tmp_path: Path) -> None:
    answer = "Customer 2: I can’t import reports."
    request = "Please enable search."
    transcript = (
        f"  INTERVIEWER ： How does it compare? Is it slow? {answer} "
        "Interviewer: Would you switch from a competitor?\n"
        f"{request}"
    )
    report = json.loads(run_cli(tmp_path, transcript, "json"))

    assert report["summary"]["sentence_count"] == 2
    assert report["competitor_mentions"] == []
    assert report["pain_point_findings"] == [{"text": answer, "severity": "high"}]
    assert report["feature_requests"] == [request]


def test_markdown_preserves_mentions_without_a_speaker_label(tmp_path: Path) -> None:
    answer = "I told the host and the interviewer: please add a dashboard."
    markdown = run_cli(tmp_path, f"Interviewer: Could you describe your export?\n{answer}")

    assert "- Feature requests: 1" in markdown
    assert f"- [medium] {answer}" in markdown
    assert "Could you describe" not in markdown


def test_interviewer_only_turn_has_no_customer_evidence(tmp_path: Path) -> None:
    prompt = "\ufeffInterviewer: I want to add search so I can switch from a competitor. Is it slow?"
    report = json.loads(run_cli(tmp_path, prompt, "json"))

    assert report["summary"]["sentence_count"] == 0
    assert report["summary"]["sentiment"]["negative_terms"] == 0
    fields = ("pain_points", "feature_requests", "jobs_to_be_done", "competitor_mentions", "themes", "key_quotes")
    for field in fields:
        assert report[field] == []


def test_time_and_url_do_not_end_an_interviewer_turn(tmp_path: Path) -> None:
    prompt = "Interviewer: What was slow? 10:30 was a problem. https://example.org was blocked."
    answer = "Alex: Please add search."
    report = json.loads(run_cli(tmp_path, f"{prompt} {answer}", "json"))

    assert report["pain_points"] == []
    assert report["feature_requests"] == [answer]
