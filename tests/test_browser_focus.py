"""The catalog restores keyboard focus when the skill dialog closes."""

import shutil
import subprocess
import unittest
from pathlib import Path


PAGE = Path(__file__).resolve().parents[1] / "docs/skills.html"


class BrowserFocusTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for the browser handlers")
    def test_modal_returns_to_current_card_or_search(self):
        program = r"""
const html = require('node:fs').readFileSync(0, 'utf8');
const slice = (a, b) => html.slice(html.indexOf(a), html.indexOf(b, html.indexOf(a)));
const src = slice('function el(tag,', 'const categories =') +
  slice('function tierBadge(', 'const categorySelect =') +
  slice('function makeTagButton(', 'function renderAll()') +
  slice('function renderAll()', 'showTiers();');
const setup = new Function('SKILLS', 'state', 'document', 'grid', 'modal', 'backdrop',
  'searchEl', 'emptyEl', 'countEl', 'tierDescriptions', 'GH_BASE', 'location',
  'updateTiers', 'renderChips', 'renderActiveTag', src + '; return {openModal, renderGrid};');

let active;
function node() {
  const attrs = {};
  return {
    children: [], style: {}, events: {}, focus() { active = this; },
    setAttribute(k, v) { attrs[k] = v; }, getAttribute(k) { return attrs[k]; },
    append(...kids) { this.children.push(...kids); }, replaceChildren() { this.children = []; },
    addEventListener(k, cb) { this.events[k] = cb; }
  };
}
const doc = Object.assign(node(), {body: node(), createElement: node, getElementById: node});
const skills = ['first', 'second'].map(name => ({name, path: name, category: 'examples',
  tags: ['shared'], review: {tier: 'Reference'}}));
const state = {q: ''}, grid = node(), modal = node(), backdrop = node(), search = node();
const noop = () => {};
const {renderGrid, openModal} = setup(skills, state, doc, grid, modal, backdrop,
  search, node(), node(), {}, '', {protocol: 'file:'}, noop, noop, noop);
renderGrid();
grid.children[1].events.click();
if (active !== modal.children[0]) throw Error('missing initial focus');
doc.events.keydown({key: 'Escape'});
if (active !== grid.children[1]) throw Error('Escape did not restore the invoking card');
const old = grid.children[1];
old.events.click();
modal.children.find(n => n.className === 'tags').children[0].events.click({stopPropagation() {}});
modal.children[0].events.click();
if (active === old || active !== grid.children[1]) throw Error('tag redraw lost focus');
state.q = 'no-match';
renderGrid();
openModal(skills[1]);
backdrop.events.click({target: backdrop});
if (active !== search) throw Error('missing fallback when there is no visible card');

// The close button, copy button and source link are actual dialog controls.
openModal(skills[0]);
const first = modal.children[0];
const middle = modal.children.find(n => n.className === 'cmd').children[1];
const last = modal.children.find(n => n.className === 'actions').children[0];
modal.querySelectorAll = () => [first, middle, last];
Object.defineProperty(doc, 'activeElement', {get: () => active});
function tab(from, shiftKey, expected, wrapped) {
  from.focus();
  let prevented = false;
  doc.events.keydown({key: 'Tab', shiftKey, preventDefault() { prevented = true; }});
  if (active !== expected || prevented !== wrapped) throw Error('incorrect Tab boundary');
}
tab(first, true, last, true);
tab(last, false, first, true);
tab(middle, false, middle, false);
tab(middle, true, middle, false);
tab(search, false, first, true);
tab(search, true, last, true);
doc.events.keydown({key: 'Escape'});
tab(search, false, search, false);
"""
        result = subprocess.run(
            ["node", "-e", program], input=PAGE.read_text(encoding="utf-8"),
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
