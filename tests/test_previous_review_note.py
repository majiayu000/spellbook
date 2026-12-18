"""Keep blank submitted notes distinct from missing previous reviews."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/generate_review.py"


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the viewer")
class PreviousReviewNoteTest(unittest.TestCase):
    def test_complete_blank_comments_show_without_mixing_into_current_feedback(self):
        script = r"""
async function check({html, submitted}) {
  const ok=(v,why)=>{if(!v)throw Error(why);};
  const code=html.split("<script>")[1].split("    // ---- Start ----")[0];
  const start=new Function("document","fetch","setTimeout","clearTimeout",
    code+"\nreturn {init,navigate};");
  const nodes=new Map(),writes=[];
  function node(id){
    if(!nodes.has(id))nodes.set(id,{style:{},value:"",classList:{add(){},remove(){}},
      addEventListener(){},appendChild(){}});
    return nodes.get(id);
  }
  const doc={getElementById:node,querySelector:node,createElement:()=>node(Symbol()),addEventListener(){}};
  async function fetch(path,opt){
    ok(path==="/api/feedback","unexpected route");
    if(opt)writes.push(JSON.parse(opt.body));
    return {ok:true,json:async()=>({reviews:[]})};
  }
  const app=start(doc,fetch,()=>0,()=>{});
  await app.init();
  for(let i=0;i<6;i++){
    const label=i===2?"Keep the title":
      i<2&&submitted?"Submitted without a comment.":"";
    const visible=node("prev-feedback").style.display==="block";
    ok(node("progress").textContent===(i+1)+" of 6","unexpected result");
    ok(visible===!!label,"wrong submitted-blank visibility on result "+i);
    if(visible)ok(node("prev-feedback-text").textContent===label,"wrong previous text");
    ok(node("feedback").value==="","past notes leaked into current text");
    ok(node("prev-outputs-section").style.display===(i===0||i===3?"block":"none"),
      "previous output changed");
    if(i!==5)app.navigate(1);
    for(let k=0;k<24;k++)await Promise.resolve();
  }
  ok(writes.length===5&&writes.every(w=>w.status==="in_progress"&&!w.reviews.length),
     "old review was written into a current draft");
}
check(JSON.parse(require("node:fs").readFileSync(0, "utf8"))).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
"""
        with TemporaryDirectory() as folder:
            current = Path(folder) / "iteration-2"
            previous = Path(folder) / "iteration-1"
            output = Path(folder) / "review.html"
            for workspace, runs in ((current, range(6)), (previous, (0, 3))):
                for index in runs:
                    case = workspace / f"eval-{index}"
                    files = case / "with_skill" / "outputs"
                    files.mkdir(parents=True)
                    (case / "eval_metadata.json").write_text(json.dumps({
                        "eval_id": index, "prompt": f"Check case {index}",
                    }), encoding="utf-8")
                    (files / "result.txt").write_text(f"Sample {index}", encoding="utf-8")

            reviews = [
                {"run_id": "eval-0-with_skill", "feedback": ""},
                {"run_id": "eval-1-with_skill", "feedback": "  \t"},
                {"run_id": "eval-2-with_skill", "feedback": "Keep the title"},
                {"run_id": "eval-4-with_skill"},
            ]
            for status in ("complete", "in_progress", None):
                with self.subTest(status=status):
                    payload = {"reviews": reviews}
                    if status is not None:
                        payload["status"] = status
                    (previous / "feedback.json").write_text(json.dumps(payload), encoding="utf-8")
                    completed = subprocess.run(
                        [sys.executable, str(SCRIPT), str(current), "--static", str(output),
                         "--previous-workspace", str(previous)],
                        capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(completed.returncode, 0, completed.stderr)
                    subprocess.run(["node", "-e", script], text=True, check=True, timeout=15,
                                   input=json.dumps({"html": output.read_text(encoding="utf-8"),
                                                     "submitted": status == "complete"}))
