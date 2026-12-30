"""Round-trip embedded review data through an HTML parser, without a browser."""

import json
import runpy
import unittest
from html.parser import HTMLParser
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/generate_review.py"


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inline = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == "script" and not any(name == "src" for name, _ in attrs):
            self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.current is not None:
            self.inline.append("".join(self.current))
            self.current = None


class EmbeddedReviewDataTests(unittest.TestCase):
    def roundtrip(self, text):
        render = runpy.run_path(str(SCRIPT))["generate_html"]
        runs = [{"id": "case", "prompt": text, "outputs": [
            {"name": "page.html", "type": "text", "content": text}
        ]}]
        previous = {"case": {"feedback": text, "outputs": runs[0]["outputs"]}}
        benchmark = {"label": text}
        document = render(runs, text, previous, benchmark)
        parser = Scripts()
        parser.feed(document)
        parser.close()
        self.assertEqual(len(parser.inline), 1)
        script = parser.inline[0]
        payload = script.split("const EMBEDDED_DATA = ", 1)[1]
        data, end = json.JSONDecoder().raw_decode(payload)
        self.assertTrue(payload[end:].startswith(";"))
        self.assertIn("const previousCompletedWithoutComment", script)
        self.assertEqual(data["skill_name"], text)
        self.assertEqual(data["runs"], runs)
        self.assertEqual(data["previous_feedback"], {"case": text})
        self.assertEqual(data["previous_outputs"], {"case": runs[0]["outputs"]})
        self.assertEqual(data["benchmark"], benchmark)

    def test_html_artifacts_do_not_end_the_review_script(self):
        for text in (
            "<html><body><script>/* example */</script></body></html>",
            "Sample </ScRiPt> text",
            "Sample </script > text",
            "<!-- example -->",
        ):
            with self.subTest(text=text):
                self.roundtrip(text)

    def test_json_escapes_and_unicode_round_trip(self):
        self.roundtrip('  Quotes " and backslash \\ and café <b>text</b> & literal \\u003c')


if __name__ == "__main__":
    unittest.main()
