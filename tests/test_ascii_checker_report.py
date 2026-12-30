"""Exercise the backdrop checker's reporting with fake browser events only."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


CHECKER = (
    Path(__file__).resolve().parents[1] / "skills/ascii-backdrop/scripts/check.mjs"
)

FAKE_PLAYWRIGHT = '''
import { EventEmitter } from 'node:events';

export const chromium = {
  async launch() {
    return {
      async newPage(options) {
        const view = options.reducedMotion === 'reduce' ? 'reduced motion'
          : options.isMobile ? 'phone' : 'desktop';
        const p = new EventEmitter();
        p.goto = async () => {
          if (process.env.FIXTURE_VIEW !== view) return;
          if (process.env.FIXTURE_KIND === 'pageerror') {
            p.emit('pageerror', new Error('synthetic page exception'));
          } else {
            p.emit('console', {
              type: () => process.env.FIXTURE_KIND,
              text: () => 'synthetic console message',
            });
          }
        };
        p.waitForTimeout = async () => {};
        p.screenshot = async () => {};
        p.evaluate = async () => [];
        p.close = async () => {};
        return p;
      },
      async close() { console.log('fixture closed browser'); },
    };
  },
};
'''


@unittest.skipUnless(shutil.which("node"), "Node is required for the checker")
class AsciiCheckerReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        shutil.copyfile(CHECKER, self.directory / "check.mjs")
        package = self.directory / "node_modules" / "playwright"
        package.mkdir(parents=True)
        (package / "package.json").write_text(
            '{"type":"module","exports":"./index.mjs"}', encoding="utf-8"
        )
        (package / "index.mjs").write_text(FAKE_PLAYWRIGHT, encoding="utf-8")

    def run_checker(self, view="", kind=""):
        return subprocess.run(
            [shutil.which("node"), str(self.directory / "check.mjs"), "fixture.html"],
            cwd=self.directory,
            env={"FIXTURE_VIEW": view, "FIXTURE_KIND": kind},
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )

    def test_page_and_console_errors_fail_each_view(self):
        for view in ("desktop", "phone", "reduced motion"):
            for kind, message in (
                ("pageerror", "Error: synthetic page exception"),
                ("error", "synthetic console message"),
            ):
                with self.subTest(view=view, kind=kind):
                    run = self.run_checker(view, kind)
                    self.assertIn("ERRORS", run.stdout)
                    self.assertIn(f"{view}: {message}", run.stdout)
                    self.assertNotIn("no errors", run.stdout)
                    self.assertIn("fixture closed browser", run.stdout)
                    self.assertEqual(run.returncode, 1, run.stderr)

    def test_clean_and_warning_events_do_not_fail(self):
        for view, kind in (("", ""), ("desktop", "warning"), ("phone", "warning"),
                           ("reduced motion", "warning")):
            with self.subTest(view=view, kind=kind):
                run = self.run_checker(view, kind)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("no errors", run.stdout)
                self.assertNotIn("ERRORS", run.stdout)
                self.assertIn("fixture closed browser", run.stdout)


if __name__ == "__main__":
    unittest.main()
