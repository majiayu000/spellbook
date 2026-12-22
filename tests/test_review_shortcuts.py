"""Check keyboard navigation of the generated review UI without a live server."""

from pathlib import Path
import shutil
import subprocess
import unittest


VIEWER = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/viewer.html"


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
class ReviewShortcutsTest(unittest.TestCase):
    def test_benchmark_arrows_leave_unseen_outputs_unvisited(self):
        script = VIEWER.read_text(encoding="utf-8").split("<script>", 1)[1].split("</script>", 1)[0]
        setup = """
const nodes = new Map();
function node(id) {
  if (!nodes.has(id)) {
    const classes = new Set();
    nodes.set(id, {
      style: {}, addEventListener() {},
      classList: {
        add: name => classes.add(name),
        remove: name => classes.delete(name),
        contains: name => classes.has(name),
      },
    });
  }
  return nodes.get(id);
}
node("panel-outputs").classList.add("active");
const document = {
  getElementById: node, createElement: node, querySelector: node,
  querySelectorAll: s => s === ".view-panel" ? [node("panel-outputs"), node("panel-benchmark")] : [],
  addEventListener(event, fn) { this[event] = fn; },
};
const EMBEDDED_DATA = {
  skill_name: "example", benchmark: {},
  runs: [{id: "a"}, {id: "b"}, {id: "c"}],
};
const posts = [];
async function fetch(url, opts) {
  if (url !== "/api/feedback") throw Error("Unexpected request");
  if (opts) posts.push(JSON.parse(opts.body));
  return {ok: true, json: async () => ({})};
}
function arrow(key, tagName = "BUTTON") {
  let prevented = false;
  document.keydown({key, target: {tagName}, preventDefault() { prevented = true; }});
  return prevented;
}
async function settle() {
  for (let i = 0; i < 12; i++) await Promise.resolve();
}
"""
        exercise = """
async function check() {
  await settle();
  node("feedback").value = "first";
  switchView("benchmark");
  const blocked = ["ArrowDown", "ArrowRight", "ArrowUp", "ArrowLeft"].map(key => arrow(key));
  await settle();
  if (blocked.some(Boolean) || posts.length || visitedRuns.size !== 1 ||
      node("done-btn").classList.contains("ready") || currentIndex !== 0 ||
      node("feedback").value !== "first") throw Error("Benchmark keys visited hidden outputs");
  switchView("outputs");
  if (arrow("ArrowDown", "TEXTAREA") || !arrow("ArrowRight") || currentIndex !== 1) {
    throw Error("Outputs navigation changed");
  }
  await settle();
  if (posts.length !== 1 || posts[0].reviews[0].feedback !== "first") {
    throw Error("Visible output did not save its feedback");
  }
}
check().catch(err => { console.error(err); process.exitCode = 1; });
"""
        subprocess.run(["node", "-"], input=setup + script + exercise,
                       text=True, check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
