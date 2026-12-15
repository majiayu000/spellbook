"""Check the grouped query editor with an isolated synthetic DOM."""

import shutil
import subprocess
import unittest
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1] / "skills/skill-creator/assets/eval_review.html"


class EvalSetReviewTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the editor")
    def test_add_focuses_new_query_not_last_negative_example(self):
        html = TEMPLATE.read_text(encoding="utf-8")
        source = html.split("<script>", 1)[1].split("</script>", 1)[0]
        program = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync(0, 'utf8');
for (const flags of [[], [true], [false], [true, false], [false, true, false]]) {
  const rows = flags.map((should_trigger, i) => ({query: 'old ' + i, should_trigger}));
  let fields = [], focused, saved;
  const tbody = {
    set innerHTML(_) { fields = []; focused = null; },
    appendChild(row) {
      if (row.className === 'section-header') return;
      const tag = row.innerHTML.match(/<textarea\b[^>]*>/)[0];
      const field = {
        id: tag.match(/\bid="([^"]+)"/)?.[1],
        index: Number(tag.match(/onchange="updateQuery\((\d+), this\.value\)"/)[1]),
        focus() { focused = field; }
      };
      fields.push(field);
    }
  };
  const document = {
    getElementById(id) {
      if (id === 'eval-body') return tbody;
      if (id === 'summary') return {};
      return fields.find(field => field.id === id);
    },
    querySelectorAll() { return fields; },
    createElement(tag) {
      if (tag === 'div') return {get innerHTML() { return this.textContent; }};
      if (tag === 'a') return {click() {}};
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
  assert.equal(focused, null);
  for (const query of ['new one', 'new two']) {
    ctx.addRow();
    assert.equal(focused.index, rows.length);
    ctx.updateQuery(focused.index, query);
    rows.push({query, should_trigger: true});
    ctx.exportEvalSet();
    assert.deepEqual(saved, rows);
  }
}
"""
        result = subprocess.run(
            ["node", "-e", program], input=source, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
