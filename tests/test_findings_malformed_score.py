"""Malformed findings must return a structured validation failure, not crash."""

import sys
import unittest
from pathlib import Path

from test_review_agent_harness import findings_document

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/review-agent-harness/scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    from validate_findings import validate_document
finally:
    sys.path.pop(0)


class FindingsMalformedScoreTests(unittest.TestCase):
    def assert_validation_error(self, document, message):
        result = validate_document(document)
        self.assertEqual(result["status"], "fail")
        self.assertTrue(any(message in error for error in result["errors"]), result)
        self.assertEqual(result["summary"]["dimension_count"], 5)
        self.assertEqual(result["summary"]["check_count"], 15)

    def test_unknown_dimension_is_reported_before_score_aggregation(self):
        document = findings_document()
        document["dimensions"][0]["id"] = "unknown-dimension"
        self.assert_validation_error(document, "dimensions[0].id is not a supported dimension")

    def test_non_string_check_enums_are_reported_before_score_aggregation(self):
        for field in ("evidence_state", "status"):
            for value in ([], {}):
                with self.subTest(field=field, value=value):
                    document = findings_document()
                    document["checks"][0][field] = value
                    self.assert_validation_error(
                        document, f"checks[0].{field} must be a non-empty string"
                    )

    def test_non_string_finding_references_are_reported_before_deduplication(self):
        for value in ([], {}):
            with self.subTest(value=value):
                document = findings_document()
                document["checks"][0]["finding_refs"] = [value]
                self.assert_validation_error(
                    document, "checks[0].finding_refs must contain non-empty strings"
                )

    def test_non_string_priority_items_are_reported_before_deduplication(self):
        for value in ([], {}):
            with self.subTest(value=value):
                document = findings_document()
                document["priority_moves"].append(value)
                self.assert_validation_error(
                    document, "priority_moves[1] must reference an existing finding id"
                )

    def test_valid_fixture_and_duplicate_string_checks_still_work(self):
        document = findings_document()
        self.assertEqual(validate_document(document)["status"], "pass")
        finding_id = document["findings"][0]["id"]
        document["priority_moves"].append(finding_id)
        document["checks"][0]["finding_refs"] = [finding_id, finding_id]
        result = validate_document(document)
        self.assertEqual(result["status"], "fail")
        self.assertIn("priority_moves must not contain duplicates", result["errors"])
        self.assertIn("checks[0].finding_refs must not contain duplicates", result["errors"])


if __name__ == "__main__":
    unittest.main()
