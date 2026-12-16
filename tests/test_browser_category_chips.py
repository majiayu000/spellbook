"""The active category should remain reachable and expose its selection."""

import shutil
import subprocess
import unittest
from pathlib import Path


PAGE = Path(__file__).resolve().parents[1] / "docs/skills.html"


class CategoryChipTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for browser handlers")
    def test_chips_remain_in_place_and_match_the_select(self):
        program = r"""
const html = require('node:fs').readFileSync(0, 'utf8');
const assert = require('node:assert/strict');
const slice = (a, b) => html.slice(html.indexOf(a), html.indexOf(b, html.indexOf(a)));
const source = slice('function el(tag,', 'const categories =') +
  slice('const categorySelect =', 'function renderActiveTag()');
const state = { cat: null };
const categories = [{name:'A', count:2}, {name:'B', count:1}];
function node() {
  const e = { children: [], attrs: {}, events: {}, add() {},
    append(...kids) { this.children.push(...kids); },
    replaceChildren() { this.children = []; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    addEventListener(k, cb) { this.events[k] = cb; }
  };
  e.classList = { toggle(k, on) {
    const names = new Set(e.className.split(' '));
    if (on) names.add(k); else names.delete(k);
    e.className = [...names].join(' ');
  }};
  return e;
}
const chips = node(), select = node();
const doc = {getElementById: () => select, createTextNode: x => x, createElement: node};
new Function('document', 'categories', 'state', 'chipsEl', 'SKILLS', 'Option',
  source + '; function renderAll(){renderChips()} renderAll();')(
    doc, categories, state, chips, [1,2,3], function Option() {});
const initial = chips.children.slice();
function check(index) {
  assert.equal(chips.children.length, 3);
  assert.equal(select.value, ['', 'A', 'B'][index]);
  initial.forEach((chip, i) => {
    assert.equal(chips.children[i], chip);
    assert.equal(chip.attrs['aria-pressed'], String(i === index));
    assert.equal(chip.className.split(' ').includes('on'), i === index);
  });
}
initial[1].events.click();
check(1);
initial[1].events.click();
check(0);
select.value = 'B';
select.events.change();
check(2);
initial[0].events.click();
check(0);
"""
        result = subprocess.run(
            ["node", "-e", program], input=PAGE.read_text(encoding="utf-8"),
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
