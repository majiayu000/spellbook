"""Exercise trigger focus across the eval query editor's real regrouping code."""

from pathlib import Path
import shutil
import subprocess
import unittest


TEMPLATE = Path(__file__).resolve().parents[1] / "skills/skill-creator/assets/eval_review.html"


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise the editor")
class EvalTriggerFocusTest(unittest.TestCase):
    def test_keyboard_stays_on_the_changed_trigger_after_regrouping(self):
        script = r"""
function check(html) {
  const ok=(value, reason)=>{if(!value)throw Error(reason);};
  const input=html.split("<script>")[1].split("</script>")[0];
  const rows=[{query:"first positive",should_trigger:true},
    {query:"first negative",should_trigger:false},{query:"second positive",should_trigger:true}];
  let switches=[];
  const tbody={
    set innerHTML(_) {switches=[];doc.activeElement=doc.body;},
    appendChild(row){
      if(row.className==="section-header")return;
      const tag=row.innerHTML.match(/<input\b[^>]*>/)[0];
      const action=tag.match(/onchange="([^"]+)"/)[1];
      const id=tag.match(/\bid="([^"]+)"/)?.[1];
      const i=Number(action.match(/updateTrigger\((\d+), this\.checked\)/)[1]);
      switches.push({id,i,tag,checked:/\schecked\s/.test(tag),
        focus(){doc.activeElement=this;},
        activate(){this.checked=!this.checked;new Function("updateTrigger",action).call(this,app.updateTrigger);}
      });
    }
  };
  const summary={};
  const doc={body:{},getElementById(id){
    if(id==="eval-body")return tbody;
    if(id==="summary")return summary;
    return switches.find(c=>c.id===id);
  },createElement(tag){
    return tag==="div"?{get innerHTML(){return this.textContent;}}:{};
  }};
  const code=input.replace("__EVAL_DATA_PLACEHOLDER__",JSON.stringify(rows));
  const app=new Function("document",code+"\nreturn {updateTrigger};")(doc);
  switches[2].focus();
  switches[2].activate();
  ok(switches[1].i===1 && switches[1].checked, "changed the wrong query or grouping");
  ok(doc.activeElement===switches[1],"trigger focus was lost after moving the row");
  ok(switches[1].id==="eval-trigger-1"&& switches[1].tag.includes('aria-label="Should trigger"'),
    "trigger is missing its name or stable target");
  doc.activeElement.activate();
  ok(doc.activeElement===switches[2]&&!switches[2].checked,"second keyboard action went elsewhere");
  doc.activeElement=doc.body;
  switches[2].activate();
  ok(doc.activeElement===doc.body,"unfocused activation stole focus");
  ok(html.includes(".toggle input:focus-visible + .slider"),"trigger focus has no visible style");
}
check(require("node:fs").readFileSync(0, "utf8"));
"""
        subprocess.run(
            ["node", "-e", script],
            input=TEMPLATE.read_text(encoding="utf-8"),
            text=True,
            check=True,
            timeout=15,
        )
