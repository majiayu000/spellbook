"""A destroyed scramble must never mutate text or schedule another frame."""

from pathlib import Path
import shutil
import subprocess
import unittest


ENGINE = Path(__file__).resolve().parents[1] / "skills/ascii-backdrop/assets/ascii-backdrop.js"
PROBE = r"""
const assert = require('node:assert/strict');
const source = require('node:fs').readFileSync(process.argv[1], 'utf8');
const mode = process.argv[2];

function fixture(trigger) {
    let now = 0, nextId = 0, observer;
    const frames = new Map(), listeners = new Map();
    const el = {
        textContent: 'Launch',
        addEventListener(name, callback) { listeners.set(name, callback); },
        removeEventListener(name, callback) {
            if (listeners.get(name) === callback) listeners.delete(name);
        },
    };
    class Observer {
        constructor(callback) { this.callback = callback; observer = this; }
        observe(node) { assert.equal(node, el); }
        disconnect() { this.disconnected = true; }
    }
    const window = {matchMedia: () => ({matches: false}), IntersectionObserver: Observer};
    new Function('window', 'Intl', 'performance', 'requestAnimationFrame',
                 'cancelAnimationFrame', 'IntersectionObserver', source)(
        window, Intl, {now: () => now},
        cb => { const id = ++nextId; frames.set(id, cb); return id; },
        id => frames.delete(id), Observer
    );
    const handle = window.AsciiBackdrop.scramble(el, {trigger, duration: 100, stagger: 20, chars: '#'});
    function takeFrame() {
        assert(frames.size > 0, 'no frame was scheduled');
        const [id, callback] = frames.entries().next().value;
        frames.delete(id);
        return callback;
    }
    return {el, handle, frames, listeners, observer, takeFrame,
            frame(time) { now = time; takeFrame()(time); }};
}

if (mode === 'play') {
    const f = fixture('manual');
    f.handle.play();
    f.frame(0);
    assert.equal(f.el.textContent, '######');
    f.handle.destroy();
    assert.equal(f.el.textContent, 'Launch');
    assert.equal(f.frames.size, 0);
    f.el.textContent = 'New owner';
    f.handle.play();
    assert.equal(f.frames.size, 0);
    assert.equal(f.el.textContent, 'New owner');
} else if (mode === 'frame') {
    const f = fixture('load');
    f.frame(0);
    // The callback may already have been removed from the scheduler's queue.
    const queued = f.takeFrame();
    f.handle.destroy();
    f.el.textContent = 'New owner';
    queued(10);
    assert.equal(f.el.textContent, 'New owner');
    assert.equal(f.frames.size, 0);
} else if (mode === 'view') {
    const f = fixture('view');
    assert(f.observer);
    f.handle.destroy();
    assert(f.observer.disconnected);
    f.el.textContent = 'New owner';
    f.observer.callback([{isIntersecting: true}]);
    assert.equal(f.frames.size, 0);
    assert.equal(f.el.textContent, 'New owner');
} else if (mode === 'hover') {
    const f = fixture('hover');
    const queued = f.listeners.get('pointerenter');
    assert(queued);
    f.handle.destroy();
    assert(!f.listeners.has('pointerenter'));
    f.el.textContent = 'New owner';
    queued();
    assert.equal(f.frames.size, 0);
    assert.equal(f.el.textContent, 'New owner');
} else if (mode === 'idempotent') {
    const f = fixture('manual');
    f.handle.destroy();
    f.el.textContent = 'New owner';
    f.handle.destroy();
    assert.equal(f.el.textContent, 'New owner');
    assert.equal(f.frames.size, 0);
} else if (mode === 'normal') {
    const f = fixture('manual');
    f.handle.play();
    f.frame(0);
    assert.equal(f.el.textContent, '######');
    f.frame(1000);
    assert.equal(f.el.textContent, 'Launch');
    assert.equal(f.frames.size, 0);
    f.handle.play();
    f.frame(1000);
    assert.equal(f.el.textContent, '######');
    f.handle.destroy();
    assert.equal(f.el.textContent, 'Launch');
    assert.equal(f.frames.size, 0);
} else {
    throw Error('unknown test mode');
}
"""


@unittest.skipUnless(shutil.which("node"), "needs Node to exercise the shipped JavaScript")
class ScrambleDestroyTests(unittest.TestCase):
    def run_probe(self, mode):
        result = subprocess.run(
            ["node", "-e", PROBE, str(ENGINE), mode],
            capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_retained_play_handle_cannot_restart_after_destroy(self):
        self.run_probe("play")

    def test_queued_frame_cannot_mutate_after_destroy(self):
        self.run_probe("frame")

    def test_queued_observer_callback_cannot_restart_after_destroy(self):
        self.run_probe("view")

    def test_queued_hover_callback_cannot_restart_after_destroy(self):
        self.run_probe("hover")

    def test_destroy_is_idempotent_and_does_not_clobber_reused_element(self):
        self.run_probe("idempotent")

    def test_live_animation_can_replay_and_still_restores_on_destroy(self):
        self.run_probe("normal")


if __name__ == "__main__":
    unittest.main()
