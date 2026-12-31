"""Surface ratios describe visible playback, not tolerated endpoint padding."""

import runpy
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/build-product-demo/scripts/validate_demo_plan.py"
validate_plan = runpy.run_path(str(SCRIPT))["validate_plan"]


def beat(beat_id, start, end, surface):
    title = surface == "title"
    return {
        "id": beat_id, "type": "title" if title else "normal",
        "start_seconds": start, "end_seconds": end,
        "claim": "Show the example result.",
        "visible_action": "Display the introductory card." if title else "Show the product response.",
        "audience_before": f"Before {beat_id}", "audience_after": f"After {beat_id}",
        "entry_state": f"Entry {beat_id}", "exit_state": f"Exit {beat_id}",
        "narration": "", "audio_intent": "Keep the proof clear.",
        "truth_mode": "title" if title else "live", "surface": surface,
        "events": [{"at_seconds": start + 0.1, "kind": "reveal" if title else "product_action",
                    "description": "Visible event."}],
        "evidence": [] if title else ["evidence/mock.json"], "cut_reason": "Reveal the next result.",
    }


def plan(beats, target):
    return {
        "schema_version": 2,
        "product": {"name": "Example", "repository": "synthetic", "revision": "fixture"},
        "audience": "Developers", "proof_proposition": "A visible result appears.",
        "reference_benchmark": "synthetic reference", "duration_seconds": 4,
        "max_information_gap_seconds": 5, "max_attention_gap_seconds": 5,
        "first_product_action_seconds": 1, "native_surface_target_ratio": target,
        "delivery": {"width": 1920, "height": 1080, "fps": 30, "container": "mp4",
                     "video_codec": "h264", "audio_codec": "aac", "duration_tolerance_seconds": 0.25},
        "truth_boundary": {"live": ["Synthetic fixture"], "deterministic": [],
                           "composite": [], "excluded": []},
        "beats": beats,
    }


class VisibleSurfaceRatioTests(unittest.TestCase):
    def test_tolerated_native_overrun_does_not_satisfy_target(self):
        for end in (4, 4.02, 4.04):
            with self.subTest(end=end):
                beats = [beat("intro", 0, 0.44, "title"), beat("proof", 0.44, end, "native")]
                self.assertEqual(validate_plan(plan(beats, 0.90)), [
                    "native surface ratio is 0.890, below target 0.900",
                ])

    def test_tolerated_title_overrun_does_not_create_explanatory_time(self):
        for end in (4, 4.02, 4.04):
            with self.subTest(end=end):
                beats = [beat("proof", 0, 3.22, "native"), beat("outro", 3.22, end, "title")]
                self.assertEqual(validate_plan(plan(beats, 0.80)), [])

    def test_in_playback_ratio_boundaries_are_preserved(self):
        for end in (4, 4.04):
            with self.subTest(end=end):
                beats = [beat("intro", 0, 0.44, "title"), beat("proof", 0.44, end, "native")]
                self.assertEqual(validate_plan(plan(beats, 0.89)), [])
                title_limit = [beat("proof", 0, 3.2, "native"), beat("outro", 3.2, end, "title")]
                self.assertTrue(any("explanatory surface ratio" in error
                                    for error in validate_plan(plan(title_limit, 0.80))))


if __name__ == "__main__":
    unittest.main()
