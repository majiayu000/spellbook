"""Exercise operating-contract quality signals using synthetic Markdown only."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from audit_skill_quality import (
        OPERATING_CONTRACT_FIELDS,
        missing_operating_contract_fields,
        operating_contract_section,
    )
finally:
    sys.path.pop(0)


class OperatingContractSectionTests(unittest.TestCase):
    fields = "\n".join(f"- {field} fixture" for field in OPERATING_CONTRACT_FIELDS)

    def test_contract_fields_in_child_headings_are_part_of_section(self):
        body = "## Operating Contract\n### Details\n" + self.fields
        self.assertEqual(missing_operating_contract_fields(body), [])

    def test_higher_heading_ends_section(self):
        body = "## Operating Contract\n# Separate chapter\n" + self.fields
        self.assertEqual(
            missing_operating_contract_fields(body), list(OPERATING_CONTRACT_FIELDS)
        )

    def test_fenced_example_does_not_establish_contract(self):
        for marker in ("```", "~~~", "````"):
            with self.subTest(marker=marker):
                body = f"{marker}markdown\n## Operating Contract\n{self.fields}\n{marker}\n"
                self.assertIsNone(operating_contract_section(body))

    def test_real_contract_after_fenced_example_is_used(self):
        body = (
            "```markdown\n## Operating Contract\n" + self.fields
            + "\n```\n## Operating Contract\n- Direct actions: fixture"
        )
        self.assertEqual(
            missing_operating_contract_fields(body), list(OPERATING_CONTRACT_FIELDS[1:])
        )

    def test_fields_inside_fenced_example_do_not_satisfy_contract(self):
        body = "## Operating Contract\n````markdown\n```\n" + self.fields + "\n````\n"
        self.assertEqual(
            missing_operating_contract_fields(body), list(OPERATING_CONTRACT_FIELDS)
        )

    def test_fenced_heading_does_not_end_real_contract(self):
        body = (
            "## Operating Contract\n~~~text\n## Other example heading\n~~~\n"
            + self.fields
        )
        self.assertEqual(missing_operating_contract_fields(body), [])

    def test_closing_hashes_and_indentation_in_atx_heading(self):
        body = "  ### Operating Contract ###\n" + self.fields + "\n### Next section\n"
        self.assertEqual(missing_operating_contract_fields(body), [])

    def test_existing_plain_and_sibling_heading_behavior(self):
        self.assertEqual(
            missing_operating_contract_fields("## Operating Contract\n" + self.fields),
            [],
        )
        self.assertEqual(
            missing_operating_contract_fields("## Operating Contract\n## Next\n" + self.fields),
            list(OPERATING_CONTRACT_FIELDS),
        )
        self.assertIsNone(operating_contract_section("## No contract\n" + self.fields))
        self.assertEqual(
            missing_operating_contract_fields("## Operating Contract\n##\n" + self.fields),
            list(OPERATING_CONTRACT_FIELDS),
        )


if __name__ == "__main__":
    unittest.main()
