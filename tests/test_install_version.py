import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Spellbook Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Spellbook Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def git(*args, cwd):
    env = os.environ.copy()
    env.update(GIT_ENV)
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()


class InstallVersionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.remote = self.tmp / "remote"
        self.remote.mkdir()
        git("init", "--quiet", "-b", "main", cwd=self.remote)
        self.commits = {}
        for tag in ["v0.1.0", "v0.2.0", "v0.3.0-rc1", "v0.10.0"]:
            self.commit_and_tag(tag)
        (self.remote / "after.txt").write_text("unreleased\n", encoding="utf-8")
        git("add", "after.txt", cwd=self.remote)
        git("commit", "--quiet", "-m", "unreleased work", cwd=self.remote)
        self.main_head = git("rev-parse", "HEAD", cwd=self.remote)

    def tearDown(self):
        self._tmp.cleanup()

    def commit_and_tag(self, tag):
        (self.remote / "version.txt").write_text(tag + "\n", encoding="utf-8")
        git("add", "version.txt", cwd=self.remote)
        git("commit", "--quiet", "-m", f"release {tag}", cwd=self.remote)
        git("tag", tag, cwd=self.remote)
        self.commits[tag] = git("rev-parse", "HEAD", cwd=self.remote)

    def run_installer(self, script, version=None):
        env = os.environ.copy()
        env.update(GIT_ENV)
        env["HOME"] = str(self.home)
        env["SPELLBOOK_REPO_URL"] = str(self.remote)
        env.pop("CODEX_SKILLS_DIR", None)
        env.pop("CODEX_HOME", None)
        env.pop("SPELLBOOK_VERSION", None)
        if version is not None:
            env["SPELLBOOK_VERSION"] = version
        return subprocess.run(
            ["bash", "-c", f"source ./install.sh; {script}"],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )

    @property
    def checkout(self):
        return self.home / ".spellbook"

    def head(self):
        return git("rev-parse", "HEAD", cwd=self.checkout)

    def test_piped_quick_start_installs_from_the_requested_release(self):
        (self.remote / "agents").mkdir()
        (self.remote / "agents" / "demo.md").write_text("demo agent\n", encoding="utf-8")
        git("add", "agents", cwd=self.remote)
        self.commit_and_tag("v0.11.0")
        self.commit_and_tag("v0.12.0")

        # Both READMEs deliver install.sh on stdin. Use a local pipe and Git
        # remote so this exercises the same Bash entry point without a network.
        result = self.run_installer("cat ./install.sh | bash -s -- --version v0.11.0 --target all")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Installation complete!", result.stdout)
        self.assertEqual(self.head(), self.commits["v0.11.0"])
        agent = self.home / ".claude" / "agents" / "demo.md"
        self.assertTrue(agent.is_symlink())
        self.assertEqual(agent.read_text(encoding="utf-8"), "demo agent\n")
        self.assertTrue((self.home / ".agents" / "skills").is_dir())

    def test_entry_point_modes_preserve_help_errors_and_sourcing(self):
        for command in ("bash ./install.sh --help", "cat ./install.sh | bash -s -- --help"):
            with self.subTest(command=command):
                result = self.run_installer(command)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Usage:", result.stdout)
        invalid = self.run_installer("cat ./install.sh | bash -s -- --not-an-option")
        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("Unknown option", invalid.stdout + invalid.stderr)

        sourced = self.run_installer("declare -F main")
        self.assertEqual(sourced.returncode, 0, sourced.stdout + sourced.stderr)
        self.assertEqual(sourced.stdout, "main\n")
        self.assertFalse(self.checkout.exists())

    def test_fresh_install_pins_requested_tag(self):
        result = self.run_installer("validate_version; setup_repo", version="v0.1.0")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.head(), self.commits["v0.1.0"])

    def test_latest_picks_highest_stable_tag(self):
        result = self.run_installer("validate_version; setup_repo", version="latest")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Latest release: v0.10.0", result.stdout)
        self.assertEqual(self.head(), self.commits["v0.10.0"])

    def test_default_follows_main(self):
        result = self.run_installer("validate_version; setup_repo")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.head(), self.main_head)
        self.assertEqual(git("symbolic-ref", "--short", "HEAD", cwd=self.checkout), "main")

    def test_existing_checkout_moves_to_tag_and_back_to_main(self):
        first = self.run_installer("setup_repo")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

        self.commit_and_tag("v0.11.0")
        pinned = self.run_installer("setup_repo", version="v0.11.0")
        self.assertEqual(pinned.returncode, 0, pinned.stdout + pinned.stderr)
        self.assertEqual(self.head(), self.commits["v0.11.0"])

        back = self.run_installer("setup_repo", version="main")
        self.assertEqual(back.returncode, 0, back.stdout + back.stderr)
        self.assertEqual(git("symbolic-ref", "--short", "HEAD", cwd=self.checkout), "main")
        self.assertEqual(self.head(), self.commits["v0.11.0"])

    def test_pinned_fresh_install_can_return_to_main(self):
        pinned = self.run_installer("setup_repo", version="v0.2.0")
        self.assertEqual(pinned.returncode, 0, pinned.stdout + pinned.stderr)

        back = self.run_installer("setup_repo")

        self.assertEqual(back.returncode, 0, back.stdout + back.stderr)
        self.assertIn("Switching from a pinned release back to main", back.stdout)
        self.assertEqual(git("symbolic-ref", "--short", "HEAD", cwd=self.checkout), "main")
        self.assertEqual(self.head(), self.main_head)

    def test_missing_tag_on_existing_checkout_fails(self):
        first = self.run_installer("setup_repo")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

        result = self.run_installer("setup_repo", version="v9.9.9")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Release v9.9.9 not found", result.stdout + result.stderr)
        self.assertEqual(self.head(), self.main_head)

    def test_rejects_values_that_are_not_release_tags(self):
        for value in ["v1.2", "1.2.3", "v0.3.0-rc1", "--upload-pack=touch", "main; rm"]:
            with self.subTest(value=value):
                result = self.run_installer("validate_version", version=value)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Invalid version", result.stdout + result.stderr)

    def test_unknown_selected_skill_fails_without_reporting_completion(self):
        result = self.run_installer("main --target codex --skills codebase-audti")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("codebase-audti", result.stdout + result.stderr)
        self.assertNotIn("Installation complete!", result.stdout)

    def test_mixed_unknown_selection_does_not_install_partial_request(self):
        skills = self.remote / "skills"
        (skills / "demo").mkdir(parents=True)
        (skills / "demo" / "SKILL.md").write_text("---\nname: demo\n---\n")
        (skills / "legacy.SKILL.md").write_text("---\nname: legacy\n---\n")
        scripts = self.remote / "scripts"
        scripts.mkdir()
        for helper in ("skill_frontmatter.py", "runtime_compatibility.py"):
            (scripts / helper).write_bytes((ROOT / "scripts" / helper).read_bytes())
        git("add", "skills", "scripts", cwd=self.remote)
        git("commit", "--quiet", "-m", "test skills", cwd=self.remote)

        result = self.run_installer("main --target all --skills 'demo, legacy, missing'")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("missing", result.stdout + result.stderr)
        self.assertNotIn("Installation complete!", result.stdout)
        for target in (".claude", ".agents"):
            for name in ("demo", "legacy"):
                self.assertFalse((self.home / target / "skills" / name).exists())

        valid = self.run_installer("main --target all --skills 'demo, legacy'")
        self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
        for target in (".claude", ".agents"):
            for name in ("demo", "legacy"):
                installed = self.home / target / "skills" / name / "SKILL.md"
                self.assertEqual(installed.read_text(), f"---\nname: {name}\n---\n")

    def test_version_flag_is_parsed_with_other_options(self):
        result = self.run_installer(
            'parse_args --version v0.2.0 --target all --list; '
            'printf "%s|%s|%s" "$SPELLBOOK_VERSION" "$TARGET" "${PARSED_ARGS[*]}"'
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "v0.2.0|all|--list")


if __name__ == "__main__":
    unittest.main()
