"""Editorial review evidence must not silently resolve conflicting JSON members."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import validate_skills as catalog
finally:
    sys.path.pop(0)


def entry(name):
    return catalog.SkillEntry(
        name, f"skills/{name}/SKILL.md", "directory",
        {"name": name, "description": "Fixture"},
    )


class ReviewIdentityTests(unittest.TestCase):
    def attach(self, text, entries):
        source = Mock(spec=Path)
        source.read_text.return_value = text
        with patch.object(catalog, "REVIEWS_FILE", source):
            return catalog.with_reviews(entries)

    def test_duplicate_review_json_members_are_rejected(self):
        cases = [
            '{"alpha":{"tier":"Recommended","note":"first"},'
            '"alpha":{"tier":"Experimental","note":"last"}}',
            '{"alpha":{"tier":"Recommended","tier":"Experimental","note":"fixture"}}',
            '{"alpha":{"tier":"Experimental","note":3,"note":"fixture"}}',
            '{"alpha":{"tier":"Experimental","note":"fixture","evidence":false,"evidence":[]}}',
            '{"alpha":{"tier":"Reference","note":"same","note":"same"}}',
            r'{"alpha":{"tier":"Reference","no\u0074e":"first","note":"last"}}',
        ]
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaisesRegex(ValueError, "skill_reviews.json contains duplicate member"):
                    self.attach(text, [entry("alpha")])

    def test_distinct_review_records_and_fields_remain_valid(self):
        originals = [entry("alpha"), entry("beta")]
        reviewed = self.attach(
            '{"alpha":{"tier":"Experimental","note":"first","evidence":[]},'
            '"beta":{"tier":"Reference","note":"second"}}',
            originals,
        )
        self.assertEqual([row.review for row in reviewed], [
            {"tier": "Experimental", "note": "first", "evidence": []},
            {"tier": "Reference", "note": "second"},
        ])
        self.assertEqual([row.review for row in originals], [None, None])
        self.assertEqual(self.attach("{}", originals), originals)

    def test_nonduplicate_review_still_requires_valid_evidence(self):
        with self.assertRaisesRegex(ValueError, "recommendations need a linked evidence report"):
            self.attach('{"alpha":{"tier":"Recommended","note":"fixture"}}', [entry("alpha")])
        with self.assertRaisesRegex(ValueError, "Reviews for unknown skills"):
            self.attach('{"other":{"tier":"Experimental","note":"fixture"}}', [entry("alpha")])


if __name__ == "__main__":
    unittest.main()
