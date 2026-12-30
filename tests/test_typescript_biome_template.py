import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


TEMPLATE = (
    Path(__file__).resolve().parents[1]
    / "skills/typescript-project/templates/project/biome.json"
)
BIOME = shutil.which("biome")


@unittest.skipUnless(BIOME, "Biome v2 CLI required")
class TypeScriptBiomeTemplateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        shutil.copyfile(TEMPLATE, self.project / "biome.json")

    def write(self, path, text):
        target = self.project / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def check(self, *args):
        return subprocess.run(
            [BIOME, "check", *args],
            cwd=self.project,
            capture_output=True,
            text=True,
            timeout=20,
        )

    def test_clean_source_passes_with_invalid_generated_files(self):
        self.write("src/value.ts", "export const value = 1;\n")
        ignored = [
            "node_modules/pkg/index.ts",
            "dist/bundle.ts",
            "coverage/report.ts",
            "nested/dist/bundle.ts",
            "nested/coverage/report.ts",
        ]
        for path in ignored:
            self.write(path, "const = ;\n")

        result = self.check(".")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.check("--write", ".").returncode, 0)
        for path in ignored:
            self.assertEqual(
                (self.project / path).read_text(encoding="utf-8"),
                "const = ;\n",
            )

    def test_check_reports_and_fixes_import_order(self):
        self.write("src/symbols.ts", "export const apple = 1;\nexport const zebra = 2;\n")
        source = self.write(
            "src/value.ts",
            'import { zebra, apple } from "./symbols";\n\nexport const values = [zebra, apple];\n',
        )

        result = self.check(".")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("organizeImports", result.stdout + result.stderr)
        result = self.check("--write", ".")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            source.read_text(encoding="utf-8"),
            'import { apple, zebra } from "./symbols";\n\nexport const values = [zebra, apple];\n',
        )
        result = self.check(".")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_check_reports_formatting_in_non_generated_source(self):
        self.write("src/value.ts", "export const value={one:1};\n")
        result = self.check(".")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Formatter would have printed", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
