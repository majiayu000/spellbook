"""Check keyboard-ready review disclosures and state changes in the real viewer."""

from pathlib import Path
import shutil
import subprocess
import unittest


VIEWER = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/viewer.html"


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
class ReviewDisclosureTest(unittest.TestCase):
    def test_buttons_follow_visible_content_when_switching_runs(self):
        script = r"""
async function check(viewer) {
  const assert = (ok, why) => { if (!ok) throw Error(why); };
  const body = viewer.split("    // ---- State ----")[1].split("    // ---- Start ----")[0];
  const make = new Function("EMBEDDED_DATA", "document", "fetch", "setTimeout", "clearTimeout",
    '"use strict";\n' + body + '\nreturn {init,navigate,togglePrevOutputs,toggleGrades};');
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) {
      const open = new Set();
      elements.set(id, {
        style: {}, addEventListener() {}, appendChild() {},
        classList: {
          add: k => open.add(k), remove: k => open.delete(k), contains: k => open.has(k),
          toggle(k, set = !open.has(k)) { set ? open.add(k) : open.delete(k); return set; }
        }
      });
    }
    return elements.get(id);
  }
  const document = {getElementById: element, querySelector: element,
    createElement: () => element(Symbol()), addEventListener() {}};
  const runs = [{id:"a", prompt:"first", grading:{summary:{pass_rate:1}}},
                {id:"b", prompt:"second"}];
  const previous_outputs = {a:[{name:"before.txt", type:"text", content:"before"}]};
  const app = make({runs, previous_outputs}, document, async () => ({ok:true, json: async () => ({})}),
    () => 0, () => {});
  await app.init();
  const sections = [["grades", "toggleGrades"], ["prev-outputs", "togglePrevOutputs"]];
  for (const [id, action] of sections) {
    const tag = [...viewer.matchAll(/<button\b[^>]*>/g)]
      .find(m => m[0].includes('onclick="' + action + '()"'))?.[0];
    assert(tag && tag.includes('type="button"') && tag.includes('id="' + id + '-toggle"') &&
      tag.includes('aria-controls="' + id + '-content"') && tag.includes('aria-expanded="false"'),
      "missing review button: " + id);
  }
  function state(id, expanded) {
    assert(element(id + "-toggle").ariaExpanded === String(expanded), "wrong expanded state");
    for (const part of ["-arrow", "-content"])
      assert(element(id + part).classList.contains("open") === expanded, "out of sync: " + id);
  }
  for (const [id, action] of sections) {
    state(id, false);
    app[action]();
    state(id, true);
    app[action]();
    state(id, false);
    app[action]();
  }
  for (const [id] of sections) state(id, true);
  for (const delta of [1, -1]) {
    app.navigate(delta);
    for (const [id] of sections) {
      state(id, false);
      assert(element(id + "-section").style.display === (delta === 1 ? "none" : "block"),
        "incorrect visibility after navigation");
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
