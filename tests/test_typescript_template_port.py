"""Exercise the TypeScript starter's configuration without starting its app."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest


CONFIG = (
    Path(__file__).resolve().parents[1]
    / "skills/typescript-project/templates/project/src/lib/config.ts"
)


class TypeScriptTemplatePortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = shutil.which("node")
        if cls.node is None:
            raise unittest.SkipTest("Node 22.6+ required for TypeScript configuration")
        version = subprocess.check_output([cls.node, "--version"], env={}, text=True)
        if tuple(int(part) for part in version.strip().lstrip("v").split(".")[:2]) < (22, 6):
            raise unittest.SkipTest("Node 22.6+ required for TypeScript configuration")

    def run_config(self, port=None):
        env = {} if port is None else {"PORT": port}
        source = (
            f"import {{ config }} from {json.dumps(CONFIG.as_uri())};"
            "console.log(JSON.stringify({port: config.port}));"
        )
        return subprocess.run(
            [self.node, "--experimental-strip-types", "--input-type=module", "--eval", source],
            env=env,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )

    def test_missing_port_uses_default(self):
        run = self.run_config()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), {"port": 3000})

    def test_valid_ports_include_ephemeral_zero_and_upper_boundary(self):
        for raw, expected in (("0", 0), ("1", 1), (" 3000 ", 3000), ("65535", 65535)):
            with self.subTest(raw=raw):
                run = self.run_config(raw)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(json.loads(run.stdout), {"port": expected})

    def test_invalid_ports_fail_before_application_startup(self):
        for raw in ("", " ", "Infinity", "-Infinity", "1e999", "-1", "65536", "1.5", "garbage"):
            with self.subTest(raw=raw):
                run = self.run_config(raw)
                self.assertNotEqual(run.returncode, 0, run.stdout)
                self.assertIn("PORT", run.stderr)
                self.assertEqual(run.stdout, "")


if __name__ == "__main__":
    unittest.main()
