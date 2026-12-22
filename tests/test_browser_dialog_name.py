"""Name the skill dialog from the current heading before moving focus into it."""

import shutil
import subprocess
import unittest
from pathlib import Path


PAGE = Path(__file__).resolve().parents[1] / "docs/skills.html"


class BrowserDialogNameTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for browser handlers")
    def test_dialog_uses_current_heading_at_initial_focus(self):
        program = r"""
const html = require('node:fs').readFileSync(0, 'utf8');
const assert = require('node:assert/strict');
const slice = (a, b) => html.slice(html.indexOf(a), html.indexOf(b, html.indexOf(a)));
const src = slice('function el(tag,', 'const categories =') +
  slice('function tierBadge(', 'function matches(') +
  slice('function openModal(', 'function renderAll()');
const names = [];
function node(tag) {
  return {
    tag, children: [], attrs: {},
    append(...items) { this.children.push(...items); },
    replaceChildren() { this.children = []; },
    addEventListener() {},
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return this.attrs[k]; },
    focus() {
      assert.equal(this.attrs['aria-label'], 'Close');
      assert.equal(backdrop.hidden, false);
      const id = modal.getAttribute('aria-labelledby');
      assert.equal(Boolean(id), true);
      const targets = modal.children.filter(child => child.id === id);
      assert.equal(targets.length, 1);
      assert.equal(targets[0].tag, 'h2');
      names.push(targets[0].textContent);
    },
  };
}
const doc = {createElement: node, body: {style: {}}};
const modal = node('div'), backdrop = {hidden: true};
const open = new Function('document', 'modal', 'backdrop', 'location', 'GH_BASE',
  'tierDescriptions', src + '; return openModal;')(doc, modal, backdrop,
    {protocol: 'file:'}, '', {});
for (const name of ['first & second', '中文']) {
  backdrop.hidden = true;
  open({name, category: 'Example', path: 'demo/SKILL.md', review: {tier: 'Reference'}});
}
assert.equal(names.length, 2);
assert.equal(names[0], 'first & second');
assert.equal(names[1], '中文');
"""
        result = subprocess.run(
            ["node", "-e", program], input=PAGE.read_text(encoding="utf-8"),
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
