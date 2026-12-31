"""repo-film: lanes.py on throwaway git repositories, and the scene template's beat timing.

Synthetic repositories only. The timing checks run the template's own script in a bare
Node VM context; no browser, renderer or network is involved.
"""

import json
import math
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "repo-film"
LANES = SKILL / "scripts" / "lanes.py"
SCENE = SKILL / "template" / "scene.html"

# build() and headAt() only read window.FILM and the lanes JSON, so the inline script runs
# without a DOM. Prints the beat time of every commit node and where the graph head is.
BEATS_JS = r"""
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[1], 'utf8');
const src = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].pop()[1];
const ctx = vm.createContext({ window: { FILM: { hasMap: false, startLabel: '' } }, document: {} });
vm.runInContext(src, ctx);
const night = fs.readFileSync(0, 'utf8');
console.log(vm.runInContext(`night = ${night}; build(); JSON.stringify({
  G0, G1, beats: nodes.filter(n => n.kind !== 'start').map(n => n.at),
  head: [0.6, 6.5].map(t => headAt(t).x) })`, ctx));
"""


class RepoFilmTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "repo"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        self.minute = 0
        self.git("init", "-q", "-b", "main", str(self.repo), cwd=temp.name)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env,
                              capture_output=True, text=True, check=True).stdout

    def commit(self, subject):
        self.minute += 1
        date = f"2026-11-10T20:{self.minute:02d}:00"
        (self.repo / f"f{self.minute}").write_text(subject, encoding="utf-8")
        self.git("add", "-A")
        self.env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        self.git("commit", "-q", "-m", subject)

    def merge(self, branch):
        self.minute += 1
        date = f"2026-11-10T20:{self.minute:02d}:00"
        self.env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        self.git("merge", "-q", "--no-ff", branch, "-m", f"Merge branch '{branch}'")

    def lanes(self, *args):
        done = subprocess.run([sys.executable, str(LANES), str(self.repo), "--since", "2026-01-01",
                               "--until", "2027-01-01", "--branch", "main", *args],
                              env=self.env, capture_output=True, text=True, check=True)
        return json.loads(done.stdout)

    def beats(self, night):
        done = subprocess.run(["node", "-e", BEATS_JS, str(SCENE)], input=json.dumps(night),
                              capture_output=True, text=True, check=True)
        return json.loads(done.stdout)

    def assert_graph_grows(self, night):
        b = self.beats(night)
        beats = b["beats"]
        self.assertEqual(len(beats), len(night["commits"]))
        for x, at in enumerate(beats):
            self.assertTrue(isinstance(at, (int, float)) and math.isfinite(at), f"commit {x} has beat {at}")
        self.assertEqual(beats, sorted(beats))
        self.assertLess(beats[0], 2.0)                       # the first commit shows up early
        self.assertAlmostEqual(beats[-1], b["G1"])            # the last one when the growth ends
        self.assertGreater(len(set(beats)), len(beats) // 2)  # not all at once
        self.assertGreater(b["head"][1], b["head"][0])        # the camera follows the head
        return beats

    def test_bad_explicit_map_stops_before_project_setup(self):
        root = self.repo.parent
        kit = root / "kit"
        (kit / "node_modules" / "playwright").mkdir(parents=True)
        (kit / "render.mjs").touch()
        out = root / "existing project"
        (out / "node_modules" / "tone").mkdir(parents=True)
        (out / "package.json").write_text('{"name":"repo-film"}', encoding="utf-8")
        scene = out / "scene.html"
        scene.write_text("my edits", encoding="utf-8")
        for option in ([], [str(root / "missing map.html")], [str(kit)]):
            with self.subTest(option=option):
                result = subprocess.run(
                    ["node", str(SKILL / "scripts" / "make.mjs"),
                     "--repo", str(self.repo), "--since", "2026-01-01",
                     "--until", "2027-01-01", "--out", str(out),
                     "--sheet-only", "--map", *option],
                    env={**self.env, "MOTION_KIT": str(kit)},
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn("--map", result.stderr)
                self.assertEqual(scene.read_text(encoding="utf-8"), "my edits")
                self.assertFalse((out / "assets").exists())
                self.assertFalse(list(out.glob("template-backup-*")))

    def test_unicode_line_separators_remain_in_commit_subjects(self):
        labels = ["before", "line\u2028break", "paragraph\u2029break", "after"]
        for label in labels:
            self.commit(f"feat: {label}")
        rows = self.lanes()["commits"]
        self.assertEqual([row["label"] for row in rows], labels)
        self.assertEqual([row["p"] for row in rows], [[], [0], [1], [2]])

    def test_window_keeps_main_commits_behind_a_backdated_tip(self):
        self.commit("feat: earlier main")
        self.commit("feat: later main")
        self.env.update(GIT_AUTHOR_DATE="2025-02-01T10:00:00",
                        GIT_COMMITTER_DATE="2025-02-01T10:00:00")
        self.git("commit", "-q", "--allow-empty", "-m", "outside the window")
        # Another branch keeps the result nonempty even if main is pruned.
        self.git("checkout", "-q", "--orphan", "side")
        self.commit("feat: side one")
        self.commit("feat: side two")
        self.commit("feat: side three")

        night = self.lanes()
        rows = night["commits"]
        self.assertEqual([c["label"] for c in rows],
                         ["earlier main", "later main", "side one", "side two", "side three"])
        self.assertEqual([c["lane"] for c in rows], [0, 0, 1, 1, 1])
        self.assertEqual([c["p"] for c in rows], [[], [0], [], [2], [3]])

    def test_backdated_sibling_branches_get_distinct_overlapping_lanes(self):
        self.commit("feat: base")
        for branch, minute in (("first", "21"), ("second", "22")):
            self.git("checkout", "-q", "-b", branch, "main")
            date = f"2026-11-10T19:{minute}:00"
            self.env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
            self.git("commit", "-q", "--allow-empty", "-m", f"feat: {branch}")

        night = self.lanes()
        first, second, base = night["commits"]
        self.assertEqual([c["label"] for c in (first, second, base)], ["first", "second", "base"])
        spans = {s["lane"]: s["span"] for s in night["segments"]}
        self.assertNotEqual(first["lane"], second["lane"])
        self.assertEqual(spans[first["lane"]], [first["x"], base["x"]])
        self.assertEqual(spans[second["lane"]], [second["x"], base["x"]])

    def test_segment_includes_merge_that_precedes_its_parents_on_the_time_axis(self):
        self.commit("feat: base")
        self.git("checkout", "-q", "-b", "side")
        self.commit("feat: side")
        self.git("checkout", "-q", "main")
        self.env.update(GIT_AUTHOR_DATE="2026-11-10T19:30:00",
                        GIT_COMMITTER_DATE="2026-11-10T19:30:00")
        self.git("merge", "-q", "--no-ff", "side", "-m", "Merge branch 'side'")

        night = self.lanes()
        merge, base, side = night["commits"]
        self.assertEqual(merge["p"], [base["x"], side["x"]])
        self.assertEqual(night["segments"][0]["span"], [merge["x"], side["x"]])

    def test_explicit_merge_targets_name_the_source_and_receiving_segments(self):
        self.commit("feat: base")
        self.git("checkout", "-q", "-b", "integration")
        self.commit("feat: receiver work")
        self.git("checkout", "-q", "-b", "topic", "main")
        self.commit("feat: source work")
        self.git("checkout", "-q", "integration")
        self.git("merge", "-q", "--no-ff", "topic", "-m", "Merge branch 'topic' into integration")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "integration", "-m", "Merge branch 'integration' into main")

        night = self.lanes()
        names = {s["lane"]: s["name"] for s in night["segments"]}
        self.assertEqual({c["label"]: names[c["lane"]] for c in night["commits"]
                          if c["label"] in ("receiver work", "source work")},
                         {"receiver work": "integration", "source work": "topic"})
        self.assertEqual(night["merges"], 2)

    def test_explicit_main_merge_names_source_and_nonmerge_does_not_invent_a_name(self):
        self.commit("feat: base")
        self.git("checkout", "-q", "-b", "feature")
        self.commit("feat: ranked")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feature", "-m", "Merge branch 'feature' into main")
        self.git("checkout", "-q", "-b", "work")
        self.commit("Merge branch 'label' into made-up")

        night = self.lanes()
        names = {s["lane"]: s["name"] for s in night["segments"]}
        self.assertEqual([(c["label"], names[c["lane"]]) for c in night["commits"] if c["lane"]],
                         [("ranked", "feature"), ("Merge branch 'label' into made-up", None)])

    def test_max_keeps_newest_commits_across_interleaved_branches(self):
        self.commit("feat: base")
        self.git("checkout", "-q", "-b", "side")
        self.commit("feat: side old")
        self.git("checkout", "-q", "main")
        self.commit("feat: main old")
        self.git("checkout", "-q", "side")
        self.commit("feat: side new")
        # A cherry-picked change can have an older author date than the visible history.
        self.git("commit", "-q", "--amend", "--no-edit", "--date=2025-01-01T00:00:00")
        self.git("checkout", "-q", "main")
        self.commit("feat: main new")

        night = self.lanes("--max", "2")
        self.assertEqual([c["label"] for c in night["commits"]], ["side new", "main new"])
        self.assertEqual([c["lane"] for c in night["commits"]], [1, 0])
        self.assertEqual([c["p"] for c in night["commits"]], [[], []])

    def test_max_breaks_equal_timestamps_in_topological_order(self):
        self.commit("feat: base")
        # Reuse the same committer date for all three commits.
        self.git("commit", "-q", "--allow-empty", "-m", "feat: middle")
        self.git("commit", "-q", "--allow-empty", "-m", "feat: tip")
        commits = self.lanes("--max", "2")["commits"]
        self.assertEqual([c["label"] for c in commits], ["middle", "tip"])
        self.assertEqual([c["p"] for c in commits], [[], [0]])

    def test_side_only_window_keeps_parallel_history_separate(self):
        self.commit("feat: base")
        self.git("checkout", "-q", "-b", "work")
        self.commit("feat: shared")
        self.git("checkout", "-q", "-b", "side")
        self.commit("feat: side one")
        self.commit("feat: side two")
        self.git("checkout", "-q", "work")
        self.commit("feat: work one")
        self.commit("feat: work two")
        self.merge("side")

        # main is outside the window. The merge's first-parent chain
        # is the unique longest visible chain, including the shared fork.
        night = self.lanes("--since", "2026-11-10 20:01:30")
        rows = night["commits"]
        self.assertEqual([c["lane"] for c in rows], [0, 1, 1, 0, 0, 0])
        self.assertEqual(rows[-1]["p"], [4, 2])
        self.assertEqual([s["n"] for s in night["segments"]], [2])
        self.assertEqual(night["segments"][0]["name"], "side")

    def test_side_only_window_does_not_join_unrelated_tips(self):
        self.commit("feat: base")
        self.git("checkout", "-q", "-b", "short")
        self.commit("feat: short")
        self.git("checkout", "-q", "-b", "long", "main")
        self.commit("feat: long one")
        self.commit("feat: long two")

        rows = self.lanes("--since", "2026-11-10 20:01:30")["commits"]
        self.assertEqual([c["lane"] for c in rows], [1, 0, 0])
        self.assertEqual([c["p"] for c in rows], [[], [], [1]])

    def test_nonpositive_max_is_rejected(self):
        self.commit("feat: base")
        for limit in ("0", "-1"):
            with self.subTest(limit=limit):
                with self.assertRaises(subprocess.CalledProcessError) as error:
                    self.lanes("--max", limit)
                self.assertEqual(error.exception.returncode, 2)
                self.assertIn("--max", error.exception.stderr)

    def test_stash_and_notes_are_not_branches(self):
        self.commit("feat: one")
        self.git("checkout", "-q", "-b", "wip")
        self.commit("feat: local only")
        self.git("checkout", "-q", "main")
        self.commit("fix: two")
        (self.repo / "f3").write_text("uncommitted", encoding="utf-8")
        self.git("stash", "-q")
        self.git("notes", "add", "-m", "a note", "HEAD")
        night = self.lanes()
        self.assertEqual([c["label"] for c in night["commits"]], ["one", "local only", "two"])
        self.assertEqual(night["merges"], 0)
        self.assertEqual([s["n"] for s in night["segments"]], [1])   # the local branch still counts

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to run the scene template")
    def test_linear_history_grows_through_the_window(self):
        for i in range(8):
            self.commit(f"feat: step {i}")
        night = self.lanes()
        self.assertEqual(night["segments"], [])
        beats = self.assert_graph_grows(night)
        self.assertEqual(len(set(beats)), 8)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to run the scene template")
    def test_branch_right_after_the_first_commit(self):
        self.commit("feat: base")
        self.git("checkout", "-q", "-b", "side")
        self.commit("feat: side one")
        self.commit("fix: side two")
        self.git("checkout", "-q", "main")
        self.commit("docs: main one")
        self.merge("side")
        night = self.lanes()
        self.assertEqual([c["lane"] for c in night["commits"]][:2], [0, 1])
        self.assert_graph_grows(night)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to run the scene template")
    def test_main_line_stretch_before_the_first_branch(self):
        self.commit("feat: base")
        self.commit("feat: main two")
        self.git("checkout", "-q", "-b", "side")
        self.commit("feat: side one")
        self.git("checkout", "-q", "main")
        self.commit("docs: main three")
        self.merge("side")
        night = self.lanes()
        beats = self.assert_graph_grows(night)
        self.assertAlmostEqual(beats[0], self.beats(night)["G0"])


class PartialMergeSpanTests(unittest.TestCase):
    def test_merge_of_earlier_topic_commit_reserves_its_lane(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import runpy
        from unittest.mock import patch

        # The topic continues past "picked". Main later merges only "picked",
        # after an independent branch forks from a newer point on main.
        commits = [("base", ""), ("picked", "base"), ("tip", "picked"),
                   ("trunk", "base"), ("other", "trunk"), ("merge", "trunk picked")]
        def fake_git(repo, *args):
            if args[0] == "log":
                return "".join(f"{h}\t{p}\t{1000 + i}\tfeat: {h}\0"
                               for i, (h, p) in enumerate(commits))
            if args[0] == "rev-list":
                return "merge\ntrunk\nbase\n"
            if args[:2] == ("remote", "get-url"):
                return "https://example.invalid/demo.git\n"
            self.fail(args)

        main = runpy.run_path(str(LANES))["main"]
        out = StringIO()
        with patch.dict(main.__globals__, git=fake_git), redirect_stdout(out), \
             patch.object(sys, "argv", ["lanes.py", "demo", "--since", "0",
                                        "--until", "2000", "--branch", "main"]):
            main()
        night = json.loads(out.getvalue())
        base, picked, tip, trunk, other, merge = night["commits"]
        self.assertEqual(merge["p"], [trunk["x"], picked["x"]])
        self.assertEqual(picked["lane"], tip["lane"])
        self.assertNotEqual(picked["lane"], other["lane"])
        spans = {s["lane"]: s["span"] for s in night["segments"]}
        self.assertEqual(spans[picked["lane"]], [base["x"], merge["x"]])
        self.assertEqual(spans[other["lane"]], [trunk["x"], other["x"]])


if __name__ == "__main__":
    unittest.main()
