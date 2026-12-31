"""Validate runtime-mirror exposure using synthetic sources only."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).parents[1] / "skills" / "skill-ecosystem-doctor" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ecosystem_exposure as exposure
import ecosystem_reconcile as reconcile


class RuntimeMirrorExposureTests(unittest.TestCase):
    def classify(self, policy=None, **overrides):
        source = Path("/synthetic/registry/skills/mirror/SKILL.md")
        return exposure.classify_exposure(
            policy or {"default_scope": "review"},
            {"mirror": source},
            text_overrides={source: "---\nname: mirror\ndescription: Mirror\n---\n"},
            **{
                "project_names": set(),
                "profile_names": set(),
                "managed_names": set(),
                "runtime_mirror_names": {"mirror"},
                **overrides,
            },
        )

    def test_mirror_cannot_have_another_exposure(self):
        for policy, overrides in (
            ({"global_allowlist": ["mirror"]}, {}),
            ({"cold_storage": ["mirror"]}, {}),
            ({}, {"project_names": {"mirror"}}),
            ({}, {"profile_names": {"mirror"}}),
            ({}, {"managed_names": {"mirror"}}),
        ):
            with self.subTest(policy=policy, overrides=overrides):
                with self.assertRaisesRegex(exposure.ExposureError, "runtime mirror Skills overlap"):
                    self.classify(policy, **overrides)

    def test_unknown_mirror_reports_policy_error(self):
        with self.assertRaisesRegex(exposure.ExposureError, "unknown Skills.*missing"):
            self.classify(runtime_mirror_names={"missing"})

    def test_mirror_remains_budgeted_without_automatic_global_exposure(self):
        for scope in ("global", "review"):
            with self.subTest(scope=scope):
                result = self.classify({"default_scope": scope})
                self.assertEqual(result.global_names, set())
                self.assertEqual(result.hidden_names, set())
                self.assertEqual(result.global_skill_count, 1)
                self.assertEqual(result.global_description_chars, 6)

    def plan(self, allowlist):
        root = Path("/synthetic")
        registry = root / "registry"
        skills = registry / "skills"
        mirror_dir = root / "authoritative"
        skill_file = skills / "mirror" / "SKILL.md"
        mirror_file = mirror_dir / "mirror" / "SKILL.md"
        state = registry / "state" / "registry"
        text = "---\nname: mirror\ndescription: Mirror\n---\n"
        files = {
            skill_file: text,
            mirror_file: text,
            state / "rules.json": '{"rules": []}',
            state / "projections.json": '{"projections": []}',
        }
        policy = {
            "default_scope": "review",
            "global_allowlist": allowlist,
            "projection_runtimes": ["codex", "claude", "gemini"],
            "runtime_mirrors": {
                "authoritative_root": str(mirror_dir),
                "claude_only": ["mirror"],
            },
            "trigger_boundary": {"clause": " Use only on request."},
        }
        homes = {name: root / name for name in ("codex", "claude", "gemini")}
        with (
            patch.object(Path, "glob", lambda path, pattern: [skill_file] if path == skills else []),
            patch.object(Path, "rglob", lambda path, pattern: [f for f in files if f.parent == path]),
            patch.object(Path, "is_file", lambda path: path in files),
            patch.object(Path, "exists", lambda path: path in files),
            patch.object(Path, "is_symlink", lambda path: False),
            patch.object(Path, "read_text", lambda path, **kwargs: files[path]),
            patch.object(Path, "read_bytes", lambda path: files[path].encode("utf-8")),
        ):
            return reconcile.build_plan(
                registry, policy, runtime_homes=homes, codex_config_home=root / "config"
            )[0]

    def test_conflicting_global_allowlist_cannot_project_claude_only_mirror(self):
        with self.assertRaisesRegex(exposure.ExposureError, "runtime mirror Skills overlap"):
            self.plan(["mirror"])

    def test_valid_mirror_has_no_automatic_global_creations(self):
        plan = self.plan([])
        self.assertEqual(plan.global_links_to_create, ())
        self.assertEqual(plan.managed_global_skill_count, 1)


if __name__ == "__main__":
    unittest.main()
