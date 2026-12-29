"""Exercise review-server startup without opening sockets, browsers, or signaling processes."""

import io
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/skill-creator/eval-viewer/generate_review.py"


class ReviewServerPortTests(unittest.TestCase):
    def start(self, requested, actual, *, busy=False):
        main = runpy.run_path(str(SCRIPT))["main"]
        server = Mock(server_address=("127.0.0.1", actual))
        replies = [OSError("port in use"), server] if busy else [server]
        bind = Mock(side_effect=replies)
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["viewer", "fixture", "--port", str(requested)]),
            patch.object(Path, "resolve", autospec=True, side_effect=lambda path: path),
            patch.object(Path, "is_dir", return_value=True),
            patch.dict(main.__globals__, find_runs=Mock(return_value=[{}]), HTTPServer=bind),
            patch("subprocess.run", return_value=SimpleNamespace(stdout="42\n" if busy else "")),
            patch("os.kill") as signal_process,
            patch("time.sleep"),
            patch("webbrowser.open") as browser,
            redirect_stdout(output),
        ):
            main()
        signal_process.assert_not_called()
        expected = [("127.0.0.1", requested)]
        if busy:
            expected.append(("127.0.0.1", 0))
        self.assertEqual([call.args[0] for call in bind.call_args_list], expected)
        url = f"http://localhost:{actual}"
        browser.assert_called_once_with(url)
        self.assertIn(url, output.getvalue())
        server.serve_forever.assert_called_once_with()

    def test_busy_port_falls_back_without_signaling_its_owner(self):
        self.start(3117, 49152, busy=True)

    def test_free_requested_port_is_used_directly(self):
        self.start(3117, 3117)

    def test_explicit_zero_opens_the_port_chosen_by_the_os(self):
        self.start(0, 49152)
