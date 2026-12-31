import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills"
                      / "skill-ecosystem-doctor" / "scripts"))
from ecosystem_governance import read_governance


class GovernanceRootRoleTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.registry = self.root / "registry"
        self.runtime = self.root / "runtime" / "skills"
        self.policy = self.root / "policy.json"

    def load(self, projections, inventory=None):
        data = {
            "schema_version": 1,
            "source_policy": {
                "local_only_canonical_registry": str(self.registry),
                "projection_roots": projections,
                "inventory_roots": inventory or [],
            },
        }
        self.policy.write_text(json.dumps(data), encoding="utf-8")
        return read_governance(self.policy)

    def test_canonical_skills_directory_cannot_also_be_projection(self):
        skill_root = self.registry / "skills"
        with patch.dict(os.environ, {"SPELLBOOK_TEST_ROOT": str(self.root)}):
            for duplicate in (
                str(skill_root), str(skill_root) + "/./",
                "$SPELLBOOK_TEST_ROOT/registry/skills",
            ):
                for roots in ([duplicate], [str(self.runtime), duplicate]):
                    with self.subTest(roots=roots):
                        with self.assertRaisesRegex(
                            ValueError, "canonical registry Skills path cannot also be a projection root"
                        ):
                            self.load(roots)

    def test_separate_projection_and_empty_projection_list_remain_valid(self):
        for roots in ([], [str(self.runtime)]):
            with self.subTest(roots=roots):
                self.assertEqual(
                    self.load(roots)["source_policy"]["projection_roots"], roots
                )
        self.assertFalse(self.registry.exists())
        self.assertFalse(self.runtime.exists())

    def test_existing_duplicate_projection_guard_remains(self):
        with self.assertRaisesRegex(ValueError, "duplicate projection root"):
            self.load([str(self.runtime), str(self.runtime) + "/."])

    def test_existing_duplicate_inventory_guard_remains(self):
        duplicate = {
            "path": str(self.registry / "skills"),
            "kind": "canonical_source",
            "owner": "synthetic-owner",
        }
        with self.assertRaisesRegex(ValueError, "duplicate Skill root"):
            self.load([str(self.runtime)], [duplicate])


if __name__ == "__main__":
    unittest.main()
