"""Exercise feedback controls in the real viewer with in-memory storage."""

from pathlib import Path
import shutil
import subprocess
import unittest


VIEWER = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/viewer.html"


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
class ReviewFeedbackTest(unittest.TestCase):
    def test_submit_survives_autosaves_acknowledgement_and_navigation(self):
        script = VIEWER.read_text(encoding="utf-8").split("<script>", 1)[1].split("</script>", 1)[0]
        setup = """
const elements = {};
function element(id) {
  return elements[id] ||= {
    style: {}, classList: {add() {}, remove() {}},
    addEventListener(event, handler) { this[event] = handler; },
  };
}
const document = {
  getElementById: element, querySelector: element, createElement: element,
  addEventListener() {},
};
const EMBEDDED_DATA = {
  skill_name: "fixture",
  runs: [{id: "a", outputs: []}, {id: "b", outputs: []}, {id: "c", outputs: []}],
};
// Run "c" is submitted unseen on purpose; the reviewer accepts that warning.
const window = {confirm: () => true};
const timers = new Set();
function setTimeout(fn) { timers.add(fn); return fn; }
function clearTimeout(fn) { timers.delete(fn); }
const writes = [];
let release;
async function fetch(url, options) {
  if (url !== "/api/feedback") throw Error("Unexpected URL");
  if (!options) return {ok: true, json: async () => ({})};
  const body = JSON.parse(options.body);
  if (!release) await new Promise(resolve => { release = resolve; });
  writes.push(body);
  return {ok: true};
}
"""
        exercise = """
async function check() {
  const settle = () => new Promise(resolve => setImmediate(resolve));
  await settle();
  const field = element("feedback");
  field.value = "first";
  field.input();
  navigate(1);  // The draft is in flight when the reviewer submits.
  await settle();
  field.value = "second";
  field.input();
  showDoneDialog();
  await settle();
  if (writes.length) throw Error("Submit overtook the pending draft");
  release();
  await settle();
  closeDoneDialog();
  navigate(1);
  for (const fn of [...timers]) fn();
  await settle();
  const last = writes[writes.length - 1];
  if (last.status !== "complete" ||
      JSON.stringify(last.reviews.map(r => [r.run_id, r.feedback])) !==
      JSON.stringify([["a", "first"], ["b", "second"], ["c", ""]])) {
    throw Error("A draft replaced the submitted reviews");
  }
  field.value = "new edit";
  field.input();
  for (const fn of [...timers]) fn();
  await settle();
  if (writes[writes.length - 1].status !== "in_progress") throw Error("Edit did not reopen draft");
}
check().catch(error => { console.error(error); process.exitCode = 1; });
"""
        subprocess.run(["node", "-"], input=setup + script + exercise,
                       text=True, check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
