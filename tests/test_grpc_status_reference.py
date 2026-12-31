import importlib.util
import re
import unittest
from pathlib import Path


REFERENCE = Path(__file__).resolve().parents[1] / "skills/api-design/reference/grpc.md"


@unittest.skipUnless(importlib.util.find_spec("grpc"), "grpcio required")
class GrpcStatusReferenceTests(unittest.TestCase):
    def test_status_table_matches_the_complete_runtime_enum(self):
        import grpc

        section = REFERENCE.read_text(encoding="utf-8").split(
            "### Standard Status Codes\n", 1
        )[1].split("\n### ", 1)[0]
        documented = [
            (int(number), name)
            for number, name in re.findall(
                r"^\|\s*(\d+)\s*\|\s*([A-Z_]+)\s*\|[^|\n]+\|$",
                section,
                re.MULTILINE,
            )
        ]
        expected = sorted((code.value[0], code.name) for code in grpc.StatusCode)
        self.assertEqual(documented, expected)


if __name__ == "__main__":
    unittest.main()
