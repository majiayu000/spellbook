"""Replacing a signed-off character must leave every other byte of the film alone."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "skills/code-film/scripts/use_character.py"
START = b"/* ========== CHARACTER: original */"
END = b"/* ========== WORLD HELPERS ========== */"


class CharacterInstallTests(unittest.TestCase):
    def test_only_the_character_section_changes(self):
        for title, previous_eol, head_eol, tail_eol, char_eol in (
            ("lf", b"\n", b"\n", b"\n", b"\n"),
            ("crlf", b"\r\n", b"\r\n", b"\r\n", b"\r\n"),
            ("mixed film and character", b"\r\n", b"\n", b"\r\n", b"\n"),
            ("input with different endings", b"\n", b"\n", b"\n", b"\r\n"),
            ("cr", b"\r", b"\r", b"\r", b"\r"),
        ):
            with self.subTest(title=title), tempfile.TemporaryDirectory() as directory:
                film = Path(directory) / "film.html"
                character = Path(directory) / "character.js"
                prefix = b"<!doctype html>" + head_eol + b"<script>" + head_eol
                suffix = END + tail_eol + b"world();" + tail_eol + b"</script>"
                source = b"/* ========== CHARACTER: new */" + char_eol + b"hero();"
                film.write_bytes(prefix + START + previous_eol + b"old();" + previous_eol + suffix)
                character.write_bytes(source)
                for _ in range(2):
                    result = subprocess.run(
                        [sys.executable, str(SCRIPT), str(character), str(film)],
                        capture_output=True, check=False, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(film.read_bytes(), prefix + source + previous_eol + suffix)
                    self.assertEqual(character.read_bytes(), source)


    def test_invalid_film_markers_do_not_modify_existing_files(self):
        for title, original in (
            ("reversed", END + b"\nworld();\n" + START),
            ("duplicate character", START + b"\n" + START + b"\n" + END),
            ("duplicate world", START + b"\n" + END + b"\n" + END),
            ("missing character", END + b"\nworld();"),
            ("missing world", START + b"\nold();"),
        ):
            with self.subTest(title=title), tempfile.TemporaryDirectory() as directory:
                film = Path(directory) / "film.html"
                character = Path(directory) / "character.js"
                source = b"/* ========== CHARACTER: new */\nhero();"
                film.write_bytes(original)
                character.write_bytes(source)
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), str(character), str(film)],
                    capture_output=True, check=False, timeout=10,
                )
                self.assertEqual(film.read_bytes(), original, title)
                self.assertEqual(character.read_bytes(), source, title)
                self.assertNotEqual(result.returncode, 0, title)
                self.assertEqual(result.stdout, b"")
                self.assertIn(b"marker", result.stderr)
                self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
