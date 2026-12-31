"""Report distinct native agent identities within each synthetic run."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/threads/scripts/analyze_run_log.py"


def evidence(identity, **overrides):
    return {
        "lane_id": "synthetic-lane",
        "spawn_tool": "multi_agent_v1.spawn_agent",
        "agent_id_or_thread_id": identity,
        "result_collected": True,
        "wait_evidence": "synthetic wait",
        "close_evidence": "synthetic close",
        **overrides,
    }


class ThreadsSpawnIdentityCountTests(unittest.TestCase):
    def summary(self, records, output):
        # Never allow the analyzer to resolve its default local history path.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.jsonl"
            path.write_text(
                "".join(json.dumps(record) + "\n" for record in records), encoding="utf-8"
            )
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "--path", str(path), "--format", output],
                capture_output=True, text=True, timeout=10,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_duplicate_evidence_and_id_aliases_do_not_inflate_count(self):
        first = evidence("agent-A")
        records = [{
            "native_thread_evidence": {"spawned_agents": [
                first,
                dict(first),
                evidence(" agent-A ", lane_id="second-lane"),
                evidence(None, tool_agent_id="agent-A"),
                evidence("agent-B"),
                evidence("Agent-A"),
                evidence("agent-invalid", result_collected=False),
            ]}
        }]
        report = json.loads(self.summary(records, "json"))
        self.assertEqual(report["native_spawn_evidence"]["runs_with_spawned_agents"], 1)
        self.assertEqual(report["native_spawn_evidence"]["spawned_agents_total"], 3)
        text = self.summary(records, "text")
        self.assertIn("spawned_agents_total: 3\n", text)

    def test_same_identity_in_distinct_runs_retains_per_run_count(self):
        first = {"native_thread_evidence": {"spawned_agents": [evidence("agent-A")]}}
        second = {"thread_dispatch_gate": {
            "native_thread_evidence": {"spawned_agents": [
                evidence(None, tool_agent_id="agent-A"),
                evidence("agent-A"),
                evidence("agent-B"),
            ]}
        }}
        empty = {"native_thread_evidence": {"spawned_agents": [evidence("agent-X", result_collected=False)]}}
        report = json.loads(self.summary([first, second, empty], "json"))
        self.assertEqual(report["records_total"], 3)
        self.assertEqual(report["native_spawn_evidence"]["runs_with_spawned_agents"], 2)
        self.assertEqual(report["native_spawn_evidence"]["spawned_agents_total"], 3)


if __name__ == "__main__":
    unittest.main()
