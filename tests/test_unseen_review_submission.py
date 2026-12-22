"""Exercise incomplete review submission using a synthetic in-memory viewer."""

from pathlib import Path
import shutil
import subprocess
import unittest


VIEWER = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/viewer.html"


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
class ReviewSubmissionTest(unittest.TestCase):
    def test_unseen_reviews_require_a_choice_before_completion(self):
        script = r"""
async function check(viewer) {
  const assert = (value, message) => { if (!value) throw Error(message); };
  const source = viewer.split("    // ---- State ----")[1].split("    // ---- Toast ----")[0];
  const makeViewer = new Function("EMBEDDED_DATA", "document", "fetch", "Blob", "URL",
    "setTimeout", "clearTimeout", "window", '"use strict";\n' + source +
    '\nreturn {init, navigate, showDoneDialog};');
  const settle = async () => { for (let i = 0; i < 24; i++) await Promise.resolve(); };
  for (const mode of ["server", "static", "restored"]) {
    for (const accept of [false, true]) {
      const elements = new Map(), submissions = [], warnings = [];
      function element(id) {
        if (!elements.has(id)) elements.set(id, {
          style: {}, classList: {add() {}, remove() {}},
          addEventListener(type, fn) { this[type] = fn; }
        });
        return elements.get(id);
      }
      const document = {getElementById: element, querySelector: element,
        createElement: () => ({click() { submissions.push(JSON.parse(this.href)); }})};
      const runs = ["a", "b", "c"].map(id => ({id, prompt: id, outputs: []}));
      const reviews = mode === "restored" ? [{run_id: "c", feedback: "restored"}] : [];
      async function fetch(url, options) {
        if (mode === "static") throw Error("offline");
        if (!options) return {ok: true, json: async () => ({reviews})};
        const payload = JSON.parse(options.body);
        if (payload.status === "complete") submissions.push(payload);
        return {ok: true};
      }
      const controls = makeViewer({runs}, document, fetch,
        class {constructor(parts) { this.body = parts.join(""); }},
        {createObjectURL: blob => blob.body, revokeObjectURL() {}},
        () => 0, () => {}, {confirm(message) { warnings.push(message); return accept; }});
      await controls.init();
      const field = element("feedback");
      field.value = "first";
      field.input();
      controls.showDoneDialog();
      await settle();
      const expected = mode === "restored" ? "1 run " : "2 runs ";
      assert(warnings.length === 1 && warnings[0].startsWith(expected), "wrong warning");
      if (!accept) {
        assert(!submissions.length && field.value === "first" && !field.readOnly,
          "cancel submitted reviews or lost input");
        controls.navigate(1);
        field.value = "second";
        field.input();
        controls.navigate(1);
        controls.showDoneDialog();
        await settle();
        assert(warnings.length === 1, "prompted again after visiting every run");
      }
      assert(submissions.length === 1 && submissions[0].status === "complete", "wrong receipt");
      const notes = submissions[0].reviews.map(r => [r.run_id, r.feedback]);
      assert(JSON.stringify(notes) === JSON.stringify([
        ["a", "first"], ["b", accept ? "" : "second"], ["c", reviews[0]?.feedback || ""]
      ]), "wrong feedback");
    }
  }
}
check(require("node:fs").readFileSync(0, "utf8")).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
"""
        subprocess.run(
            ["node", "-e", script],
            input=VIEWER.read_text(encoding="utf-8"),
            text=True,
            check=True,
            timeout=15,
        )
