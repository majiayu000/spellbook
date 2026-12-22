"""Check failed reads in both columns of the static review viewer."""

from pathlib import Path
import runpy
import shutil
import subprocess
import unittest
from unittest.mock import Mock


VIEWER = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer"


class ReviewOutputErrorsTest(unittest.TestCase):
    def test_read_failure_is_not_a_text_download(self):
        embed = runpy.run_path(str(VIEWER / "generate_review.py"))["embed_file"]
        message = "(Error reading file)"
        for suffix in (".txt", ".png", ".pdf", ".xlsx", ".bin"):
            with self.subTest(suffix=suffix):
                path = Mock(spec=Path)
                path.name = "file" + suffix
                path.suffix = suffix
                path.read_text.side_effect = OSError()
                path.read_bytes.side_effect = OSError()
                self.assertEqual(embed(path), {"name": path.name, "type": "error", "content": message})

        path = Mock(spec=Path)
        path.name, path.suffix = "note.txt", ".txt"
        path.read_text.return_value = message
        self.assertEqual(embed(path), {"name": path.name, "type": "text", "content": message})

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_only_readable_files_have_downloads(self):
        html = (VIEWER / "viewer.html").read_text(encoding="utf-8")

        def section(start, end):
            pos = html.index(start)
            return html[pos:html.index(end, pos)]

        renderers = (
            section("    function renderOutputs(", "    // ---- XLSX rendering")
            + section("    function renderPrevOutputs(", "    function togglePrevOutputs")
            + section("    function getDownloadUri(", "    function escapeHtml")
        )
        setup = r"""
function element(tag) {
  return {
    tag, style: {}, children: [], classList: {remove() {}},
    appendChild(child) { this.children.push(child); return child; },
    set innerHTML(html) { this.html = html; this.children = []; }
  };
}
const roots = {};
const document = {
  createElement: element,
  getElementById(id) { return roots[id] || (roots[id] = element(id)); }
};
const EMBEDDED_DATA = {previous_outputs: {}};
function renderXlsx(node, data) { node.mockWorkbook = data; }
function show(current, previous) {
  EMBEDDED_DATA.previous_outputs = previous ? {case1: previous} : {};
  const run = {id: 'case1', outputs: current};
  renderOutputs(run);
  renderPrevOutputs(run);
  const hidden = roots['prev-outputs-section'].style.display === 'none';
  return [roots['outputs-body'].children,
          hidden ? [] : roots['prev-outputs-content'].children[0].children];
}
"""
        checks = r"""
function check(ok, reason) { if (!ok) throw Error(reason); }
const failed = {type:'error', name:'result.pdf', content:'(Error reading file)'};
const note = {type:'text', name:'note.txt', content:failed.content};
const blank = {type:'text', name:'empty.txt', content:''};
const [now, previous] = show([failed, note], [blank, failed]);
for (const card of [now[0], previous[1]]) {
  const [header, body] = card.children;
  check(header.children[0].textContent === failed.name, 'missing filename');
  check(header.children.length === 1, 'download offered for a failed read');
  const notice = body.children[0];
  check(notice && notice.tag === 'pre' && notice.textContent === failed.content,
        'missing read error');
}
for (const [card, expected] of [[now[1], note], [previous[0], blank]]) {
  const [header, body] = card.children;
  const link = header.children[1];
  check(link.download === expected.name, 'missing valid filename');
  check(link.href === 'data:text/plain;charset=utf-8,' + encodeURIComponent(expected.content),
        'wrong data URI');
  check(body.children[0].textContent === expected.content, 'changed readable text');
}
const [empty, hidden] = show([], undefined);
check(!empty.length && !hidden.length, 'stale outputs');
"""
        subprocess.run(["node", "-"], input=setup + renderers + checks,
                       text=True, check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
