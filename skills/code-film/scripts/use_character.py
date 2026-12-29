#!/usr/bin/env python3
"""Put a signed-off character into a film: replaces the CHARACTER section of the HTML.
Usage: python3 use_character.py <character.js> <film.html>
"""
import sys
from pathlib import Path

char, film = Path(sys.argv[1]), Path(sys.argv[2])
html = film.read_bytes()
start, end = html.index(b"/* ========== CHARACTER"), html.index(b"/* ========== WORLD HELPERS")
# Keep the film's separator at the splice; do not normalize unrelated lines.
separator = next((eol for eol in (b"\r\n", b"\r") if html.endswith(eol, 0, end)), b"\n")
film.write_bytes(html[:start] + char.read_bytes() + separator + html[end:])
print("character set in", film)
