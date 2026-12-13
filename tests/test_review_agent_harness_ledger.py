import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from test_review_agent_harness import (
    bind_findings_to_evidence,
    boundary_args,
    findings_document,
    reference,
    run_script,
)


class LedgerDateTests(unittest.TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        self.target = root / "fixture-project"
        self.target.mkdir()
        self.ledger = self.target / ".agent-harness-review" / "ledger.json"
        collected = run_script(
            "collect_evidence.py", "--target", str(self.target), "--mode", "static",
            *boundary_args(output_mode="durable"),
        )
        evidence = json.loads(collected.stdout)
        self.present = root / "present.json"
        self.absent = root / "absent.json"
        for path, included in ((self.present, True), (self.absent, False)):
            document = findings_document(include_finding=included)
            bound = bind_findings_to_evidence(document, evidence)
            path.write_text(json.dumps(bound), encoding="utf-8")

        finding = findings_document()["findings"][0]
        confirmations = root / "confirmations.json"
        confirmations.write_text(json.dumps({
            "schema_version": 1,
            "kind": "agent-harness-resolution-confirmations",
            "confirmations": [{
                "id": finding["id"],
                "verifier": finding["verifier"],
                "evidence_ref": reference("command", "targeted-test-final-state"),
            }],
        }), encoding="utf-8")
        self.confirm = ("--resolution-confirmations", str(confirmations))
        self.update("2026-08-10", self.present)

    def update(
        self, day: str, path: Path, *extra: str, expect: int = 0,
    ) -> subprocess.CompletedProcess[str]:
        return run_script(
            "update_ledger.py", "--target", str(self.target), "--ledger", str(self.ledger),
            "--date", day, "--findings", str(path), "--json", *extra, expect=expect,
        )

    def assert_backdate_rejected(self, day: str, path: Path, *extra: str) -> None:
        before = self.ledger.read_bytes()
        failed = self.update(day, path, *extra, expect=1)
        self.assertIn("run_date must not precede", failed.stderr)
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_last_seen_cannot_precede_first_seen(self) -> None:
        self.assert_backdate_rejected("2026-08-09", self.present)

    def test_confirmation_cannot_precede_discovery(self) -> None:
        self.assert_backdate_rejected("2026-08-09", self.absent, *self.confirm)

    def test_a_review_before_resolution_is_not_a_regression(self) -> None:
        resolved = self.update("2026-08-11", self.absent, *self.confirm)
        self.assertEqual(json.loads(resolved.stdout)["summary"]["resolved"], 1)
        self.assert_backdate_rejected("2026-08-10", self.present)

        same_day = self.update("2026-08-11", self.present)
        self.assertEqual(json.loads(same_day.stdout)["summary"]["regression"], 1)
        self.assertEqual(len(json.loads(self.ledger.read_bytes())["runs"]), 3)


if __name__ == "__main__":
    unittest.main()
