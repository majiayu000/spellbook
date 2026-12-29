from __future__ import annotations

import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/product-manager-toolkit/scripts/rice_prioritizer.py"
VALID_ROW = {"name": "Valid feature", "reach": "100", "impact": "high", "confidence": "80%", "effort": "m"}


def run_cli(
    tmp_path: Path, rows: list[dict[str, str]], output: str = "json", capacity: str = "1"
) -> subprocess.CompletedProcess[str]:
    input_path = tmp_path / "features.csv"
    with input_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(VALID_ROW))
        writer.writeheader()
        writer.writerows(rows)
    return run_csv_file(input_path, output, capacity)


def run_csv_file(input_path: Path, output: str, capacity: str = "1") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(input_path), "--output", output, "--capacity", capacity],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def reject_nonfinite_constant(value: str) -> None:
    raise AssertionError(f"non-standard JSON constant: {value}")


def test_valid_features_keep_scores_order_and_selection(tmp_path: Path) -> None:
    result = run_cli(tmp_path, [VALID_ROW, {**VALID_ROW, "name": "Higher score", "reach": "200"}])

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    payload = json.loads(result.stdout, parse_constant=reject_nonfinite_constant)
    assert [feature["name"] for feature in payload["features"]] == ["Higher score", "Valid feature"]
    assert [feature["rice_score"] for feature in payload["features"]] == [320.0, 160.0]
    assert [feature["selected"] for feature in payload["features"]] == [True, False]
    assert [feature["name"] for feature in payload["roadmap"]] == ["Higher score"]


@pytest.mark.parametrize("output", ["json", "text", "csv"])
@pytest.mark.parametrize("reach", ["-1000", "-5%"])
def test_negative_reach_fails_before_publishing_rankings(tmp_path, reach, output):
    rows = [VALID_ROW, {**VALID_ROW, "name": "Invalid audience", "reach": reach}]
    result = run_cli(tmp_path, rows, output, capacity="2")

    assert result.returncode == 1
    assert result.stdout == ""
    assert "reach must be non-negative for Invalid audience" in result.stderr


def test_zero_and_positive_fractional_reach_remain_valid(tmp_path):
    rows = [{**VALID_ROW, "name": value, "reach": value} for value in ("0", "0.25", "25%")]
    result = run_cli(tmp_path, rows)

    assert result.returncode == 0, result.stderr
    features = json.loads(result.stdout)["features"]
    assert [(row["name"], row["reach"]) for row in features] == [
        ("0.25", 0.25), ("25%", 0.25), ("0", 0.0)
    ]


@pytest.mark.parametrize("output", ["json", "text", "csv"])
@pytest.mark.parametrize("field", ["reach", "impact", "effort"])
@pytest.mark.parametrize("value", ["NaN", "inf", "-inf", "NaN%", "inf%", "-inf%", "1e309"])
def test_nonfinite_inputs_fail_without_partial_output(tmp_path: Path, output: str, field: str, value: str) -> None:
    result = run_cli(tmp_path, [VALID_ROW, {**VALID_ROW, "name": "Invalid feature", field: value}], output)

    assert result.returncode == 1
    assert result.stdout == ""
    assert f"error: {field} must be finite" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("output", ["json", "text", "csv"])
@pytest.mark.parametrize(
    "overrides",
    [
        {"reach": "1e308", "impact": "2"},
        {"reach": "1e308", "impact": "-2"},
        {"reach": "1e308", "impact": "2", "confidence": "0"},
        {"reach": "1e308", "impact": "1", "confidence": "1", "effort": "0.1"},
    ],
)
def test_nonfinite_computed_scores_fail_without_partial_output(
    tmp_path: Path, output: str, overrides: dict[str, str]
) -> None:
    result = run_cli(tmp_path, [VALID_ROW, {**VALID_ROW, "name": "Overflow feature", **overrides}], output)

    assert result.returncode == 1
    assert result.stdout == ""
    assert "error: RICE score must be finite for Overflow feature" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("confidence", ["NaN", "inf", "-inf", "NaN%", "inf%", "-inf%"])
def test_confidence_still_rejects_nonfinite_values(tmp_path: Path, confidence: str) -> None:
    result = run_cli(tmp_path, [{**VALID_ROW, "confidence": confidence}])

    assert result.returncode == 1
    assert result.stdout == ""
    assert "error: confidence must be between" in result.stderr


def test_sample_workflow_remains_unchanged(tmp_path: Path) -> None:
    sample_path = tmp_path / "sample.csv"
    sample = subprocess.run(
        [sys.executable, str(SCRIPT), "sample", "--sample-output", str(sample_path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert sample.returncode == 0, sample.stderr
    with sample_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    result = run_cli(tmp_path, rows)

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout, parse_constant=reject_nonfinite_constant)
    assert [feature["name"] for feature in payload["features"]] == [
        "Self-serve onboarding checklist", "CSV import error preview", "Advanced admin analytics"
    ]
    assert [feature["rice_score"] for feature in payload["features"]] == [4800.0, 1900.0, 360.0]


@pytest.mark.parametrize("output", ["json", "csv", "text"])
@pytest.mark.parametrize(("limit", "selected"), [
    ("0.3", ["A", "B"]),
    ("0.29999999999999993", ["A", "C"]),
])
def test_fractional_capacity(tmp_path: Path, output: str, limit: str, selected: list[str]) -> None:
    rows = [
        {**VALID_ROW, "name": "A", "effort": "0.1"},
        {**VALID_ROW, "name": "B", "effort": "0.2"},
        {**VALID_ROW, "name": "C", "reach": "1", "effort": "0.01"},
    ]
    result = run_cli(tmp_path, rows, output, limit)
    assert result.returncode == 0, result.stderr
    if output == "json":
        payload = json.loads(result.stdout)
        assert [row["name"] for row in payload["roadmap"]] == selected
        actual = [row["name"] for row in payload["features"] if row["selected"]]
    elif output == "csv":
        actual = [row["name"] for row in csv.DictReader(result.stdout.splitlines()) if row["selected"] == "True"]
    else:
        actual = [line.split("|")[2].strip() for line in result.stdout.splitlines() if line.endswith("| yes |")]
    assert actual == selected


@pytest.mark.parametrize("output", ["json", "csv", "text"])
def test_negative_capacity_fails_without_a_roadmap(tmp_path: Path, output: str) -> None:
    result = run_cli(tmp_path, [VALID_ROW], output, capacity="-0.25")

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.strip() == "error: capacity must be non-negative"


def test_zero_capacity_keeps_rankings_without_selecting_work(tmp_path: Path) -> None:
    result = run_cli(tmp_path, [VALID_ROW], capacity="0")

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["roadmap"] == []
    assert [(item["name"], item["selected"]) for item in payload["features"]] == [
        ("Valid feature", False)
    ]


@pytest.mark.parametrize("capacity", ["NaN", "inf", "-inf", "1e309"])
def test_nonfinite_capacity_returns_clean_error(tmp_path: Path, capacity: str) -> None:
    result = run_cli(tmp_path, [VALID_ROW], capacity=capacity)
    assert result.returncode != 0
    assert result.stdout == ""
    assert "error:" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(("reach", "impact", "confidence", "effort", "expected"), [
    ("5139", "3", "94%", "0.80", 18114.98),
    ("7042", "3", "71%", "1.12", 13392.38),
    ("107", "0.025", "high", "m", 2.68),
    ("537", "0.005", "high", "m", 2.68),
    ("15", "0.5", "66.6%", "1", 5.00),
])
def test_score_rounds_decimal_half_to_even(tmp_path, reach, impact, confidence, effort, expected):
    result = run_cli(tmp_path, [
        dict(VALID_ROW, reach=reach, impact=impact, confidence=confidence, effort=effort)
    ], capacity="2")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["features"][0]["rice_score"] == expected
    assert payload["roadmap"][0]["rice_score"] == expected


def test_score_ties_preserve_input_order_and_do_not_sort_by_display(tmp_path):
    result = run_cli(tmp_path, [
        dict(VALID_ROW, name="Lower", reach="3", impact="0.999", confidence="high", effort="1"),
        dict(VALID_ROW, name="First", reach="3", impact="1", confidence="high", effort="1"),
        dict(VALID_ROW, name="Second", reach="3", impact="0.1", confidence="high", effort="0.1"),
    ])
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert [row["rice_score"] for row in payload["features"]] == [3, 3, 3]
    assert [row["name"] for row in payload["features"]] == ["First", "Second", "Lower"]
    assert [row["name"] for row in payload["roadmap"]] == ["First"]


@pytest.mark.parametrize(("field", "percent", "decimal"), [
    ("confidence", "66.6%", "0.666"),
    ("confidence", "66.6", "0.666"),
    ("impact", "66.6%", "0.666"),
    ("reach", "66.6%", "0.666"),
    ("effort", "56.7%", "0.567"),
])
def test_equal_percentages_preserve_ties_and_capacity(tmp_path, field, percent, decimal):
    rows = [
        {**VALID_ROW, "name": "Earlier", field: percent},
        {**VALID_ROW, "name": "Later", field: decimal},
    ]
    result = run_cli(tmp_path, rows, capacity=decimal if field == "effort" else "1")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert [r[field] for r in payload["features"]] == [float(decimal)] * 2
    assert [r["name"] for r in payload["features"]] == ["Earlier", "Later"]
    assert [r["name"] for r in payload["roadmap"]] == ["Earlier"]


def test_confidence_percentage_boundaries(tmp_path):
    expected = {"0": 0, "0%": 0, "1": 1, "1%": 0.01, "100": 1, "100%": 1}
    rows = [dict(VALID_ROW, name=value, confidence=value) for value in expected]
    result = run_cli(tmp_path, rows)
    assert result.returncode == 0, result.stderr
    assert {r["name"]: r["confidence"] for r in json.loads(result.stdout)["features"]} == expected


@pytest.mark.parametrize("output", ["json", "text", "csv"])
@pytest.mark.parametrize(("source", "error"), [
    ("name,reach,impact,confidence,effort,reach\nA,1000,2,80%,1,1\n", "duplicate columns: reach"),
    ("name,reach,impact,confidence,effort\nA,10,1,1,1\nB,1,000,2,80,1\n", "record 3 has more fields"),
    ("reach,impact,confidence,effort,name\n10,1,1,1\n", "record 2 must have a feature name"),
    ("name,reach,impact,confidence,effort\n  ,10,1,1,1\n", "record 2 must have a feature name"),
    ('name,reach,impact,confidence,effort,note\nA,10,1,1,1,"open\nB,20,1,1,1,note\n', "invalid input CSV"),
])
def test_ambiguous_csv_fails_before_ranking(tmp_path, output, source, error):
    path = tmp_path / "features.csv"
    path.write_bytes(source.encode("utf-8"))
    result = run_csv_file(path, output)

    assert result.returncode == 1
    assert result.stdout == ""
    assert "error:" in result.stderr and error in result.stderr
    assert "Traceback" not in result.stderr


def test_bom_and_quoted_csv_match_plain_input(tmp_path):
    path = tmp_path / "features.csv"
    source = (
        'effort,name,confidence,impact,reach,note\r\n'
        '1,"Import, preview",80%,2,1000,"line 1\r\nline 2"\r\n'
        '1,Search,1,1,10\r\n'
    )
    path.write_bytes(source.encode("utf-8"))
    plain = run_csv_file(path, "json")
    path.write_bytes(source.encode("utf-8-sig"))
    bom = run_csv_file(path, "json")

    assert plain.returncode == bom.returncode == 0, bom.stderr
    assert plain.stdout == bom.stdout
    assert [r["name"] for r in json.loads(bom.stdout)["roadmap"]] == ["Import, preview"]


@pytest.mark.parametrize(("name", "shown"), [
    ("Import | Preview", r"Import \| Preview"),
    (r"Filter \| Archive", r"Filter \\\| Archive"),
    ("Search\nHistory", "Search History"),
    ("Search\rHistory", "Search History"),
    ("导入\r\n预览 | 保存", r"导入 预览 \| 保存"),
    (r"Path C:\Tools", r"Path C:\Tools"),
])
def test_text_keeps_feature_name_in_one_table_cell(tmp_path, name, shown):
    rows = [{**VALID_ROW, "name": name, "reach": "200"}, VALID_ROW]
    result = run_cli(tmp_path, rows, "text")

    assert result.returncode == 0, result.stderr
    assert result.stdout.endswith(
        f"| 1 | {shown} | 320.0 | fill-in | 1.0 | yes |\n"
        "| 2 | Valid feature | 160.0 | fill-in | 1.0 | no |\n"
    )


def test_json_and_csv_keep_original_feature_names(tmp_path):
    name = "导入\\|预览\nApproval | Review"
    rows = [{**VALID_ROW, "name": name}]
    as_json = run_cli(tmp_path, rows, "json")
    as_csv = run_cli(tmp_path, rows, "csv")

    assert as_json.returncode == 0, as_json.stderr
    assert as_csv.returncode == 0, as_csv.stderr
    payload = json.loads(as_json.stdout)
    assert payload["features"][0]["name"] == payload["roadmap"][0]["name"] == name
    assert next(csv.DictReader(as_csv.stdout.splitlines(keepends=True)))["name"] == name


def test_sample_preserves_an_existing_output(tmp_path: Path) -> None:
    path = tmp_path / "sample_features.csv"
    original = b"name,reach,impact,confidence,effort\r\nEdited feature,100,high,80%,m\r\n"
    path.write_bytes(original)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "sample"], cwd=tmp_path,
        capture_output=True, text=True, timeout=10,
    )
    assert path.read_bytes() == original
    assert result.returncode == 1
    assert result.stdout == ""
    assert "error:" in result.stderr and "sample_features.csv" in result.stderr
    assert "Traceback" not in result.stderr


def test_csv_round_trips_windows_stdout_without_extra_carriage_returns(tmp_path: Path) -> None:
    path = tmp_path / "features.csv"
    name = "Import\r\npreview"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(VALID_ROW))
        writer.writeheader()
        writer.writerow({**VALID_ROW, "name": name})
    # Force Windows text-stream semantics so this regression also runs on Linux.
    result = subprocess.run(
        [sys.executable, "-c",
         "import runpy, sys; sys.stdout.reconfigure(newline='\\r\\n'); "
         "sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name='__main__')",
         str(SCRIPT), str(path), "--output", "csv"],
        capture_output=True, check=False, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    rows = list(csv.reader(result.stdout.decode("utf-8").splitlines(keepends=True)))
    assert len(rows) == 2
    assert rows[1][0] == name
