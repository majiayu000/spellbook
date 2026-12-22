"""Search the skill browser using exactly the tag text that cards display."""

import shutil
import subprocess
import unittest
from pathlib import Path


PAGE = Path(__file__).resolve().parents[1] / "docs/skills.html"


class BrowserTagSearchTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for the browser search")
    def test_shown_tags_filter_without_replacing_the_other_filters(self):
        page = PAGE.read_text(encoding="utf-8")
        source = (
            page[page.index("const allTags"):page.index("document.getElementById('stats')")]
            + page[page.index("function matches(skill)"):page.index("const categorySelect")]
        )
        program = r"""
const source = require('node:fs').readFileSync(0, 'utf8');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const SKILLS = [
  {name: 'a', tags: ['Go', 'code-review'], category: 'A', review: {tier: 'Reference'}},
  {name: 'b', tags: ['Go'], category: 'A', review: {tier: 'Experimental'}},
  {name: 'c', tags: ['code-review'], category: 'B', review: {tier: 'Reference'}},
  {name: 'd', description: 'Go #go #other', category: 'A', review: {tier: 'Reference'}}
];
const view = { SKILLS, state: {} };
vm.runInNewContext(source, view);
function search(q, filters = {}) {
  view.state = { q, ...filters };
  return Array.from(view.filteredSkills(), s => s.name).join('');
}
assert.equal(search('  #Go  '), 'ab');
assert.equal(search('#GO'), 'ab');
assert.equal(search('#code-review'), 'ac');
assert.equal(search('#go', {tag: 'code-review'}), 'a');
assert.equal(search('#go', {tier: 'Experimental'}), 'b');
assert.equal(search('#go', {cat: 'B'}), '');
assert.equal(search('Go'), 'abd');
assert.equal(search('#other'), 'd');
assert.equal(search('#go #other'), 'd');
assert.equal(search(''), 'abdc');
"""
        result = subprocess.run(
            ["node", "-e", program], input=source, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
