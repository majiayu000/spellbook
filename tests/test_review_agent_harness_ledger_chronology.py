import copy
import sys
import unittest
from pathlib import Path

from test_review_agent_harness import findings_document, reference

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills"
                      / "review-agent-harness" / "scripts"))
from update_ledger import update_ledger


class LedgerChronologyTests(unittest.TestCase):
    def setUp(self):
        self.present = findings_document()
        self.absent = findings_document(include_finding=False)
        self.ledger, _ = self.update(self.present, None, "2026-08-10")
        self.ledger, _ = self.update(self.present, self.ledger, "2026-08-12")
        finding = self.present["findings"][0]
        self.confirmations = {
            finding["id"]: {
                "verifier": finding["verifier"],
                "evidence_ref": reference("command", "targeted-test-final-state"),
            }
        }

    def update(self, findings, previous, day, confirmations=None):
        return update_ledger(
            findings, previous, run_date=day,
            resolution_confirmations=confirmations or {}, evidence_documents=[],
        )

    def assert_rejected_unchanged(self, previous, message):
        before = copy.deepcopy(previous)
        with self.assertRaisesRegex(ValueError, message):
            self.update(self.present, previous, "2026-08-15")
        self.assertEqual(previous, before)

    def test_existing_first_seen_cannot_follow_last_seen(self):
        self.ledger["findings"][0]["first_seen"] = "2026-08-13"
        self.assert_rejected_unchanged(self.ledger, "last_seen must not precede first_seen")

    def test_existing_resolution_date_must_be_within_finding_lifetime(self):
        resolved, _ = self.update(
            self.absent, self.ledger, "2026-08-13", self.confirmations,
        )
        for day in ("2026-08-09", "2026-08-14"):
            with self.subTest(day=day):
                previous = copy.deepcopy(resolved)
                previous["findings"][0]["resolution_confirmation"]["date"] = day
                self.assert_rejected_unchanged(previous, "resolution date must be between first_seen and last_seen")

    def test_existing_runs_cannot_go_backwards(self):
        self.ledger["runs"].reverse()
        self.assert_rejected_unchanged(self.ledger, "date must not precede previous run")

    def test_same_day_resolution_and_regression_remain_valid(self):
        resolved, summary = self.update(
            self.absent, self.ledger, "2026-08-12", self.confirmations,
        )
        self.assertEqual(summary["resolved"], 1)
        reopened, summary = self.update(self.present, resolved, "2026-08-12")
        self.assertEqual(summary["regression"], 1)
        row = reopened["findings"][0]
        self.assertEqual(row["first_seen"], "2026-08-10")
        self.assertEqual(row["last_seen"], "2026-08-12")
        self.assertEqual(row["status"], "open")


if __name__ == "__main__":
    unittest.main()
