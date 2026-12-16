"""Keep current drafts separate from previous-iteration context in the review UI."""

import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/generate_review.py"


class ReviewIterationRestoreTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.current = Path(folder.name) / "iteration-2"
        self.previous = Path(folder.name) / "iteration-1"
        for workspace, text in ((self.current, "current iteration note"),
                                (self.previous, "old iteration comment")):
            output = workspace / "eval-0/with_skill/outputs"
            output.mkdir(parents=True)
            (output / "sample.txt").write_text(text, encoding="utf-8")
            (workspace / "feedback.json").write_text(json.dumps({
                "status": "in_progress",
                "reviews": [{"run_id": "eval-0-with_skill", "feedback": text}]
            }), encoding="utf-8")

    def render_server(self):
        entry = runpy.run_path(str(SCRIPT))
        handler = object.__new__(entry["ReviewHandler"])
        handler.workspace = self.current
        handler.skill_name = "fixture"
        handler.feedback_path = self.current / "feedback.json"
        handler.previous = entry["load_previous_iteration"](self.previous)
        handler.benchmark_path = None
        handler.send_response = self.assert_ok
        handler.send_header = lambda *args: None
        handler.end_headers = lambda: None

        def get(path):
            handler.path = path
            handler.wfile = io.BytesIO()
            handler.do_GET()
            return handler.wfile.getvalue().decode("utf-8")

        return get("/"), json.loads(get("/api/feedback"))

    def assert_ok(self, status):
        self.assertEqual(status, 200)

    def render_static(self, previous):
        output = self.current / "review.html"
        cli = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.current), "--static", str(output),
             "--previous-workspace", str(previous)],
            capture_output=True, text=True, timeout=15,
        )
        return cli, output

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
    def test_active_draft_and_previous_context_do_not_conflict(self):
        served_html, saved = self.render_server()
        static, output = self.render_static(self.previous)
        self.assertEqual(static.returncode, 0, static.stderr)
        script = r"""
async function check({html, saved, server}) {
  const assert = (ok, reason) => { if (!ok) throw Error(reason); };
  const script = html.split("<script>")[1].split("    // ---- Start ----")[0];
  const make = new Function("document", "fetch", '"use strict";\n' + script + "\nreturn init;");
  const els = new Map(), requests=[];
  function element(id) {
    if (!els.has(id)) els.set(id, {
      style: {}, classList: {add() {}, remove() {}},
      addEventListener() {}, appendChild() {},
    });
    return els.get(id);
  }
  const doc={getElementById:element,querySelector:element,
    createElement:()=>element(Symbol()),addEventListener(){}};
  async function fetch(path, options) {
    assert(path === "/api/feedback" && !options, "initialization wrote feedback");
    requests.push(path);
    if (!server) throw Error("standalone viewer");
    return {ok:true, json:async()=>saved};
  }
  await make(doc,fetch)();
  assert(element("prev-feedback-text").textContent === "old iteration comment",
    "previous comment missing");
  assert(element("prev-outputs-section").style.display === "block", "previous output missing");
  assert(element("feedback").value === (server ? "current iteration note" : ""),
    "current feedback was not restored correctly");
  assert(requests.length === Number(server), "wrong startup requests");
}
const fixtures = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
(async () => {
  for (const fixture of fixtures) await check(fixture);
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
"""
        subprocess.run(["node", "-e", script], text=True, check=True, timeout=15,
                       input=json.dumps([
                           {"html": served_html, "saved": saved, "server": True},
                           {"html": output.read_text(encoding="utf-8"), "saved": saved, "server": False},
                       ]))

    def test_previous_workspace_cannot_point_to_the_active_one(self):
        cli, output = self.render_static(self.current)
        self.assertEqual(cli.returncode, 2)
        self.assertIn("--previous-workspace must differ from the active workspace", cli.stderr)
        self.assertFalse(output.exists())
