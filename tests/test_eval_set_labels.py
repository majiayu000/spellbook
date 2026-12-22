"""Check the query editor before exporting labels to the trigger evaluator."""

import shutil
import subprocess
import unittest
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1] / "skills/skill-creator/assets/eval_review.html"


class EvalSetLabelTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the editor")
    def test_conflicting_labels_block_export_until_resolved(self):
        html = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn('id="export-warning" role="alert"', html)
        source = html.split("<script>", 1)[1].split("</script>", 1)[0]
        program = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync(0, 'utf8');
for (const flag of [true, false]) {
  const rows = [
    {query: '  example  ', should_trigger: flag},
    {query: 'Example', should_trigger: !flag},
    {query: ' ', should_trigger: !flag},
    {query: 'example', should_trigger: !flag}
  ];
  let clicks = 0, saved;
  const warning = {textContent: '', replaceChildren() { this.textContent = ''; }};
  const document = {
    getElementById(id) {
      if (id === 'eval-body') return {appendChild() {}};
      if (id === 'export-warning') return warning;
      if (id === 'summary') return {};
      return null;
    },
    createElement(tag) {
      if (tag === 'div') return {get innerHTML() { return this.textContent; }};
      if (tag === 'a') return {click() { clicks++; }};
      assert.equal(tag, 'tr');
      return {};
    },
    body: {appendChild() {}, removeChild() {}}
  };
  const ctx = {
    document, __EVAL_DATA_PLACEHOLDER__: rows.map(item => ({...item})),
    Blob: class { constructor(parts) { saved = JSON.parse(parts.join('')); } },
    URL: {createObjectURL() { return 'blob:mock'; }, revokeObjectURL() {}}
  };
  vm.runInNewContext(source, ctx);
  ctx.exportEvalSet();
  assert.equal(clicks, 0);
  assert.equal(saved, undefined);
  assert.match(warning.textContent, /Yes and No.*\nexample$/);
  ctx.updateTrigger(3, flag);
  assert.equal(warning.textContent, '');
  ctx.exportEvalSet();
  assert.equal(clicks, 1);
  assert.deepEqual(saved, [
    {query: 'example', should_trigger: flag}, rows[1],
    {query: 'example', should_trigger: flag}
  ]);
  ctx.updateQuery(3, ' Example ');
  ctx.exportEvalSet();
  assert.equal(clicks, 1);
  assert.match(warning.textContent, /\nExample$/);
  ctx.deleteRow(3);
  assert.equal(warning.textContent, '');
  ctx.exportEvalSet();
  assert.equal(clicks, 2);
  assert.deepEqual(saved, [{query: 'example', should_trigger: flag}, rows[1]]);
  ctx.updateQuery(0, '\u3000');
  ctx.updateQuery(1, '\t\n');
  ctx.exportEvalSet();
  assert.equal(clicks, 2);
  assert.match(warning.textContent, /at least one non-blank query/);
  ctx.updateQuery(0, ' again ');
  assert.equal(warning.textContent, '');
  ctx.exportEvalSet();
  assert.equal(clicks, 3);
  assert.deepEqual(saved, [{query: 'again', should_trigger: flag}]);
  for (const i of [2, 1, 0]) ctx.deleteRow(i);
  ctx.exportEvalSet();
  assert.equal(clicks, 3);
  assert.match(warning.textContent, /at least one non-blank query/);
}
"""
        result = subprocess.run(
            ["node", "-e", program], input=source, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
