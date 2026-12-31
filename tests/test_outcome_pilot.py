"""Offline tests for evidence handling. No CLI calls or browser installs."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from evals.outcomes import repeat_fixture, run, summarize


def cases():
    return json.loads((run.HERE / "cases.json").read_text(encoding="utf-8"))


def test_repeat_uses_the_original_examples():
    original = {case["id"]: case["prompt"] for case in cases()}
    assert repeat_fixture.source() == original["audit"].split("\n", 1)[1]
    notes = ", ".join(f"{key} {text}" for key, text in repeat_fixture.SESSIONS.items())
    assert f"sample, user {notes}. No survey" in original["discovery"]


def test_repeat_replays_the_faults_without_sharing_a_cache():
    first = repeat_fixture.replay([["x", 100, None], ["x", 500, 30], ["z", 100, 0]], True)
    assert first == {"quotes": [90, 90, 90], "persist": {"returned": True}}
    fresh = repeat_fixture.replay([["x", 500, 30]], False)
    assert fresh == {"quotes": [350], "persist": {"returned": True}}


def test_input_isolation():
    for case in cases():
        prompts = [run.prompt(case, arm) for arm in run.ARMS]
        source = (run.ROOT / "skills" / case["skill"] / "SKILL.md").read_text(encoding="utf-8")
        assert [source in text for text in prompts] == [False, False, True]
        assert [case["checklist"] in text for text in prompts] == [False, True, False]
        assert all(text.count(case["prompt"]) == 1 for text in prompts)
        assert all(text.endswith(prompts[0].split("\n\n", 1)[1]) for text in prompts)


@pytest.mark.parametrize(("events", "status"), [
    ([], "incomplete"),
    ([{"type": "item.started", "item": {"type": "command_execution"}}], "unexpected_item"),
    ([{"type": "turn.completed"}], "ok"),
])
def test_cli_exit_alone_is_insufficient(events, status, tmp_path, monkeypatch):
    def fake_cli(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, "\n".join(map(json.dumps, events)), "")

    monkeypatch.setattr(run.subprocess, "run", fake_cli)
    output = tmp_path / "answer.txt"
    output.write_text("an answer", encoding="utf-8")
    result = run.measure("task", "model", output)
    assert result["status"] == status
    assert result["cost"] is None
    assert result.get("usage") is None


@pytest.mark.parametrize(("failure", "status"), [
    ("private diagnostic", "invalid_event"),
    ("[]", "invalid_event"),
    ("{}", "invalid_event"),
    ('{"type":"item.started"}', "invalid_event"),
    (b"\xff", "unreadable_output"),
    ('{"type":"item.started","item":[]}', "invalid_event"),
    ('{"type":"item.completed","item":{"type":[]}}', "invalid_event"),
    (OSError("private diagnostic"), "launch_error"),
    (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad byte"), "invalid_event"),
    (subprocess.TimeoutExpired("fake", 180), "timeout"),
])
def test_failed_attempt_does_not_abort_or_score_the_comparison(failure, status, tmp_path, monkeypatch):
    dest = tmp_path / "results"
    attempts = []

    def fake_cli(command, **kwargs):
        attempts.append(kwargs["input"])
        events = '{"type":"turn.completed"}'
        answer = b"{}"
        if len(attempts) == 2:
            if isinstance(failure, Exception):
                raise failure
            if isinstance(failure, bytes):
                answer = failure
            else:
                events += "\n" + failure
        Path(command[command.index("--output-last-message") + 1]).write_bytes(answer)
        return subprocess.CompletedProcess(command, 0, events, "")

    monkeypatch.setattr(run.subprocess, "run", fake_cli)
    monkeypatch.setattr("sys.argv", ["run", "--model", "fake", "--case", "discovery", "--out", str(dest)])
    assert run.main() == 1
    assert len(attempts) == len(set(attempts)) == 3
    assert "private diagnostic" not in (dest / "results.jsonl").read_text(encoding="utf-8")
    rows = summarize.summarize(dest)
    assert [row["status"] for row in rows] == ["ok", status, "ok"]
    assert rows[1]["seconds"] >= 0
    assert rows[1]["cost"] is None
    assert "check_failures" not in rows[1]
    assert "output_sha256" not in rows[1]


@pytest.mark.parametrize(("original", "edited"), [(b"\r\n", b"\n"), (b"\n", b"\r\n"), (b"\r", b"\n")])
def test_answer_digest_preserves_line_endings(original, edited, tmp_path, monkeypatch):
    dest = tmp_path / "results"
    answer = original.join([b"{", '  "note": "café"'.encode("utf-8"), b"}"])

    def fake_cli(command, **kwargs):
        Path(command[command.index("--output-last-message") + 1]).write_bytes(answer)
        return subprocess.CompletedProcess(command, 0, '{"type":"turn.completed"}', "")

    monkeypatch.setattr(run.subprocess, "run", fake_cli)
    monkeypatch.setattr("sys.argv", ["run", "--model", "fake", "--case", "discovery", "--out", str(dest)])
    assert run.main() == 0
    rows = summarize.summarize(dest)
    assert [row["output_sha256"] for row in rows] == [hashlib.sha256(answer).hexdigest()] * 3

    (dest / "discovery-request.txt").write_bytes(answer.replace(original, edited))
    with pytest.raises(ValueError, match="output changed"):
        summarize.summarize(dest)


def test_summarize_rejects_partial_mixed_and_changed_outputs(tmp_path):
    case = next(c for c in cases() if c["id"] == "discovery")
    records = []
    for arm in run.ARMS:
        records.append({
            "case": case["id"], "arm": arm, "model_requested": "same", "status": "ok",
            "prompt_sha256": run.digest(run.prompt(case, arm)), "output_sha256": run.digest("{}"),
        })
        (tmp_path / f"discovery-{arm}.txt").write_text("{}", encoding="utf-8")

    def write(rows):
        (tmp_path / "results.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")

    write(records[:2])
    with pytest.raises(ValueError, match="incomplete"):
        summarize.summarize(tmp_path)
    write(records + [records[0]])
    with pytest.raises(ValueError, match="duplicate"):
        summarize.summarize(tmp_path)
    write([*records[:2], dict(records[2], model_requested="different")])
    with pytest.raises(ValueError, match="model"):
        summarize.summarize(tmp_path)
    write(records)
    assert all(row["check_failures"]["json"] for row in summarize.summarize(tmp_path))
    (tmp_path / "discovery-request.txt").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="output changed"):
        summarize.summarize(tmp_path)


@pytest.mark.parametrize("line", [None, True, "7", 7.0, 0, 15])
def test_audit_checks_line_on_every_finding(line):
    findings = [{"line": n, "problem": "p", "witness": "w"} for n in (3, 5, 13)]
    extra = {"problem": "p", "witness": "w"}
    if line is not None:
        extra["line"] = line
    findings.append(extra)
    assert summarize.check_json("audit", json.dumps({"findings": findings})) == ["line"]
    extra["line"] = 7
    assert not summarize.check_json("audit", json.dumps({"findings": findings}))


@pytest.mark.parametrize(("case", "valid", "field", "ambiguous"), [
    ("discovery", '{"completed":1,"blocked_install":["A","B"],"decision":"improve-first-run",'
     '"evidence":"A","experiment":"test","question":"why?"}',
     '"completed":1', r'"completed":0,"\u0063ompleted":1'),
    ("trends", '{"leaders":[{"name":"magnitudedev/magnitude","gain":6347},'
     '{"name":"dmtrKovalenko/fframes","gain":1789}],"unknown":["grapedjuice/ytm-rs"],'
     '"sum_known":9711,"observation":"snapshot"}',
     '"gain":6347', '"gain":0,"gain":6347'),
    ("audit", '{"findings":[{"line":3,"problem":"cache","witness":"a"},'
     '{"line":5,"problem":"discount","witness":"b"},{"line":13,"problem":"write","witness":"c"}]}',
     '"line":5', '"line":99,"line":5'),
])
def test_json_scores_reject_conflicting_fields(case, valid, field, ambiguous):
    assert summarize.check_json(case, valid) == []
    assert summarize.check_json(case, valid.replace(field, ambiguous)) == ["duplicate JSON field"]


def test_unknown_is_not_zero_or_missing():
    raw = {"leaders": [{"name": "magnitudedev/magnitude", "gain": 6347},
                       {"name": "dmtrKovalenko/fframes", "gain": 1789}],
           "unknown": ["grapedjuice/ytm-rs"], "sum_known": 9711, "observation": "Review me."}
    assert not summarize.check_json("trends", json.dumps(raw))
    raw["unknown"] = []
    assert summarize.check_json("trends", json.dumps(raw)) == ["unknown"]
    assert summarize.check_json("trends", "unavailable") == ["invalid JSON"]


@pytest.mark.skipif(not shutil.which("node"), reason="requires Node, not Playwright")
def test_finder_pairs_visible_names_and_gains_through_reset():
    script = r"""
const assert = require('node:assert/strict');
const { finder } = require('./evals/outcomes/browser.cjs');

async function failures(initial, filtered, restored) {
  const views = [initial, filtered, 'No matches', restored];
  const page = {
    locator: () => ({ innerText: () => views.shift() }),
    fill() {}, waitForTimeout() {}, click() {}, inputValue: () => ''
  };
  const failed = [];
  await finder(page, (name, ok) => { if (!ok) failed.push(name); });
  return failed;
}

(async () => {
  const one = 'dmtrKovalenko/fframes +1,789';
  const rows = ['rustdesk/rustdesk +1,575', 'magnitudedev/\nmagnitude +6,347', one];
  const good = rows.join('\n');
  const reversed = '+1,789 stars dmtrKovalenko/fframes\n6347 magnitudedev/magnitude\n1575 rustdesk/rustdesk';
  const swapped = good.replace('1,575', '6,347').replace('magnitude +6,347', 'magnitude +1,575');
  assert.deepEqual(await failures(good, one, reversed), []);
  assert.deepEqual(await failures(swapped, one, good), ['initial']);
  assert.deepEqual(await failures(good, one, swapped), ['restore']);
  assert.deepEqual(await failures(good, one.replace('1,789', '1,575'), good), ['filter']);
  const detached = 'rustdesk/rustdesk magnitudedev/magnitude dmtrKovalenko/fframes 1575 6347 1789';
  assert.deepEqual(await failures(detached, one, good + '\n6347'), ['initial', 'restore']);
  assert.deepEqual(await failures(good.replace('1,575', '11,575'), one, good), ['initial']);
  // A percentage, scaled number, or decimal fraction is not a raw star gain.
  for (const wrong of ['1,789%', '1,789 ％', '1,789 k', '.1789']) {
    const wrongRow = one.replace('+1,789', wrong);
    const wrongRows = good.replace(one, wrongRow);
    assert.deepEqual(await failures(wrongRows, wrongRow, wrongRows),
      ['initial', 'filter', 'restore'], wrong);
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    subprocess.run(["node", "-e", script], cwd=run.ROOT, check=True)


@pytest.mark.skipif(not shutil.which("node"), reason="requires Node, not Playwright")
def test_preferences_save_requires_new_visible_feedback():
    script = r"""
const assert = require('node:assert/strict');
const { preferences } = require('./evals/outcomes/browser.cjs');

async function failures(before, after) {
  let status = before;
  let digest = false;
  const page = {
    title: () => 'Alerts',
    innerText: id => id === 'h1' ? 'Alerts' : id === '#save' ? 'Save' : status.text,
    isChecked: id => id === '#mentions' || digest,
    evaluate: () => true,
    locator: id => ({
      isVisible: () => id === '#time' ? digest : status.visible,
      evaluate: () => true,
    }),
    getByRole: () => ({check() { digest = true; }, uncheck() { digest = false; }}),
    inputValue: () => '09:00',
    click(id) { assert.equal(id, '#save'); status = after; },
  };
  const failed = [];
  await preferences(page, (name, ok) => { if (!ok) failed.push(name); });
  return failed;
}

(async () => {
  const empty = {visible: true, text: ''};
  const saved = {visible: true, text: 'Saved'};
  const hidden = {visible: false, text: 'Saved'};
  assert.deepEqual(await failures(empty, saved), []);
  assert.deepEqual(await failures(saved, saved), ['save'], 'stale feedback');
  assert.deepEqual(await failures(empty, hidden), ['save'], 'hidden feedback');
  assert.deepEqual(await failures(hidden, saved), [], 'revealed feedback');
  assert.deepEqual(await failures(empty, empty), ['save'], 'no feedback');
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    subprocess.run(["node", "-e", script], cwd=run.ROOT, check=True)


@pytest.mark.skipif(shutil.which("node") is None, reason="requires Node.js")
def test_mobile_requires_complete_positive_counts_across_sort_states():
    script = r"""
const assert = require('node:assert/strict');
const { mobile } = require('./evals/outcomes/browser.cjs');

async function run(values) {
  const states = ['initial', 'total', 'today'];
  let stage = 0;
  function text() {
    const rows = ['magnitudedev/\nmagnitude Total stars: 17,458 Today: +1,473',
      'zed-industries/gpui Today: +1,078 Total stars: 5,306',
      'ruvnet/RuView Total stars: 107,029 Today: ' + values[stage]];
    return (stage === 1 ? [2, 0, 1] : [0, 1, 2]).map(i => rows[i]).join('\n');
  }
  const page = {
    locator: () => ({innerText: text, boundingBox: () => ({width: 44, height: 44})}),
    click(id) { stage = states.indexOf(id.slice(1)); },
    evaluate: () => true, waitForTimeout() {},
  };
  const failed = [];
  await mobile(page, (name, ok) => { if (!ok) failed.push(name); });
  return failed;
}
(async () => {
  assert.deepEqual(await run(['+251', '251', '+251']), []);
  for (const bad of ['+2,510', '−251', '+251.9', '+251k', '251%']) {
    for (const [i, name] of ['initial', 'total', 'today'].entries()) {
      const values = ['+251', '+251', '+251'];
      values[i] = bad;
      assert.deepEqual(await run(values), [name], bad + ' at ' + name);
    }
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
    subprocess.run(["node", "-e", script], cwd=run.ROOT, check=True)


def visual_fixture(tmp_path):
    case = next(c for c in cases() if c["id"] == "preferences")
    browser = tmp_path / "browser"
    browser.mkdir()
    records, views = [], []
    for arm in run.ARMS:
        key = "preferences-" + arm
        (tmp_path / f"{key}.txt").write_text(arm, encoding="utf-8")
        records.append({
            "case": "preferences", "arm": arm, "model_requested": "same", "status": "ok",
            "prompt_sha256": run.digest(run.prompt(case, arm)), "output_sha256": run.digest(arm),
        })
        for width in (390, 1280):
            views.append({
                "key": key, "width": width, "failures": [], "output_sha256": run.digest(arm),
                "screenshot_sha256": run.digest(f"{arm}/{width}"),
            })
            (browser / f"{key}-{width}.png").write_bytes(f"{arm}/{width}".encode())
    (tmp_path / "results.jsonl").write_text("\n".join(map(json.dumps, records)), encoding="utf-8")
    return browser / "scores.json", views


@pytest.mark.parametrize("problem", ["changed", "missing", "capture_failed", "legacy"])
def test_blind_review_rejects_unverified_screenshots_before_export(tmp_path, problem):
    from evals.outcomes import blind

    scores, views = visual_fixture(tmp_path)
    image = scores.parent / "preferences-request-390.png"
    if problem == "changed":
        image.write_bytes(b"wrong screenshot")
    elif problem == "missing":
        image.unlink()
    elif problem == "capture_failed":
        # The old file still exists after a failed rerun. Do not export it.
        views[0]["failures"] = ["interaction: screenshot timed out"]
        views[0]["screenshot_sha256"] = None
    else:
        for view in views:
            del view["screenshot_sha256"]
    scores.write_text(json.dumps(views), encoding="utf-8")
    # Existing functional scores remain inspectable without visual evidence.
    assert len(summarize.summarize(tmp_path)) == 3
    dest = tmp_path / "review"
    with pytest.raises(ValueError, match="screenshot"):
        blind.export(tmp_path, dest)
    assert not dest.exists()


def test_visual_review_requires_matching_viewports_and_hides_arm_names(tmp_path):
    from evals.outcomes import blind

    scores, views = visual_fixture(tmp_path)
    scores.write_text(json.dumps(views[:-1]), encoding="utf-8")
    dest = tmp_path / "review"
    with pytest.raises(ValueError, match="viewport"):
        blind.export(tmp_path, dest)
    scores.write_text(json.dumps(views), encoding="utf-8")
    blind.export(tmp_path, dest)
    mapping = json.loads((dest / "answer-key.json").read_text())["preferences"]
    assert set(mapping.values()) == set(run.ARMS)
    assert len(list((dest / "images").iterdir())) == 6
    for letter, arm in mapping.items():
        for width in (390, 1280):
            image = dest / "images" / f"preferences-{letter}-{width}.png"
            assert image.read_bytes() == f"{arm}/{width}".encode()
    views[0]["output_sha256"] = "stale"
    scores.write_text(json.dumps(views), encoding="utf-8")
    with pytest.raises(ValueError, match="stale"):
        summarize.summarize(tmp_path)
