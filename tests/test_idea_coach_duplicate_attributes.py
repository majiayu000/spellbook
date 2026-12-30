"""Exercise duplicate HTML attributes without rendering or external I/O."""

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
VERIFIERS = (
    ROOT / "skills/idea-to-product/scripts/verify_prototype.py",
    ROOT / "plugins/idea-coach/skills/idea-to-product/scripts/verify_prototype.py",
)


def load_verifier(path):
    spec = importlib.util.spec_from_file_location("verify_prototype", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def valid_html(extra):
    return """<!doctype html>
<html><head><style>
@media (prefers-color-scheme: dark) { body { color: white; } }
@media (max-width: 640px) { body { width: auto; } }
</style></head><body><button data-action="next">Next</button>""" + extra + """<script>
document.addEventListener('click', () => {});
function showStep() {}
showStep(1);
</script></body></html>"""


class DuplicateAttributeTests(unittest.TestCase):
    def verify(self, verifier, extra):
        text = valid_html(extra)
        with (
            patch.object(Path, "is_file", return_value=True),
            patch.object(Path, "stat", return_value=SimpleNamespace(st_size=len(text.encode("utf-8")))),
            patch.object(Path, "read_text", return_value=text),
        ):
            return verifier.verify(Path("/synthetic/prototype.html"))

    def test_duplicate_attributes_are_rejected_case_insensitively(self):
        for path in VERIFIERS:
            verifier = load_verifier(path)
            for extra, name in (
                ('<div id="first" id="second"></div>', "id"),
                ('<button DATA-ACTION="first" data-action="next">next</button>', "data-action"),
                ('<img src="#first" SRC="#second">', "src"),
            ):
                with self.subTest(verifier=path, attr=name):
                    errors = self.verify(verifier, extra)
                    self.assertIn(f"duplicate HTML attribute: {name}", errors)

    def test_first_attribute_remains_subject_to_validation(self):
        for path in VERIFIERS:
            with self.subTest(verifier=path):
                verifier = load_verifier(path)
                errors = self.verify(verifier, '<img SRC="fixture.png" src="#embedded">')
                self.assertIn("duplicate HTML attribute: src", errors)
                self.assertIn("non-embedded src target is forbidden: fixture.png", errors)

    def test_distinct_attributes_still_pass(self):
        for path in VERIFIERS:
            with self.subTest(verifier=path):
                self.assertEqual(
                    self.verify(load_verifier(path), '<img src="#asset" alt="Illustration" id="image">'),
                    [],
                )


if __name__ == "__main__":
    unittest.main()
