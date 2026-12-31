"""The API-design template must advertise the RFC Problem Details media type."""

import unittest
from pathlib import Path

import yaml


TEMPLATE = Path(__file__).resolve().parents[1] / "skills/api-design/templates/openapi/openapi.yaml"


class OpenApiProblemDetailsTests(unittest.TestCase):
    def setUp(self):
        self.document = yaml.safe_load(TEMPLATE.read_text(encoding="utf-8"))

    def operations(self):
        for path, methods in self.document["paths"].items():
            for method, operation in methods.items():
                if isinstance(operation, dict) and "responses" in operation:
                    yield path, method, operation

    def test_referenced_error_responses_advertise_problem_details(self):
        responses = self.document["components"]["responses"]
        seen = set()
        for path, method, operation in self.operations():
            for status, response in operation["responses"].items():
                if int(status) < 400:
                    continue
                with self.subTest(path=path, method=method, status=status):
                    name = response["$ref"].removeprefix("#/components/responses/")
                    seen.add(name)
                    content = responses[name]["content"]
                    self.assertEqual(set(content), {"application/problem+json"})
                    problem = content["application/problem+json"]
                    self.assertEqual(problem["schema"]["$ref"], "#/components/schemas/Error")
                    self.assertEqual(problem["example"]["status"], int(status))
        self.assertEqual(seen, set(responses))

    def test_successful_responses_and_requests_keep_ordinary_json(self):
        requests = 0
        successes = 0
        for path, method, operation in self.operations():
            if "requestBody" in operation:
                requests += 1
                self.assertEqual(set(operation["requestBody"]["content"]), {"application/json"})
            for status, response in operation["responses"].items():
                if int(status) < 400:
                    successes += 1
                    if status == "204":
                        self.assertNotIn("content", response)
                    else:
                        self.assertEqual(set(response["content"]), {"application/json"})
        self.assertGreater(requests, 0)
        self.assertGreater(successes, 0)
