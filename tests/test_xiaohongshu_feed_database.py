import errno
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/xiaohongshu/scripts/feed_database.py"


class FeedDatabaseCountsTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.db = Path(self.workspace.name) / "database/feeds.json"

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.workspace.name,
            text=True, capture_output=True, check=False,
        )

    def add(self, **fields):
        return self.cli("add", json.dumps({"feed_id": "fixture", "title": "sample", **fields}))

    def test_invalid_insert_does_not_create_database(self):
        for field, value in (("likes", "42"), ("favorites", None), ("comments", True),
                             ("likes", 1.5), ("favorites", -1)):
            with self.subTest(field=field, value=value):
                result = self.add(**{field: value})
                self.assertNotEqual(result.returncode, 0)
                error = json.loads(result.stdout)
                self.assertFalse(error["success"])
                self.assertIn(field, error["error"])
                self.assertFalse(self.db.exists())

    def test_rejected_update_preserves_entry_and_analysis(self):
        self.assertEqual(self.add(likes=4, favorites=2, comments=0).returncode, 0)
        before = self.db.read_bytes()
        result = self.add(likes="unknown")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.db.read_bytes(), before)
        listed = self.cli("list", "--min-likes", "4")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(json.loads(listed.stdout)["feeds"][0]["likes"], 4)
        analyzed = self.cli("analyze")
        self.assertEqual(analyzed.returncode, 0, analyzed.stderr)
        self.assertEqual(json.loads(analyzed.stdout)["engagement"]["avg_fav_like_ratio"], 0.5)

    def test_invalid_feed_ids_are_rejected_without_changes(self):
        self.assertEqual(self.add(feed_id="001").returncode, 0)
        before = self.db.read_bytes()
        for value in (1, True, None, [], {}, "", " \t", "a\0b"):
            with self.subTest(value=value):
                result = self.add(feed_id=value)
                self.assertEqual(result.returncode, 1)
                error = json.loads(result.stdout)
                self.assertFalse(error["success"])
                self.assertIn("feed_id", error["error"])
                self.assertEqual(self.db.read_bytes(), before)

    def test_numeric_looking_feed_ids_round_trip_as_distinct_strings(self):
        self.assertEqual(self.add(feed_id="001", title="first").returncode, 0)
        self.assertEqual(self.add(feed_id="1", title="second").returncode, 0)
        update = self.add(feed_id="001", title="updated")
        self.assertEqual(json.loads(update.stdout)["action"], "updated")
        self.assertEqual(json.loads(self.cli("get", "001").stdout)["title"], "updated")
        self.assertEqual(json.loads(self.cli("delete", "001").stdout)["deleted"], 1)
        self.assertEqual(json.loads(self.cli("get", "1").stdout)["title"], "second")

    def test_invalid_labels_do_not_create_database(self):
        result = self.add(analysis={"key_elements": "代码示例"})
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("key_elements", json.loads(result.stdout)["error"])
        self.assertFalse(self.db.exists())

    def test_rejected_analysis_labels_leave_saved_feed_unchanged(self):
        analysis = {"tags_used": ["AI编程", "设计"], "key_elements": ["降噪", "代码示例"]}
        self.assertEqual(self.add(analysis=analysis).returncode, 0)
        before = self.db.read_bytes()
        for fields, name in (({"tags_used": "AI编程"}, "tags_used"),
                             ({"key_elements": [["nested"]]}, "key_elements"),
                             ({"tags_used": {"tag": 1}}, "tags_used"),
                             ({"key_elements": None}, "key_elements"),
                             (None, "analysis")):
            with self.subTest(fields=fields):
                result = self.add(analysis=fields)
                self.assertEqual(result.returncode, 1, result.stdout)
                error = json.loads(result.stdout)
                self.assertFalse(error["success"])
                self.assertIn(name, error["error"])
                self.assertEqual(self.db.read_bytes(), before)
        second = self.add(feed_id="second", analysis={"tags_used": ["AI编程"], "key_elements": []})
        self.assertEqual(second.returncode, 0, second.stderr)
        result = self.cli("analyze")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["top_tags"], {"AI编程": 2, "设计": 1})
        self.assertEqual(report["top_elements"], {"降噪": 1, "代码示例": 1})

    def test_legacy_invalid_labels_do_not_produce_partial_insights(self):
        self.db.parent.mkdir()
        self.db.write_text(json.dumps({"feeds": [
            {"feed_id": "old", "title": "sample", "analysis": {"tags_used": "AI编程"}},
        ]}), encoding="utf-8")
        before = self.db.read_bytes()
        result = self.cli("analyze")
        self.assertEqual(result.returncode, 1)
        error = json.loads(result.stdout)
        self.assertEqual(error["feed_id"], "old")
        self.assertIn("tags_used", error["error"])
        self.assertNotIn("top_tags", error)
        self.assertFalse(self.db.with_name("summary.md").exists())
        self.assertEqual(self.db.read_bytes(), before)

    def test_interrupted_save_keeps_last_complete_database(self):
        self.assertEqual(self.add(likes=4).returncode, 0)
        before = self.db.read_bytes()
        save = runpy.run_path(str(SCRIPT))["_save_db"]
        def partial_dump(data, handle, **kwargs):
            handle.write('{"feeds":')
            raise OSError(errno.ENOSPC, "simulated full disk")

        with patch.dict(save.__globals__, DB_DIR=self.db.parent, DB_FILE=self.db):
            with patch.object(json, "dump", side_effect=partial_dump):
                with self.assertRaises(OSError) as raised:
                    save({"feeds": []})
        self.assertEqual(raised.exception.errno, errno.ENOSPC)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.db.parent.iterdir()), [self.db])
        result = self.cli("get", "fixture")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["likes"], 4)

    def test_no_positive_likes_means_ratio_is_unavailable(self):
        self.assertEqual(self.add(likes=0, favorites=4).returncode, 0)
        result = self.cli("analyze")
        self.assertEqual(result.returncode, 0, result.stderr)
        engagement = json.loads(result.stdout)["engagement"]
        self.assertIsNone(engagement["avg_fav_like_ratio"])
        self.assertEqual(engagement["avg_favorites"], 4)
        report = self.db.with_name("summary.md").read_text(encoding="utf-8")
        self.assertIn("| 收藏/赞比 | 不适用（无点赞数大于 0 的笔记） |", report)

    def test_zero_measured_ratio_stays_numeric(self):
        self.assertEqual(self.add(likes=8, favorites=0).returncode, 0)
        self.assertEqual(self.add(feed_id="skipped", likes=0, favorites=3).returncode, 0)
        result = self.cli("analyze")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["engagement"]["avg_fav_like_ratio"], 0.0)
        report = self.db.with_name("summary.md").read_text(encoding="utf-8")
        self.assertIn("| 收藏/赞比 | 0.0 |", report)

    def test_counts_remain_optional(self):
        result = self.add()
        self.assertEqual(result.returncode, 0, result.stderr)
        listed = self.cli("list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(json.loads(listed.stdout)["feeds"][0]["likes"], 0)


if __name__ == "__main__":
    unittest.main()
