"""Exit codes of the metric-reconciliation completion gate."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/metric-reconciliation/scripts/delta_check.py"


def run(tmp_path, content, *args):
    source = tmp_path / "reconciliation.json"
    source.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), str(source), *args],
                          capture_output=True, text=True)


def report(*rows, **extra):
    return {"canonical": {"value": 100}, "alternate": {"value": 200}, "rows": list(rows), **extra}


def row(amount, **extra):
    return {"cause": "refunds", "amount": amount, "evidence": "ledger filter", **extra}


@pytest.mark.parametrize(("data", "code"), [
    (report(row(100)), 0),
    (report(row(99.99)), 0),  # The tolerance is inclusive, exactly at the boundary.
    (report(row(99.98)), 1),
    (report(row(99.98), tolerance=0.02), 0),
    (report(row(60), row(40, open=True)), 1),  # Open rows never close the gap.
    (report(row(100), row(5, open=True)), 0),
    (report(row(100), row(25, open=False)), 1),  # A closed row always counts.
    (report(), 1),
])
def test_balance(tmp_path, data, code):
    result = run(tmp_path, data)
    assert result.returncode == code, result.stdout + result.stderr
    assert ("UNBALANCED" in result.stdout) == (code == 1)


@pytest.mark.parametrize("bad", [
    {"cause": "unknown", "evidence": "ledger filter"},
    {"cause": "unknown", "evidence": "ledger filter", "open": True},
    row("abc"), row("abc", open=True), row(None), row(True), row(float("nan")),
    {"cause": "unknown", "amount": 0},
    row(25, open="false"), row(25, open="true"), row(25, open=""), row(25, open=0),
    row(25, open=1), row(25, open=None),
    row(0, evidence=True), row(0, evidence=" "),
    "not an object",
])
def test_malformed_row_is_not_reported_as_a_balance_result(tmp_path, bad):
    result = run(tmp_path, report(row(100), bad))
    assert result.returncode == 2
    assert "BALANCED" not in result.stdout
    assert "row 1" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("is_open", [False, True])
@pytest.mark.parametrize("cause_fields", [{}, {"cause": ""}, {"cause": " \t"}, {"cause": None},
                                          {"cause": False}, {"cause": 25}])
def test_row_requires_cause_even_when_amounts_balance(tmp_path, is_open, cause_fields):
    bad = {"amount": 0 if is_open else 100, "evidence": "ledger filter", "open": is_open, **cause_fields}
    result = run(tmp_path, report(row(100 if is_open else 0), bad))
    assert result.returncode == 2
    assert result.stdout == ""
    assert "row 1" in result.stderr and "cause" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("content", [
    "{", "[]", {"canonical": {"value": 1}, "rows": []}, report(tolerance="wide"),
    report(tolerance=-1), {"canonical": {"value": 1}, "alternate": {"value": 1}},
])
def test_malformed_file_exits_two(tmp_path, content):
    result = run(tmp_path, content)
    assert result.returncode == 2
    assert result.stderr and "Traceback" not in result.stderr


def test_missing_file_and_bad_option_exit_two(tmp_path):
    missing = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "none.json")],
                             capture_output=True, text=True)
    assert missing.returncode == 2
    assert run(tmp_path, report(row(100)), "--tolerance").returncode == 2


def test_subcent_amounts_remain_visible_in_report(tmp_path):
    data = {"canonical": {"value": 10}, "alternate": {"value": 10.004}, "tolerance": 0.001,
            "rows": [row(0.001), row(-0.0004, cause="pending", open=True)]}
    result = run(tmp_path, data)
    assert result.returncode == 1, result.stderr
    assert result.stdout.splitlines() == [
        "gap        = 0.004",
        "explained  = 0.001",
        "residual   = 0.003 (tolerance 0.001)",
        "OPEN row 1: pending -0.0004 (excluded from sum)",
        "UNBALANCED: report the residual as an open item",
    ]


def test_display_preserves_default_tolerance_boundary_and_cents_style(tmp_path):
    above = run(tmp_path, report(row("99.986")))
    assert above.returncode == 1
    assert "residual   = 0.014 (tolerance 0.01)" in above.stdout

    at = run(tmp_path, report(row("99.9900")))
    assert at.returncode == 0
    assert "gap        = 100.00" in at.stdout
    assert "explained  = 99.99" in at.stdout
    assert "residual   = 0.01 (tolerance 0.01)" in at.stdout


@pytest.mark.parametrize(("file_value", "cli_value", "code"), [
    (1, "0", 1),   # An explicit zero tightens a previously permissive report.
    (0, "0.5", 0),  # Loosen a strict report exactly to the inclusive boundary.
])
def test_cli_tolerance_overrides_file(tmp_path, file_value, cli_value, code):
    result = run(tmp_path, report(row(99.5), tolerance=file_value), "--tolerance", cli_value)
    assert result.returncode == code, result.stdout + result.stderr
    assert f"residual   = 0.50 (tolerance {cli_value})" in result.stdout


@pytest.mark.parametrize(("file_value", "cli_value"), [(1, "-1"), (-1, "1"), ("invalid", "1")])
def test_tolerance_override_does_not_hide_invalid_input(tmp_path, file_value, cli_value):
    result = run(tmp_path, report(row(100), tolerance=file_value), "--tolerance", cli_value)
    assert result.returncode == 2
    assert not result.stdout
    assert "tolerance" in result.stderr


@pytest.mark.parametrize(("content", "key"), [
    ('{"canonical":{"value":100},"alternate":{"value":200},"rows":[],'
     '"tolerance":0,"tolerance":100}', "tolerance"),
    ('{"canonical":{"value":100,"value":200},"alternate":{"value":200},"rows":[]}', "value"),
    (r'{"canonical":{"value":100},"alternate":{"value":200},"rows":['
     r'{"cause":"refunds","evidence":"ledger","amount":10,"\u0061mount":100}]}', "amount"),
])
def test_duplicate_json_fields_do_not_produce_balance_results(tmp_path, content, key):
    result = run(tmp_path, content)
    assert result.returncode == 2
    assert result.stdout == ""
    assert f"duplicate field {key!r}" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(("gap", "amounts", "tolerance", "residual", "code"), [
    ("1.0000000000000000000000000001", ["1"], "0", "1e-28", 1),
    ("1", ["1", "1e-28"], "0", "-1e-28", 1),
    ("0.0100000000000000000000000001", [], "0.01", "0.0100000000000000000000000001", 1),
    ("-0.0100000000000000000000000001", [], "0.01", "-0.0100000000000000000000000001", 1),
    ("1e-28", ["1", "1e-28", "-1"], "0", "0", 0),
    ("1e-28", ["1", "-1", "1e-28"], "0", "0", 0),
    ("0.02", ["1e28", "0.02", "-1e28"], "0", "0", 0),
    ("1.00000000000000000000000000001", [], "1", "1.00000000000000000000000000001", 1),
    ("-1.00000000000000000000000000001", [], "1", "-1.00000000000000000000000000001", 1),
    ("1", [], "1", "1", 0),
    ("-1", [], "1", "-1", 0),
    ("1e-4096", ["1e4096", "1e-4096", "-1e4096"], "0", "0", 0),
])
def test_exact_residual_and_inclusive_tolerance(tmp_path, gap, amounts, tolerance, residual, code):
    from decimal import Decimal
    from itertools import permutations

    for order in set(permutations(amounts)):
        data = {"canonical": {"value": 0}, "alternate": {"value": gap},
                "rows": [row(a) for a in order], "tolerance": tolerance}
        result = run(tmp_path, data)
        assert result.returncode == code, result.stdout + result.stderr
        lines = result.stdout.splitlines()
        assert Decimal(lines[2].split(" = ")[1].split(" (")[0]) == Decimal(residual)


def test_exact_literal_json_decimals_and_override(tmp_path):
    result = run(tmp_path,
                 '{"canonical":{"value":1.00000000000000000000000000001},'
                 '"alternate":{"value":2},"rows":[],"tolerance":1}',
                 "--tolerance", "0.99999999999999999999999999998")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "residual   = 0.99999999999999999999999999999" in result.stdout


@pytest.mark.parametrize("value", ["1e4097", "1e-4097", "0e4097", "9" * 4097, "12e4096"])
@pytest.mark.parametrize("target", ["side", "row", "open", "tolerance", "override"])
def test_unsupported_decimal_domain_has_no_balance_output(tmp_path, value, target):
    data = report(row(100))
    args = []
    if target == "side":
        data["alternate"]["value"] = value
    elif target in ("row", "open"):
        data["rows"].append(row(value, open=target == "open"))
    elif target == "tolerance":
        data["tolerance"] = value
        args = ["--tolerance", "0"]
    else:
        args = ["--tolerance", value]
    result = run(tmp_path, data, *args)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "supported decimal" in result.stderr
    assert "Traceback" not in result.stderr


def test_unrepresentable_literal_json_exponent_exits_two(tmp_path):
    result = run(tmp_path,
                 '{"canonical":{"value":0},"alternate":{"value":1e999999999999999999999999},'
                 '"rows":[]}')
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
