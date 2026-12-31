"""Exercise the pure runtime-list policy parser without planning or applying links."""

import json
from pathlib import Path
import sys
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/skill-ecosystem-doctor/scripts"
sys.path.insert(0, str(SCRIPTS))
from ecosystem_runtimes import RuntimePolicyError, projection_runtimes


class ProjectionRuntimePresenceTests(unittest.TestCase):
    def test_omitted_runtime_list_preserves_legacy_defaults(self):
        self.assertEqual(projection_runtimes({}), ("codex", "claude"))

    def test_explicit_null_is_not_an_omitted_runtime_list(self):
        policy = json.loads('{"projection_runtimes": null}')
        with self.assertRaisesRegex(RuntimePolicyError, "projection_runtimes must be an array"):
            projection_runtimes(policy)

    def test_explicit_empty_runtime_list_disables_projection(self):
        self.assertEqual(projection_runtimes({"projection_runtimes": []}), ())

    def test_explicit_list_uses_canonical_order(self):
        policy = {"projection_runtimes": ["cursor", "claude", "gemini"]}
        self.assertEqual(projection_runtimes(policy), ("claude", "gemini", "cursor"))

    def test_other_invalid_values_are_still_rejected(self):
        for value in (False, 0, "", "claude", {}, [None], [""], ["unknown"],
                      ["codex", "codex"]):
            with self.subTest(value=value), self.assertRaises(RuntimePolicyError):
                projection_runtimes({"projection_runtimes": value})


if __name__ == "__main__":
    unittest.main()
