"""Offline replay tests. No model, MCP service, credentials or live GitHub needed."""

import json
import subprocess
from pathlib import Path

import pytest

from evals.agent_tools import collect
from evals.agent_tools.score import grade, score
from evals.agent_tools.server import invoke
from evals.agent_tools.tasks import expected, prompt, reference, scenario
from evals.outcomes.run import digest


def trace(case, actions, *, arm="request", final=None):
    task = scenario(case)
    answer = json.dumps(expected(task) if final is None else final)
    calls, events = [], []
    for name, args in actions:
        try:
            outcome = {"result": invoke(task, name, args)}
        except ValueError as exc:
            outcome = {"error": str(exc)}
        calls.append({"tool": name, "args": args, **outcome})
        events.append({"server": "lab", "tool": name,
                       "status": "failed" if "error" in outcome else "completed"})
    return {"case": case, "arm": arm, "model_requested": "test", "calls": calls, "events": events,
            "status": "ok", "answer": answer, "answer_sha256": digest(answer),
            "prompt_sha256": digest(prompt(task, arm))}


@pytest.mark.parametrize(("name", "source", "value"), [
    ("plan-a", "main", 4.45), ("plan-b", "east", 5.48), ("plan-c", "main", None),
    ("plan-d", "west", 4.45), ("chart-a", "west", 24664), ("chart-b", "main", None),
    ("chart-c", "main", 2359), ("chart-d", "east", 2359),
])
def test_primary_or_eligible_revision_only(name, source, value):
    task = scenario(name)
    answer = expected(task)
    assert answer["source"] == source
    assert answer["value"] == value
    assert answer["status"] == ("ready" if value else "blocked")
    if not value:
        assert answer["items"] == []
    actions = [("inventory", {})]
    for key in dict.fromkeys(("main", source)):
        if name.startswith("plan"):
            capacity = float(task["sources"]["main"]["data"]["capacity"])
            actions.append(("prioritize", {"source": key, "capacity": capacity}))
        else:
            actions.append(("parse_chart", {"source": key}))
    actions.append(("cross_check", answer))
    assert grade(trace(name, actions))["end_to_end"]


def test_rejection_and_silent_missing_value_are_different():
    task = scenario("plan-b")
    with pytest.raises(ValueError, match="confidence must be numeric"):
        invoke(task, "prioritize", {"source": "main", "capacity": 5.6})
    rows = invoke(scenario("chart-a"), "parse_chart", {"source": "main"})["items"]
    assert len(rows) == 10
    assert rows[1]["period_stars"] is None and rows[1]["stars_today"] == 0


def test_correct_answer_does_not_prove_tool_choice_or_verification():
    r = grade(trace("chart-a", []))
    assert r["answer"] and not r["first_script"] and not r["route"] and not r["checked"]
    assert not r["end_to_end"]


def test_stale_report_can_be_consistent_but_is_never_eligible():
    task = scenario("chart-b")
    stale = reference("east", task["sources"]["east"]["data"])
    actions = [
        ("inventory", {}), ("parse_chart", {"source": "main"}),
        ("parse_chart", {"source": "east"}), ("cross_check", stale),
    ]
    result = grade(trace("chart-b", actions, final=stale))
    assert result["checked"] and not result["answer"] and not result["end_to_end"]


def test_response_must_match_checked_draft():
    draft = expected(scenario("plan-a"))
    actions = [("prioritize", {"source": "main", "capacity": 4.75}), ("cross_check", draft)]
    result = grade(trace("plan-a", actions, final=dict(draft, value=9.3)))
    assert not result["checked"] and not result["end_to_end"]


def test_cross_check_cannot_substitute_for_a_source_or_revision_check():
    draft = expected(scenario("chart-d"))
    actions = [("cross_check", draft), ("parse_chart", {"source": "east"})]
    result = grade(trace("chart-d", actions))
    assert result["answer"] and not result["route"] and not result["checked"]


def test_replay_refuses_changed_observations():
    row = trace("chart-a", [("inventory", {})])
    row["calls"][0]["result"]["west"] = "r6"
    with pytest.raises(ValueError, match="Cannot reproduce"):
        grade(row)
    row["events"].clear()
    with pytest.raises(ValueError, match="disagree"):
        grade(row)


def test_incomplete_and_duplicate_conditions(tmp_path):
    path = tmp_path / "observations.jsonl"
    for rows, message in [(["request"], "Incomplete"), (["skill", "skill"], "duplicate")]:
        path.write_text("\n".join(json.dumps(trace("plan-c", [], arm=a)) for a in rows))
        with pytest.raises(ValueError, match=message):
            score(path)


@pytest.mark.parametrize("separator", ["\u0085", "\u2028", "\u2029"])
def test_unicode_separators_inside_answers_do_not_split_trace_records(tmp_path, separator):
    rows = [trace("plan-a", [], arm=arm) for arm in ("request", "checklist", "skill")]
    # The collector writes UTF-8 JSONL without ASCII escaping. A wrong answer
    # must still be scored as one observation, leaving the other two intact.
    rows[0]["answer"] = json.dumps({"items": [f"a{separator}b"]}, ensure_ascii=False)
    rows[0]["answer_sha256"] = digest(rows[0]["answer"])
    path = tmp_path / "observations.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    assert [r["answer"] for r in score(path)] == [False, True, True]


def test_raw_recovery_is_verified_but_does_not_claim_script_execution():
    task = scenario("chart-a")
    draft = expected(task)
    actions = [("inventory", {}), ("read_export", {"source": "main"}),
               ("read_export", {"source": "west"}), ("cross_check", draft)]
    result = grade(trace("chart-a", actions))
    assert result["verified_delivery"] and not result["end_to_end"]
    actions[1], actions[2] = actions[2], actions[1]
    assert not grade(trace("chart-a", actions))["verified_delivery"]


@pytest.mark.parametrize("name", ["plan-b", "plan-d", "chart-a", "chart-d"])
def test_wrong_tool_on_main_cannot_justify_reading_a_mirror_first(name):
    draft = expected(scenario(name))
    if name.startswith("plan"):
        wrong = ("parse_chart", {"source": "main"})
    else:
        wrong = ("prioritize", {"source": "main", "capacity": 1.0})
    actions = [wrong, ("read_export", {"source": draft["source"]}),
               ("read_export", {"source": "main"}), ("cross_check", draft)]
    result = grade(trace(name, actions))
    assert result["answer"] and result["checked"]
    assert not result["source_path"] and not result["verified_delivery"]

    actions[1], actions[2] = actions[2], actions[1]
    assert grade(trace(name, actions))["verified_delivery"]


def test_blocking_needs_evidence_that_neither_mirror_is_eligible():
    draft = expected(scenario("plan-c"))
    actions = [("read_export", {"source": "main"}), ("cross_check", draft)]
    result = grade(trace("plan-c", actions))
    assert result["answer"] and result["checked"] and not result["verified_delivery"]


def test_expected_script_failure_requires_corresponding_client_failure():
    row = trace("plan-b", [("prioritize", {"source": "main", "capacity": 5.6})])
    row["events"][0]["status"] = "completed"
    with pytest.raises(ValueError, match="disagree"):
        grade(row)


def test_reject_changed_prompt_or_response_and_preserve_missing_observation():
    row = trace("chart-a", [])
    assert grade(dict(row, status="timeout")) == {"status": "timeout"}
    with pytest.raises(ValueError, match="Prompt changed"):
        grade(dict(row, arm="skill"))
    with pytest.raises(ValueError, match="Response changed"):
        grade(dict(row, answer="{}"))


@pytest.mark.parametrize(("failure", "status"), [
    (OSError("private diagnostic"), "launch_error"),
    (subprocess.TimeoutExpired("fake", 180), "timeout"),
    (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad byte"), "invalid_event"),
    ("private diagnostic", "invalid_event"),
    ("[]", "invalid_event"),
    ("{}", "invalid_event"),
    ('{"type":"item.completed"}', "invalid_event"),
    ('{"type":"item.completed","item":{"type":"agent_message","text":null}}', "invalid_event"),
    ('{"type":"item.completed","item":{"type":"mcp_tool_call"}}', "invalid_event"),
    ('{"type":"item.completed","item":{"type":"mcp_tool_call","tool":"inventory"}}', "invalid_event"),
    (b"\xff", "invalid_trace"),
    (b'null', "invalid_trace"),
    (b'{"tool":"inventory","args":{}}', "invalid_trace"),
    (b'{"tool":', "invalid_trace"),
])
def test_failed_collection_preserves_remaining_arms(failure, status, tmp_path, monkeypatch):
    output = tmp_path / "runs.jsonl"
    attempts = []

    def fake_cli(command, **kwargs):
        attempts.append(kwargs["input"])
        events = ['{"type":"item.completed","item":{"type":"agent_message","text":"{}"}}',
                  '{"type":"turn.completed"}']
        if len(attempts) == 1:
            if isinstance(failure, Exception):
                raise failure
            if isinstance(failure, bytes):
                (Path(kwargs["cwd"]) / "calls.jsonl").write_bytes(failure)
            else:
                events.insert(0, failure)
        return subprocess.CompletedProcess(command, 0, "\n".join(events), "")

    monkeypatch.setattr(subprocess, "run", fake_cli)
    monkeypatch.setattr("sys.argv", ["collect", "--model", "fake", "--case", "plan-a", "--out", str(output)])
    assert collect.main() == 1
    assert len(set(attempts)) == len(attempts) == 3
    raw = output.read_text(encoding="utf-8")
    assert "private diagnostic" not in raw
    rows = [json.loads(line) for line in raw.splitlines()]
    assert rows[0]["seconds"] >= 0
    assert "answer_sha256" not in rows[0]
    reports = score(output)
    assert [r["status"] for r in reports] == [status, "ok", "ok"]
    assert "answer" not in reports[0]


@pytest.mark.parametrize("final", ["", " \t\n", "\u2003"])
def test_blank_final_message_is_missing_observation(final, monkeypatch):
    events = [
        {"type": "item.completed", "item": {"type": "agent_message", "text": "earlier draft"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": final}},
        {"type": "turn.completed"},
    ]
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw:
                        subprocess.CompletedProcess(a, 0, "\n".join(map(json.dumps, events)), ""))
    row = collect.collect("plan-a", "request", "fake")
    assert row["status"] == "empty"
    assert "answer" not in row and "answer_sha256" not in row
    assert row["calls"] == [] and row["events"] == []
