"""Static dependency checks for the example deployment workflow."""

from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / "skills/devops-excellence/templates/github-actions.yaml"


class IntegrationGateTests(unittest.TestCase):
    def setUp(self):
        self.jobs = yaml.load(
            WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader
        )["jobs"]

    def direct_needs(self, job):
        needs = self.jobs[job].get("needs", [])
        return [needs] if isinstance(needs, str) else needs

    def prerequisites(self, job):
        seen = set()
        pending = list(self.direct_needs(job))
        while pending:
            dependency = pending.pop()
            if dependency not in seen:
                seen.add(dependency)
                pending.extend(self.direct_needs(dependency))
        self.assertNotIn(job, seen, f"dependency cycle involving {job}")
        return seen

    def test_integration_failure_blocks_image_build_and_deployments(self):
        for job in ("build", "deploy-staging", "deploy-production"):
            with self.subTest(job=job):
                self.assertIn("integration", self.prerequisites(job))

    def test_existing_validation_and_security_gates_remain(self):
        for job in ("build", "deploy-staging", "deploy-production"):
            with self.subTest(job=job):
                self.assertTrue(
                    {"validate", "security", "test"} <= self.prerequisites(job)
                )
        self.assertIn("test", self.prerequisites("integration"))
        for job in ("deploy-staging", "deploy-production"):
            self.assertIn("build", self.prerequisites(job))


if __name__ == "__main__":
    unittest.main()
