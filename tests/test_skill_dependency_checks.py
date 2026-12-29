import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
DEPENDENCY_CHECKS_SCRIPT = ROOT / "scripts" / "skill_dependency_checks.py"


def load_dependency_checks():
    spec = importlib.util.spec_from_file_location(
        "skill_dependency_checks_test",
        DEPENDENCY_CHECKS_SCRIPT,
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dependency_checks = load_dependency_checks()


def format_error(message: str) -> str:
    return f"ERROR: {message}"


class SkillDependencyChecksTests(unittest.TestCase):
    def write_demo_skill(self, root: Path, script_text: str, requirements_text: str | None = None) -> Path:
        skill_dir = root / "skills" / "demo-skill"
        scripts_dir = skill_dir / "scripts"
        scripts_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\n"
            "name: demo-skill\n"
            "description: Use when testing script dependency validation.\n"
            "---\n\n"
            "# Demo Skill\n",
            encoding="utf-8",
        )
        (scripts_dir / "tool.py").write_text(script_text, encoding="utf-8")
        if requirements_text is not None:
            (skill_dir / "requirements.txt").write_text(requirements_text, encoding="utf-8")
        return skill_dir

    def validate_demo_skill(self, root: Path) -> list[str]:
        return dependency_checks.validate_script_dependencies(
            root=root,
            entry_path="skills/demo-skill/SKILL.md",
            entry_format="directory",
            error=format_error,
        )

    def test_missing_requirements_file_reports_third_party_imports(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(root, "import requests\nfrom PIL import Image\nfrom pilmoji import Pilmoji\n")

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("missing skills/demo-skill/requirements.txt", messages[0])
            self.assertIn("Pillow", messages[0])
            self.assertIn("pilmoji", messages[0])
            self.assertIn("requests", messages[0])

    def test_existing_requirements_file_must_declare_all_detected_packages(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(root, "import requests\nfrom PIL import Image\n", "requests>=2\n")

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("missing script package declaration(s): Pillow", messages[0])

    def test_declared_requirements_pass_and_local_script_imports_are_ignored(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(
                root,
                "from scripts.utils import parse_skill_md\nimport yaml\n",
                "PyYAML\n",
            )

            self.assertEqual(self.validate_demo_skill(root), [])

    def test_relative_imports_are_ignored(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(root, "from .requests import helper\nfrom . import utils\n")

            self.assertEqual(self.validate_demo_skill(root), [])

    def test_lxml_parser_usage_requires_lxml_declaration(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(
                root,
                "from bs4 import BeautifulSoup\nsoup = BeautifulSoup(requests.get(url).text, \"lxml\")\n",
                "beautifulsoup4\n",
            )

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("missing script package declaration(s): lxml", messages[0])

    def test_beautifulsoup_alias_lxml_parser_usage_requires_lxml_declaration(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(
                root,
                "from bs4 import BeautifulSoup as BS\nsoup = BS(html, \"lxml\")\n",
                "beautifulsoup4\n",
            )

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("missing script package declaration(s): lxml", messages[0])

    def test_lxml_parser_usage_passes_when_declared(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(
                root,
                "from bs4 import BeautifulSoup\nsoup = BeautifulSoup(html, 'lxml')\n",
                "beautifulsoup4\nlxml\n",
            )

            self.assertEqual(self.validate_demo_skill(root), [])

    def test_xml_parser_usage_requires_lxml_declaration(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(
                root,
                "from bs4 import BeautifulSoup\nsoup = BeautifulSoup(data, features='xml')\n",
                "beautifulsoup4\n",
            )

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("missing script package declaration(s): lxml", messages[0])

    def test_html5_parser_usage_requires_html5lib_declaration(self):
        for parser in ("html5lib", "html5"):
            with self.subTest(parser=parser), TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                self.write_demo_skill(
                    root,
                    f"from bs4 import BeautifulSoup\nsoup = BeautifulSoup(data, features={parser!r})\n",
                    "beautifulsoup4\n",
                )

                messages = self.validate_demo_skill(root)

                self.assertEqual(len(messages), 1)
                self.assertIn("missing script package declaration(s): html5lib", messages[0])

    def test_hash_pinned_continuations_satisfy_script_dependencies(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(
                root,
                "import requests\nimport yaml\n",
                "requests==2.32.3 \\\n"
                f"    --hash=sha256:{'a' * 64} \\\n"
                f"    --hash=sha256:{'b' * 64}\n"
                "# this comment ends in a backslash \\\n"
                "PyYAML==6.0.2\n",
            )
            self.assertEqual(self.validate_demo_skill(root), [])

    def test_continued_marker_does_not_satisfy_unconditional_import(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(root, "import requests\n", 'requests; \\\n    python_version < "3.0"\n')
            self.assertEqual(
                self.validate_demo_skill(root),
                [format_error("skills/demo-skill/requirements.txt is missing script package declaration(s): requests")],
            )

    def test_requirements_include_file_satisfies_dependency(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            skill_dir = self.write_demo_skill(root, "import requests\n", "-r common.txt\n")
            (skill_dir / "common.txt").write_text("requests\n", encoding="utf-8")

            self.assertEqual(self.validate_demo_skill(root), [])

    def test_literal_hash_in_include_name_is_not_an_inline_comment(self):
        for declared, decoy in (("requests", "PyYAML"), ("PyYAML", "requests")):
            with self.subTest(declared=declared), TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                skill_dir = self.write_demo_skill(root, "import requests\n", "-r base#pins.txt # note\n")
                (skill_dir / "base#pins.txt").write_text(declared + "\n", encoding="utf-8")
                (skill_dir / "base").write_text(decoy + "\n", encoding="utf-8")

                expected = [] if declared == "requests" else [
                    format_error("skills/demo-skill/requirements.txt is missing script package declaration(s): requests")
                ]
                self.assertEqual(self.validate_demo_skill(root), expected)

    def test_quoted_requirements_include_file_satisfies_dependency(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            skill_dir = self.write_demo_skill(root, "import requests\n", '-r "base deps.txt"\n')
            (skill_dir / "base deps.txt").write_text("requests\n", encoding="utf-8")

            self.assertEqual(self.validate_demo_skill(root), [])

    def test_directory_requirements_include_reports_validation_error(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            skill_dir = self.write_demo_skill(root, "import requests\n", "-r includes\n")
            (skill_dir / "includes").mkdir()

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("invalid requirements include", messages[0])
            self.assertIn("requirements include is not a file: includes", messages[0])

    def test_nested_requirements_include_is_bounded_by_skill_root(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            skill_dir = self.write_demo_skill(root, "import requests\n", "-r requirements/base.txt\n")
            requirements_dir = skill_dir / "requirements"
            requirements_dir.mkdir()
            (requirements_dir / "base.txt").write_text("-r ../common.txt\n", encoding="utf-8")
            (skill_dir / "common.txt").write_text("requests\n", encoding="utf-8")

            self.assertEqual(self.validate_demo_skill(root), [])

    def test_attached_requirements_include_forms_are_supported(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            skill_dir = self.write_demo_skill(root, "import requests\n", "--requirement=base.txt\n")
            (skill_dir / "base.txt").write_text("-rcommon.txt\n", encoding="utf-8")
            (skill_dir / "common.txt").write_text("requests\n", encoding="utf-8")

            self.assertEqual(self.validate_demo_skill(root), [])

    def test_editable_requirements_are_rejected(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(root, "import requests\n", "-e ./local-package\n")

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("invalid requirements include", messages[0])
            self.assertIn("editable requirements are not supported", messages[0])

    def test_bare_vcs_requirement_with_egg_satisfies_dependency(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(
                root,
                "import requests\n",
                "git+https://github.com/psf/requests.git#egg=requests\n",
            )

            self.assertEqual(self.validate_demo_skill(root), [])

    def test_bare_vcs_requirement_without_egg_reports_validation_error(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(root, "import requests\n", "git+https://github.com/psf/requests.git\n")

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("invalid requirements include", messages[0])
            self.assertIn("bare URL requirements must include #egg=<package>", messages[0])

    def test_marker_gated_requirement_does_not_satisfy_unconditional_import(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(root, "import requests\n", 'requests; python_version < "3.0"\n')

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("missing script package declaration(s): requests", messages[0])

    def test_computed_lxml_parser_usage_requires_lxml_declaration(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(
                root,
                "from bs4 import BeautifulSoup\nparser = 'lxml'\nsoup = BeautifulSoup(html, parser)\n",
                "beautifulsoup4\n",
            )

            messages = self.validate_demo_skill(root)

            self.assertEqual(len(messages), 1)
            self.assertIn("missing script package declaration(s): lxml", messages[0])

    def test_stdlib_only_scripts_do_not_require_requirements_file(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self.write_demo_skill(root, "import json\nfrom pathlib import Path\n")

            self.assertEqual(self.validate_demo_skill(root), [])


if __name__ == "__main__":
    unittest.main()
