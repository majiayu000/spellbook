"""Regression checks for the public FormMotion.Motion spring, with a deterministic clock."""

import shutil
import subprocess
import unittest
from pathlib import Path


MOTION = Path(__file__).resolve().parents[1] / "skills" / "form-motion" / "assets" / "motion.js"

PROBE = r"""
const source = require('node:fs').readFileSync(process.argv[1], 'utf8');
const zeta = Number(process.argv[2]);
let now = 0, next = null, last;
const window = {}, clock = { now: () => now };
new Function('window', 'performance', 'requestAnimationFrame', 'cancelAnimationFrame', source)(
  window, clock, cb => { next = cb; return 1; }, () => { next = null; }
);
const close = (actual, expected, message) => {
  if (!(Math.abs(actual - expected) < 1e-8)) throw Error(message + ': ' + actual + ' != ' + expected);
};
const spring = new window.FormMotion.Motion({x: 0}, v => { last = v.x; }, { w: 4, zeta });
close(last, 0, 'initial render');
spring.set({x: 1});
const frame = ms => {
  now += ms;
  const cb = next; next = null;
  if (cb) cb();
};
frame(250);
if (zeta === 1.25) {
  // For w=4, zeta=1.25 the two roots are -2 and -8.
  close(last, 1 - (4 * Math.exp(-0.5) - Math.exp(-2)) / 3, 'overdamped position');
  close(spring.velocities().x, 8 * (Math.exp(-0.5) - Math.exp(-2)) / 3, 'overdamped velocity');
} else if (Math.abs(zeta - 1) < 1e-12) {
  close(last, 1 - 2 / Math.E, 'critical position');
  close(spring.velocities().x, 4 / Math.E, 'critical velocity');
}
const velocity = spring.velocities().x;
spring.set({x: -2});
close(spring.values().x, last, 'position on retarget');
close(spring.velocities().x, velocity, 'velocity on retarget');
for (let i = 0; next && i < 500; i++) frame(16);
if (next || !spring.settled() || !(Math.abs(last + 2) <= 0.01)) throw Error('did not settle');
"""


REDUCED_MOTION_PROBE = r"""
const source = require('node:fs').readFileSync(process.argv[1], 'utf8');
const assert = require('node:assert/strict');
const media = { matches: false };
let now = 0, next = null, last;
const win = { matchMedia: () => media };
new Function('window', 'performance', 'requestAnimationFrame', 'cancelAnimationFrame', source)(
  win, { now: () => now }, cb => { next = cb; return 1; }, () => { next = null; }
);
const spring = new win.FormMotion.Motion({x: 0, y: 0}, v => { last = v; });
const frame = () => {
  now += 16;
  const cb = next; next = null;
  assert.ok(cb, 'expected a queued animation frame');
  cb();
};
spring.set({x: 100, y: 50});
frame();
assert.ok(last.x > 0 && last.x < 100);
media.matches = true;
frame();
assert.deepEqual(last, {x: 100, y: 50});
assert.equal(next, null, 'no continuation under reduced motion');
assert.ok(Object.values(spring.velocities()).every(v => v === 0));

media.matches = false;
now += 16;
assert.deepEqual(spring.values(), last, 'previous motion must not restart');
spring.set({x: 0, y: 0});
frame();
assert.ok(last.x > 0 && last.x < 100, 'a new normal transition animates');

// Even a partial retarget before the next frame must park the other active value.
media.matches = true;
spring.set({y: 25});
assert.deepEqual(last, {x: 0, y: 25});
frame();  // previously queued when normal motion was allowed
assert.equal(next, null);
"""


@unittest.skipUnless(shutil.which("node"), "needs Node to exercise the shipped JavaScript")
class FormMotionDampingTests(unittest.TestCase):
    def test_enabling_reduced_motion_finishes_active_springs(self):
        result = subprocess.run(
            ["node", "-e", REDUCED_MOTION_PROBE, str(MOTION)],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_reentrant_render_owns_at_most_one_animation_frame(self):
        page = MOTION.with_name("reference.html").read_text(encoding="utf-8")
        reference = page[page.index("class Motion{"):page.index("function context(root)")]
        probe = r"""
const assert = require('node:assert/strict');
const factory = new Function('window', 'performance', 'requestAnimationFrame',
  'cancelAnimationFrame', 'reduced', require('node:fs').readFileSync(0, 'utf8'));
for (const action of ['retarget', 'dispose', 'restart', 'restart-throw', 'throw']) {
  let spring, frames = 0, id = 0, now = 0;
  const queue = new Map(), reduced = {matches: false};
  const Motion = factory({matchMedia: () => reduced}, {now: () => now},
    cb => { queue.set(++id, cb); return id; }, n => queue.delete(n), reduced);
  spring = new Motion({x: 0}, () => {
    if (++frames !== 2) return;
    if (action === 'throw') throw Error('synthetic draw failure');
    if (action !== 'retarget') spring.dispose();
    if (action !== 'dispose') spring.set({x: 20});
    if (action === 'restart-throw') throw Error('synthetic draw failure');
  });
  spring.set({x: 10});
  const [[first, tick]] = queue;
  queue.delete(first); now = 16;
  if (action.endsWith('throw')) {
    assert.throws(() => tick(), /synthetic draw failure/);
    if (action === 'throw') {
      assert.equal(queue.size, 0, 'failed draw queued no replacement');
      spring.set({x: 20});
    }
  } else tick();
  assert.equal(queue.size, action === 'dispose' ? 0 : 1, action);
  spring.dispose();
  assert.equal(queue.size, 0, action + ' cleanup');
}
"""
        for name, source in (
            ("kit", MOTION.read_text(encoding="utf-8") + "\nreturn window.FormMotion.Motion;"),
            ("reference", reference + "\nreturn Motion;"),
        ):
            with self.subTest(name=name):
                result = subprocess.run(["node", "-e", probe], input=source, text=True,
                                        capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_position_velocity_and_settling(self):
        for zeta in (0.84, 1.0, 1.0000000000000002, 1.25):
            with self.subTest(zeta=zeta):
                result = subprocess.run(
                    ["node", "-e", PROBE, str(MOTION), str(zeta)],
                    capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
