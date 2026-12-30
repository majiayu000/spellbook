"""Exercise the shipped chunk streamer without a browser or renderer."""

from pathlib import Path
import shutil
import subprocess
import unittest


ASSETS = Path(__file__).resolve().parents[1] / "skills/code-built-3d/assets"
PROBE = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import * as modules from 'node:module';
const [assets, mode] = process.argv.slice(1);
let streamer;
if (typeof modules.registerHooks === 'function') {
    const base = pathToFileURL(assets + '/');
    const vendor = {
        'three': new URL('vendor/three.module.min.js', base).href,
        'three/addons/BufferGeometryUtils.js': new URL('vendor/BufferGeometryUtils.js', base).href,
    };
    modules.registerHooks({resolve(specifier, context, nextResolve) {
        if (Object.hasOwn(vendor, specifier)) return {url: vendor[specifier], shortCircuit: true};
        return nextResolve(specifier, context);
    }});
    globalThis.matchMedia = () => ({matches: false});
    ({streamer} = await import(new URL('kit.js', base).href));
} else {
    // Older Node versions can exercise the exact standalone exported helper.
    const source = readFileSync(join(assets, 'kit.js'), 'utf8');
    const at = source.indexOf('export function streamer(');
    assert(at >= 0);
    ({streamer} = await import('data:text/javascript;base64,' + Buffer.from(source.slice(at)).toString('base64')));
}

function tracked(options = {}) {
    const events = [];
    const stream = streamer({
        size: 10, ahead: 1, behind: 1, ...options,
        make(i) {
            // Never let the pre-fix unbounded loop continue in this regression.
            assert(Number.isSafeInteger(i), 'callback received invalid chunk index');
            assert(events.length < 30, 'too many callbacks');
            events.push(['make', i]);
            return {i};
        },
        drop(i, value) {
            assert.equal(value.i, i);
            events.push(['drop', i]);
        },
    });
    return {stream, events};
}

if (mode === 'options') {
    const failures = [];
    for (const options of [
        {size: 0}, {size: -1}, {size: Infinity}, {size: NaN},
        {ahead: -1}, {ahead: 0.5}, {ahead: Infinity}, {ahead: Number.MAX_SAFE_INTEGER + 1},
        {behind: -1}, {behind: 0.5}, {behind: NaN}, {behind: Number.MIN_SAFE_INTEGER - 1},
    ]) {
        try { assert.throws(() => tracked(options), RangeError); }
        catch (error) { failures.push([String(Object.values(options)[0]), error.message]); }
    }
    assert.deepEqual(failures, []);
} else if (mode === 'coordinates') {
    const failures = [];
    for (const [size, coord] of [
        [1, NaN], [1, Infinity], [1, -Infinity], [1, Number.MAX_VALUE],
        [1, Number.MAX_SAFE_INTEGER], [1, Number.MIN_SAFE_INTEGER],
        [Number.MIN_VALUE, 1],
    ]) {
        const {stream, events} = tracked({size});
        stream.update(0);
        const before = [...stream.live];
        const prior = events.slice();
        try {
            assert.throws(() => stream.update(coord), RangeError);
            assert.deepEqual([...stream.live], before);
            assert.deepEqual(events, prior);
        } catch (error) { failures.push([String(coord), error.message]); }
    }
    assert.deepEqual(failures, []);
} else if (mode === 'normal') {
    const {stream, events} = tracked();
    stream.update(0);
    assert.deepEqual([...stream.live.keys()], [-1, 0, 1]);
    stream.update(0.5);
    assert.equal(events.length, 3);
    stream.update(19.9);
    assert.deepEqual([...stream.live.keys()], [0, 1, 2]);
    assert.deepEqual(events.slice(3), [['make', 2], ['drop', -1]]);
    stream.update(-0.1);
    assert.deepEqual([...stream.live.keys()].sort((a, b) => a - b), [-2, -1, 0]);
    assert.deepEqual(events.slice(5), [['make', -2], ['make', -1], ['drop', 1], ['drop', 2]]);
} else if (mode === 'edges') {
    const {stream} = tracked({size: 1, ahead: 0, behind: 0});
    stream.update(Number.MAX_SAFE_INTEGER);
    assert.deepEqual([...stream.live.keys()], [Number.MAX_SAFE_INTEGER]);
    stream.update(Number.MIN_SAFE_INTEGER);
    assert.deepEqual([...stream.live.keys()], [Number.MIN_SAFE_INTEGER]);
    const small = tracked({size: 0.5, ahead: 0, behind: 0}).stream;
    small.update(-0.25);
    assert.deepEqual([...small.live.keys()], [-1]);
} else {
    throw Error('unknown test mode');
}
"""


@unittest.skipUnless(shutil.which("node"), "needs Node to run the shipped JavaScript")
class StreamerBoundsTests(unittest.TestCase):
    def run_probe(self, mode):
        result = subprocess.run(
            ["node", "--input-type=module", "-e", PROBE, str(ASSETS), mode],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_options_fail_before_callbacks(self):
        self.run_probe("options")

    def test_invalid_or_unsafe_coordinates_do_not_change_live_chunks(self):
        self.run_probe("coordinates")

    def test_normal_positive_and_negative_movement(self):
        self.run_probe("normal")

    def test_zero_horizons_fractional_size_and_safe_boundaries(self):
        self.run_probe("edges")


if __name__ == "__main__":
    unittest.main()
