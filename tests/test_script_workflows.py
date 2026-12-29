"""No model calls. Run the two shipped scripts and check the evaluation protocol."""

import json

import pytest

from evals.workflows import collect, score


@pytest.mark.parametrize("name", ["onboarding", "retention", "weekly", "daily"])
def test_scripts_match_independent_targets(name):
    data = collect.inputs()[name]
    skill, output = collect.execute(data)
    assert score.script_errors(data, output) == []
    prompts = {a: collect.prompt(data, a, skill, output) for a in collect.ARMS}
    instructions = (collect.ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    raw = "\n".join(data["csv"]) if "csv" in data else collect.markup(data)
    extra = json.dumps(output, separators=(",", ":"))
    for arm, text in prompts.items():
        assert raw in text
        assert (instructions in text) == (arm in {"skill", "assisted"})
        assert (extra in text) == (arm == "assisted")
    assert len(set(prompts.values())) == 4
    if skill == collect.RICE:
        output["features"][0]["selected"] = False
        assert "selected" in score.script_errors(data, output)
    else:
        output["items"][0]["period_stars"] = None
        assert "period_stars" in score.script_errors(data, output)


def test_greedy_oracle_uses_unrounded_values_and_skips_large_items():
    target = score.priorities({
        "capacity": "0.3",
        "csv": [
            "name,reach,impact,confidence,effort",
            "C,10,1,100%,1",
            "B,1,1,60%,0.2",
            "A,1,1,0.3001,0.1",
        ],
    })
    assert target == {"ranking": [["C", 10], ["A", 3], ["B", 3]], "selected": ["A", "B"]}
    assert score.differences(target, dict(target, selected=["A"])) == ["selected"]
    assert score.differences(target, dict(target, ranking=[["C", 10], ["B", 3], ["A", 3]])) == ["order"]
    assert score.differences(target, dict(target, ranking=[["C", 10], ["A", 3], ["B", 4]])) == ["scores"]


def test_incomplete_or_changed_evidence_cannot_be_scored(tmp_path):
    data = collect.inputs()["weekly"]
    skill, output = collect.execute(data)
    saved = json.dumps(output, sort_keys=True)
    answer = json.dumps(score.leaderboard(score.gains(data)))
    log = tmp_path / "results.jsonl"
    records = []
    for trial in (1, 2):
        stem = f"weekly-{trial}"
        (tmp_path / f"{stem}-script.json").write_text(saved, encoding="utf-8")
        for arm in collect.ARMS:
            (tmp_path / f"{stem}-{arm}.txt").write_text(answer, encoding="utf-8")
            records.append({
                "case": "weekly", "arm": arm, "trial": trial, "model_requested": "test",
                "script_sha256": collect.digest(saved), "status": "ok",
                "prompt_sha256": collect.digest(collect.prompt(data, arm, skill, output)),
                "output_sha256": collect.digest(answer),
            })

    def write(rows):
        log.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")

    write(records[:-1])
    with pytest.raises(ValueError, match="Incomplete"):
        score.score(tmp_path)
    write(records + [records[0]])
    with pytest.raises(ValueError, match="duplicate"):
        score.score(tmp_path)
    write(records)
    assert all(not r["errors"] for r in score.score(tmp_path))
    (tmp_path / "weekly-1-script.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Script evidence changed"):
        score.score(tmp_path)


@pytest.mark.parametrize(("original", "edited"), [("\r\n", "\n"), ("\n", "\r\n"), ("\r", "\n")])
def test_workflow_checks_original_answer_bytes(tmp_path, monkeypatch, original, edited):
    dest = tmp_path / "results"
    target = score.priorities(collect.inputs()["onboarding"])
    answer = json.dumps(target, indent=2).replace("\n", original)

    def fake_measure(text, model, output):
        output.write_bytes(answer.encode("utf-8"))
        return {"prompt_sha256": collect.digest(text), "model_requested": model,
                "status": "ok", "output_sha256": collect.digest(answer)}

    monkeypatch.setattr(collect, "measure", fake_measure)
    monkeypatch.setattr("sys.argv", [
        "collect", "--case", "onboarding", "--model", "test", "--out", str(dest),
    ])
    assert collect.main() == 0
    rows = score.score(dest)
    assert len(rows) == 8 and all(not row["errors"] for row in rows)

    (dest / "onboarding-1-request.txt").write_bytes(answer.replace(original, edited).encode("utf-8"))
    with pytest.raises(ValueError, match="Answer changed"):
        score.score(dest)


def test_ranking_checks_every_score_for_repeated_feature_names():
    target = score.priorities({"capacity": "1", "csv": [
        "name,reach,impact,confidence,effort", "Sync,9,1,1,1", "Sync,3,1,1,1",
    ]})
    assert score.differences(target, target) == []
    wrong = dict(target, ranking=[["Sync", 0], ["Sync", 3]])
    assert score.differences(target, wrong) == ["scores"]
    swapped = dict(target, ranking=[["Sync", 3], ["Sync", 9]])
    assert score.differences(target, swapped) == ["scores"]
