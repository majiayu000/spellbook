"""Verify the skill browser's Copy feedback without touching a real clipboard."""

import shutil
import subprocess
import unittest
from pathlib import Path


PAGE = Path(__file__).resolve().parents[1] / "docs/skills.html"


class BrowserCopyTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for the browser copy handler")
    def test_copy_needs_a_successful_write(self):
        page = PAGE.read_text(encoding="utf-8")
        source = page[page.index("function closeModal()"):page.index("function renderAll()")]
        program = r"""
const source = require('node:fs').readFileSync(0, 'utf8');
const vm = require('node:vm');
async function check() {
  for (const modern of ['ok', 'denied', 'missing']) {
    for (const fallback of ['ok', 'false', 'throw']) {
      const command = 'sample command';
      const code = {textContent: command};
      const btn = {
        previousElementSibling: code, isConnected: true, textContent: 'Copy',
        getAttribute(k) { return this[k]; }, setAttribute(k, v) { this[k] = v; },
        removeAttribute(k) { delete this[k]; }
      };
      let copied, selected, timer, active;
      const ctx = {
        backdrop: {hidden: false},
        navigator: modern === 'missing' ? {} : {clipboard: {async writeText(text) {
          if (modern === 'denied') throw Error('unavailable');
          copied = text;
        }}},
        document: {
          createElement: () => ({style: {}, select() {}, remove() { active = null; }}),
          body: {append(area) { active = area; }},
          execCommand(operation) {
            if (operation !== 'copy' || fallback === 'throw') throw Error('unsupported');
            if (fallback === 'false') return false;
            copied = active.value;
            return true;
          }
        },
        window: {getSelection: () => ({selectAllChildren(node) { selected = node; }})},
        setTimeout(fn) { timer = fn; }, clearTimeout() {}
      };
      vm.runInNewContext(source, ctx);
      await ctx.copyText(command, btn);
      await Promise.resolve();
      const ok = modern === 'ok' || fallback === 'ok';
      if (active || btn.textContent !== (ok ? 'Copied ✓' : 'Copy manually')
          || (ok ? copied !== command : selected !== code || copied !== undefined))
        throw Error(modern + '/' + fallback + ': ' + btn.textContent);
      timer();
      if (btn.textContent !== 'Copy') throw Error('label did not reset');
    }
  }
}
check().catch(error => { console.error(error); process.exitCode = 1; });
"""
        result = subprocess.run(
            ["node", "-e", program], input=source, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
