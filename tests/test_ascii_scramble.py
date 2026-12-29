"""Frame-by-frame regressions for the shipped AsciiBackdrop.scramble helper."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path


ENGINE = Path(__file__).resolve().parents[1] / "skills/ascii-backdrop/assets/ascii-backdrop.js"
PROBE = r"""
const source = require('node:fs').readFileSync(process.argv[1], 'utf8');
const [label, chars, mode] = process.argv.slice(2);
let now = 0, next = null, reduced = false;
const el = {textContent: label}, window = {matchMedia: () => ({matches: reduced})};
new Function('window', 'Intl', 'performance', 'requestAnimationFrame', 'cancelAnimationFrame', source)(
  window, mode === 'fallback' ? {} : Intl, {now: () => now},
  cb => { next = cb; return 1; }, () => { next = null; }
);
window.AsciiBackdrop.scramble(el, {duration: 100, stagger: 100, chars});
const frames = [];
for (; next && now <= 5000; now += 10) {
  const frame = next; next = null; frame(now); frames.push(el.textContent);
  if (mode === 'reduce-after-first') reduced = true;
}
if (next) throw Error('animation did not settle');
console.log(JSON.stringify(frames));
"""


@unittest.skipUnless(shutil.which("node"), "needs Node to exercise the shipped JavaScript")
class AsciiScrambleTests(unittest.TestCase):
    def test_enabling_reduced_motion_finishes_an_active_decode(self):
        result = subprocess.run(
            ["node", "-e", PROBE, str(ENGINE), "Launch", "#", "reduce-after-first"],
            capture_output=True, text=True, timeout=10, check=True,
        )
        self.assertEqual(json.loads(result.stdout), ["######", "Launch"])

    def test_each_frame_uses_whole_characters(self):
        for label, placeholder, mode in (
            ("🚀", "#", "native"),
            ("A", "🚀", "native"),
            ("e\u0301", "#", "native"),
            ("👩‍💻", "🧑‍🚀", "native"),
            ("🚀", "🌍", "fallback"),
        ):
            with self.subTest(label=label, placeholder=placeholder, mode=mode):
                result = subprocess.run(
                    ["node", "-e", PROBE, str(ENGINE), label, placeholder, mode],
                    capture_output=True, text=True, timeout=10, check=True,
                )
                frames = json.loads(result.stdout)
                self.assertEqual(frames[0], placeholder)
                self.assertEqual(frames[-1], label)
                self.assertLessEqual(set(frames), {placeholder, label})


if __name__ == "__main__":
    unittest.main()
