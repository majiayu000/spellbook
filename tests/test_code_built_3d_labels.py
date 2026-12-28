"""Use the shipped Three.js camera math to check label visibility without a GPU."""

import shutil
import subprocess
import unittest
from pathlib import Path


ASSETS = Path(__file__).resolve().parents[1] / "skills/code-built-3d/assets"

PROBE = r"""
import {readFileSync} from 'node:fs';
const [kit, core] = process.argv.slice(1);
const source = readFileSync(kit, 'utf8');
const THREE = await import('data:text/javascript;base64,' + readFileSync(core).toString('base64'));
const start = source.indexOf('export function labels(');
const end = source.indexOf('/* ---------- endless chunks', start);
if (start < 0 || end < 0) throw Error('cannot locate labels');
const labels = new Function('THREE', source.slice(start, end).replace('export function', 'function') + ';return labels;')(THREE);
const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 9);
camera.updateMatrixWorld();
const stage = {camera, renderer: {domElement: {clientWidth: 100, clientHeight: 100}}};
const layer = labels(stage, {append() {}});
const attach = (x, y, z, opts) => {
  const el = {style: {}};
  layer.add(el, new THREE.Vector3(x, y, z), opts);
  return el;
};
const marks = [1, -0.5, -1, -5, -9, -10].map(z => attach(0, 0, z));
marks.push(attach(2, 0, -5), attach(0, 0.8, -5), attach(0, 0, -5, {when: () => false}));
layer.update(0, 1);
const first = marks.map(e => !e.hidden);
camera.position.z = 2;
camera.updateMatrixWorld();
layer.update(0, 1);
const second = marks.map(e => !e.hidden);
if (String(first) !== 'false,false,true,true,true,false,false,false,false' ||
    String(second) !== 'true,true,true,true,false,false,false,false,false')
  throw Error(JSON.stringify({first, second}));
"""


class CodeBuilt3dLabelTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node to run the shipped JavaScript")
    def test_labels_follow_camera_clip_planes(self):
        result = subprocess.run(
            ["node", "--input-type=module", "-e", PROBE, str(ASSETS / "kit.js"),
             str(ASSETS / "vendor/three.core.min.js")],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
