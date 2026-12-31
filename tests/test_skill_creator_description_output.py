"""The optimizer must return a complete, usable description without another API retry."""
import contextlib
import io
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from unittest import TestCase, mock

ROOT = Path(__file__).resolve().parents[1] / "skills/skill-creator/scripts"


class DescriptionOutputTests(TestCase):
    def test_cli_rejects_unusable_output_and_preserves_split_text(self):
        sdk = ModuleType("anthropic")
        sdk.Anthropic = object
        utils = ModuleType("scripts.utils")
        exec(compile((ROOT / "utils.py").read_text(), "utils.py", "exec"), vars(utils))
        namespace = {"__name__": "optimizer_under_test"}
        with mock.patch.dict(sys.modules, {"anthropic": sdk, "scripts": ModuleType("scripts"),
                                           "scripts.utils": utils}):
            source = (ROOT / "improve_description.py").read_text()
            exec(compile(source, "improve_description.py", "exec"), namespace)

        def blocks(*strings):
            return [SimpleNamespace(type="text", text=value) for value in strings]

        def tag(value):
            return f"<new_description>{value}</new_description>"

        desc = "Use when writing API docs."
        split = blocks("<new_description>Use when ", "writing API docs.</new_description>")
        long = blocks(tag("x" * 1100))
        cases = [
            ("untagged", [blocks(desc)], desc),
            ("tagged", [blocks(tag(desc))], desc),
            ("boundary", [blocks(tag("界" * 1024))], "界" * 1024),
            ("shortened", [long, blocks(tag(desc))], desc),
            ("shortened-boundary", [long, blocks(tag("界" * 1024))], "界" * 1024),
            ("rewrite-still-too-long", [long, blocks(tag("界" * 1025))], None),
            ("empty", [blocks()], None),
            ("empty-tag", [blocks(tag("  "))], None),
            ("quoted-whitespace", [blocks(tag('"  "'))], None),
            ("empty-rewrite", [long, blocks(tag(""))], None),
            ("split", [split], desc),
            ("split-rewrite", [long, split], desc),
            ("tagged-with-prose", [blocks("Proposed: " + tag(desc) + " done.")], desc),
            ("missing-close-tag", [blocks("<new_description>" + desc)], None),
            ("missing-open-tag", [blocks(desc + "</new_description>")], None),
            ("reversed-tags", [blocks("</new_description>" + desc + "<new_description>")], None),
            ("multiple-tags", [blocks(tag(desc) + tag("Different description."))], None),
            ("nested-tags", [blocks(tag(tag(desc)))], None),
            ("wrong-case-tags", [blocks("<NEW_DESCRIPTION>" + desc + "</NEW_DESCRIPTION>")], None),
            ("tag-attributes", [blocks('<new_description lang="en">' + desc + "</new_description>")], None),
            ("whitespace-broken-tags", [blocks("< new_description>" + desc + "</ new_description>")], None),
            ("whitespace-broken-long-no-retry", [blocks("< new_description>" + "x" * 1100 + "</ new_description>")], None),
            ("malformed-rewrite", [long, blocks("<new_description>" + desc)], None),
            ("multiple-rewrite", [long, blocks(tag(desc) + tag(desc))], None),
            ("malformed-long-no-retry", [blocks("<new_description>" + "x" * 1100)], None),
            ("no-text", [[SimpleNamespace(type="other")]], None),
        ]

        def read(path, *args, **kwargs):
            if path == Path("example/SKILL.md"):
                return "---\nname: example\ndescription: old\n---\nExample\n"
            if path == Path("eval.json"):
                return json.dumps({"description": "old", "results": [],
                                   "summary": {"passed": 0, "failed": 1, "total": 1}})
            raise AssertionError(path)

        argv = ["optimizer", "--skill-path", "example", "--eval-results", "eval.json",
                "--model", "offline-stub"]
        for name, replies, expected in cases:
            with self.subTest(name=name):
                create = mock.Mock(side_effect=[SimpleNamespace(content=r) for r in replies])
                sdk.Anthropic = lambda: SimpleNamespace(messages=SimpleNamespace(create=create))
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.object(Path, "read_text", read), mock.patch.object(
                    Path, "exists", lambda p: p == Path("example/SKILL.md")
                ), mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(
                    out
                ), contextlib.redirect_stderr(err):
                    if expected is None:
                        with self.assertRaises(SystemExit) as ex:
                            namespace["main"]()
                        self.assertEqual(ex.exception.code, 1)
                    else:
                        namespace["main"]()
                self.assertEqual(create.call_count, len(replies))
                if expected is None:
                    self.assertEqual(out.getvalue(), "")
                    self.assertIn("Error:", err.getvalue())
                    self.assertNotIn("Traceback", err.getvalue())
                else:
                    self.assertEqual(json.loads(out.getvalue())["description"], expected)
                    self.assertEqual(err.getvalue(), "")
