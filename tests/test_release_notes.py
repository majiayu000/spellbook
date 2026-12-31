import importlib.util
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("release_notes", ROOT / "scripts" / "release_notes.py")
release_notes = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release_notes)


CHANGELOG = """# Changelog

## [Unreleased]

Nothing yet.

## [0.2.0] - 2026-12-07

Second release.

### Added

- New thing.

## [0.1.0] - 2026-09-27

First release.
"""


class ReleaseNotesTests(unittest.TestCase):
    def make_repo(self, changelog=CHANGELOG, pinned="v0.2.0"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "docs").mkdir()
        (root / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
        install = (
            "curl -fsSL https://raw.githubusercontent.com/majiayu000/spellbook/"
            f"{pinned}/install.sh | bash -s -- --version {pinned} --target all\n"
        )
        for name in release_notes.PINNED_DOCS:
            (root / name).write_text(install, encoding="utf-8")
        return root

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = release_notes.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_prints_only_the_requested_section(self):
        root = self.make_repo()

        code, out, err = self.run_main("v0.2.0", "--root", str(root))

        self.assertEqual(code, 0, err)
        self.assertEqual(out, "Second release.\n\n### Added\n\n- New thing.\n")

    def test_indented_release_example_keeps_its_markdown_format(self):
        body = "    spellbook search rust\n    spellbook search 'release notes'  \n"
        changelog = "## [0.2.0] - 2026-12-07\n \t\n" + body + "\t \n"
        self.assertEqual(release_notes.changelog_section(changelog, "0.2.0"), body)

    def test_whitespace_only_release_section_remains_empty(self):
        text = "## [0.2.0] - 2026-12-07\n \t\n\t \n"
        with self.assertRaisesRegex(release_notes.ReleaseError, "section for 0.2.0 is empty"):
            release_notes.changelog_section(text, "0.2.0")

    def test_last_section_runs_to_end_of_file(self):
        root = self.make_repo()

        code, out, err = self.run_main("v0.1.0", "--root", str(root))

        self.assertEqual(code, 0, err)
        self.assertEqual(out, "First release.\n")

    def test_commented_release_template_is_not_a_release(self):
        for opening in ("<!--", "   <!-- hidden template"):
            for ending in ("-->", ""):
                with self.subTest(opening=opening, ending=ending):
                    text = f"## [Unreleased]\n{opening}\n## [0.2.0] - 2026-12-07\nDraft.\n{ending}\n"
                    with self.assertRaisesRegex(release_notes.ReleaseError, r"no ## \[0.2.0\] section"):
                        release_notes.changelog_section(text, "0.2.0")

    def test_commented_headings_and_fences_do_not_hide_the_real_release(self):
        template = "<!--\n## [0.2.0] - 2026-12-06\n```\n-->\n"
        body = "Approved notes.\n<!--\n## [0.1.0] - 2026-12-05\n-->\nMigration notes.\n"
        log = template + "## [0.2.0] - 2026-12-07\n" + body + "## [0.1.0] - 2026-09-27\nOld.\n"
        self.assertEqual(release_notes.changelog_section(log, "0.2.0"), body)

    def test_fenced_comment_opener_and_closed_single_line_comment(self):
        text = "```html\n<!--\n```\n<!-- template marker -->\n## [0.2.0] - 2026-12-07\nReal.\n"
        self.assertEqual(release_notes.changelog_section(text, "0.2.0"), "Real.\n")

    def test_example_heading_cannot_stand_in_for_a_release(self):
        for marker in ("```", "~~~"):
            with self.subTest(marker=marker):
                text = (
                    "## [Unreleased]\n\nExample of a release section:\n\n"
                    f"{marker}markdown\n## [0.2.0] - 2026-12-07\nExample only.\n{marker}\n"
                )
                root = self.make_repo(changelog=text)
                code, out, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))
                self.assertEqual(code, 1)
                self.assertEqual(out, "")
                self.assertIn("no ## [0.2.0] section", err)

    def test_literal_headings_and_following_notes_survive_until_real_section(self):
        body = (
            "Example changelog:\n\n  ````markdown\n"
            "```\n~~~~\n```` with text\n## [0.1.0] - 2026-09-27\n"
            "Example only.\n  `````\t\n\nActual migration notes.\n"
        )
        root = self.make_repo(changelog=(
            "## [0.2.0] - 2026-12-07\n" + body + "\n## [0.1.0] - 2026-09-27\nOlder.\n"
        ))
        code, out, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))
        self.assertEqual(code, 0, err)
        self.assertEqual(out, body)

    def test_duplicate_requested_sections_cannot_publish_partial_notes(self):
        for between in ("", "## [0.1.0] - 2026-09-27\nOlder.\n"):
            for args in ((), ("--check-docs",)):
                with self.subTest(between=between, args=args):
                    root = self.make_repo(changelog=(
                        "## [0.2.0] - 2026-12-07\nNew filter.\n"
                        + between + "## [0.2.0] - 2026-12-07\nMigration required.\n"
                    ))
                    code, out, err = self.run_main("v0.2.0", *args, "--root", str(root))
                    self.assertEqual(code, 1)
                    self.assertEqual(out, "")
                    self.assertIn("duplicate ## [0.2.0] sections", err)

    def test_later_fenced_heading_does_not_make_requested_section_ambiguous(self):
        root = self.make_repo(changelog=(
            "## [0.2.0] - 2026-12-07\nNew filter.\n"
            "## [0.1.0] - 2026-09-27\nOlder example:\n"
            "```markdown\n## [0.2.0] - 2026-12-07\nExample only.\n```\n"
        ))
        code, out, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "New filter.\n")

    def test_missing_section_fails(self):
        root = self.make_repo()

        code, out, err = self.run_main("v0.3.0", "--root", str(root))

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("no ## [0.3.0] section", err)

    def test_heading_without_date_fails(self):
        root = self.make_repo(changelog=CHANGELOG.replace("## [0.2.0] - 2026-12-07", "## [0.2.0]"))

        code, _, err = self.run_main("v0.2.0", "--root", str(root))

        self.assertEqual(code, 1)
        self.assertIn("needs a date", err)

    def test_changelog_requires_a_real_calendar_date(self):
        for day in ("2025-02-29", "2026-04-31", "2026-13-01", "0000-01-01"):
            with self.subTest(day=day):
                with self.assertRaisesRegex(release_notes.ReleaseError, "invalid calendar date"):
                    release_notes.changelog_section(CHANGELOG.replace("2026-12-07", day), "0.2.0")
        text = CHANGELOG.replace("2026-12-07", "2024-02-29")
        self.assertTrue(release_notes.changelog_section(text, "0.2.0").startswith("Second release."))

    def test_rejects_non_release_tags(self):
        root = self.make_repo()
        for tag in ["0.2.0", "v0.2", "v0.2.0-rc1", "main"]:
            with self.subTest(tag=tag):
                code, _, err = self.run_main(tag, "--root", str(root))
                self.assertEqual(code, 1)
                self.assertIn("not a release tag", err)

    def test_check_docs_accepts_matching_pins(self):
        root = self.make_repo()

        code, _, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))

        self.assertEqual(code, 0, err)

    def test_check_docs_reports_stale_pins(self):
        root = self.make_repo(pinned="v0.1.0")

        code, out, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        for name in release_notes.PINNED_DOCS:
            self.assertIn(f"{name}: pins v0.1.0 instead of v0.2.0", err)

    def test_check_docs_rejects_suffixed_refs_alongside_a_matching_pin(self):
        cases = [
            ("--version v0.2.0-rc.1", "v0.2.0-rc.1"),
            ("--version v0.2.0+build.3", "v0.2.0+build.3"),
            ("https://raw.githubusercontent.com/majiayu000/spellbook/v0.2.0-rc.1/install.sh",
             "v0.2.0-rc.1"),
        ]
        for example, stale in cases:
            with self.subTest(example=example):
                root = self.make_repo()
                with (root / "README_CN.md").open("a", encoding="utf-8") as handle:
                    handle.write(f"\n{example}\n")
                code, out, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))
                self.assertEqual(code, 1)
                self.assertEqual(out, "")
                self.assertIn(f"README_CN.md: pins {stale} instead of v0.2.0", err)

    def test_check_docs_reads_quoted_version_arguments(self):
        for gap, quote in ((" ", "'"), (" ", '"'), ("\t", ""), ("   ", "")):
            with self.subTest(gap=gap, quote=quote):
                root = self.make_repo()
                readme = root / "README_CN.md"
                # A valid pin elsewhere must not hide an older installer argument.
                with readme.open("a", encoding="utf-8") as handle:
                    handle.write(f"\n./install.sh --version{gap}{quote}v0.1.0{quote} --target all\n")
                code, out, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))
                self.assertEqual(code, 1)
                self.assertEqual(out, "")
                self.assertIn("README_CN.md: pins v0.1.0 instead of v0.2.0", err)

                # A quoted current tag is also a valid pin without any unquoted example.
                readme.write_text(f"./install.sh --version{gap}{quote}v0.2.0{quote}\n", encoding="utf-8")
                code, _, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))
                self.assertEqual(code, 0, err)

    def test_check_docs_reports_missing_pins(self):
        root = self.make_repo()
        (root / "README_CN.md").write_text("no install command here\n", encoding="utf-8")

        code, _, err = self.run_main("v0.2.0", "--check-docs", "--root", str(root))

        self.assertEqual(code, 1)
        self.assertIn("README_CN.md: no pinned install command for v0.2.0", err)


if __name__ == "__main__":
    unittest.main()
