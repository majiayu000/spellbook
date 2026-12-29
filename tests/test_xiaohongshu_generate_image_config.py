import base64
import contextlib
import io
import json
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from unittest import mock
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "skills" / "xiaohongshu" / "scripts" / "generate_image.py"
TRACKED_ENV = [
    "ATLAS_API_KEY",
    "LLM_API_KEY",
    "ATLAS_API_BASE",
    "LLM_API_BASE",
    "XHS_ENV_FILE",
]


class StubRequestException(Exception):
    """Minimal requests exception type used by the config-only test loader."""


class StubTimeout(StubRequestException):
    """Minimal requests timeout type used by the config-only test loader."""


def build_requests_stub():
    requests_stub = types.ModuleType("requests")
    requests_stub.exceptions = types.SimpleNamespace(
        RequestException=StubRequestException,
        Timeout=StubTimeout,
    )
    return requests_stub


def load_script_module():
    spec = importlib.util.spec_from_file_location("generate_image_script", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    original_requests = sys.modules.get("requests")
    sys.modules["requests"] = build_requests_stub()
    try:
        spec.loader.exec_module(module)
    finally:
        if original_requests is None:
            sys.modules.pop("requests", None)
        else:
            sys.modules["requests"] = original_requests
    return module


class XiaohongshuGenerateImageConfigTests(unittest.TestCase):
    def setUp(self):
        self.module = load_script_module()
        self.original_env = {name: os.environ.get(name) for name in TRACKED_ENV}
        for name in TRACKED_ENV:
            os.environ.pop(name, None)

    def tearDown(self):
        for name in TRACKED_ENV:
            os.environ.pop(name, None)
            if self.original_env[name] is not None:
                os.environ[name] = self.original_env[name]

    def test_env_vars_are_used_without_env_file(self):
        os.environ["ATLAS_API_KEY"] = "atlas-key"
        os.environ["ATLAS_API_BASE"] = "https://atlas.example/v1"

        self.assertEqual(
            self.module.resolve_config(),
            ("atlas-key", "https://atlas.example/v1"),
        )

    def test_missing_credentials_do_not_read_implicit_env_file(self):
        with self.assertRaises(self.module.ConfigError) as context:
            self.module.resolve_config()

        self.assertIn("--env-file/XHS_ENV_FILE", str(context.exception))

    def test_explicit_env_file_is_loaded(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text(
                "LLM_API_KEY='filekey'\n"
                "LLM_API_BASE=https://file.example/v1 # local comment\n",
                encoding="utf-8",
            )

            self.assertEqual(
                self.module.resolve_config(str(env_path)),
                ("filekey", "https://file.example/v1"),
            )

    def test_xhs_env_file_is_loaded(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text("ATLAS_API_KEY=filekey\n", encoding="utf-8")
            os.environ["XHS_ENV_FILE"] = str(env_path)

            self.assertEqual(
                self.module.resolve_config(),
                ("filekey", self.module.DEFAULT_API_BASE),
            )

    def test_missing_explicit_env_file_fails_loudly(self):
        with self.assertRaises(self.module.ConfigError) as context:
            self.module.resolve_config("/tmp/xhs-missing-env-file")

        self.assertIn("配置文件不存在", str(context.exception))

    def test_missing_explicit_env_file_fails_even_when_env_vars_are_complete(self):
        os.environ["ATLAS_API_KEY"] = "atlas-key"
        os.environ["ATLAS_API_BASE"] = "https://atlas.example/v1"

        with tempfile.TemporaryDirectory() as tmpdir:
            missing_path = Path(tmpdir) / "missing.env"
            with self.assertRaises(self.module.ConfigError) as context:
                self.module.resolve_config(str(missing_path))

        self.assertIn("配置文件不存在", str(context.exception))



class XiaohongshuImageDeliveryTests(unittest.TestCase):
    # Synthetic 1x1 PNG. All transport and output file operations are mocked.
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg==")

    def run_delivery(self, outputs, downloads):
        module = load_script_module()
        post = types.SimpleNamespace(status_code=200, json=lambda: {"data": {"outputs": outputs}})
        responses = [types.SimpleNamespace(status_code=status, content=body) for status, body in downloads]
        target = mock.mock_open()
        with mock.patch.object(module, "get_config", return_value=("fixture", "https://lab.invalid")), \
             mock.patch.object(module.requests, "post", create=True, return_value=post), \
             mock.patch.object(module.requests, "get", create=True, side_effect=responses), \
             mock.patch.object(Path, "mkdir"), mock.patch.object(module, "open", target, create=True), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            try:
                with mock.patch.object(sys, "argv", ["generate_image.py", "fixture", "--output", "/synthetic"]):
                    module.main()
                code = 0
            except SystemExit as exc:
                code = exc.code
        report = json.loads(out.getvalue().splitlines()[-1])
        return code, report, target

    def test_unusable_download_does_not_create_a_png(self):
        for status, body in [(403, b"expired"), (500, self.png), (206, self.png), (200, b"<html>error</html>"), (200, b"")]:
            with self.subTest(status=status, size=len(body)):
                code, report, target = self.run_delivery(["https://assets.invalid/p"], [(status, body)])
                self.assertEqual((code, report["success"]), (1, False))
                target.assert_not_called()

    def test_later_valid_output_still_delivered(self):
        outputs = ["https://assets.invalid/missing", "https://assets.invalid/good"]
        code, report, target = self.run_delivery(outputs, [(404, b"not found"), (200, self.png)])
        self.assertEqual((code, report["success"], report["count"]), (0, True, 1))
        self.assertTrue(report["files"][0].endswith("_1_2.png"))
        target.return_value.write.assert_called_once_with(self.png)

    def test_inline_png_preserved(self):
        output = "data:image/png;base64," + base64.b64encode(self.png).decode("ascii")
        code, report, target = self.run_delivery([output], [])
        self.assertEqual((code, report["success"], report["count"]), (0, True, 1))
        target.return_value.write.assert_called_once_with(self.png)

if __name__ == "__main__":
    unittest.main()
