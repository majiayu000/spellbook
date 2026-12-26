"""Check local navigation from nested skill reference See Also lists."""

import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest


ROOT = Path(__file__).resolve().parents[1]
BULLET_LINK = re.compile(r"^- \[([^\]]+)\]\(([^()\s]+)\)(?: .*)?$")


def see_also_links():
    # Only check actual navigation bullets, not illustrative paths elsewhere
    # in skill documentation, templates, or fenced examples.
    sources = list((ROOT / "skills").glob("*/reference/extended.md"))
    sources.extend((ROOT / "plugins" / "spellbook-ui" / "skills").glob("*/reference/extended.md"))
    for source in sorted(sources):
        active = False
        fence = ""
        for line_number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
            marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
            if marker:
                token, remainder = marker.groups()
                if not fence:
                    fence = token
                elif token[0] == fence[0] and len(token) >= len(fence) and not remainder.strip():
                    fence = ""
                continue
            if fence:
                continue
            if re.match(r"^#{1,2} ", line):
                active = line == "## See Also"
                continue
            if not active:
                continue
            match = BULLET_LINK.fullmatch(line)
            if match:
                _, href = match.groups()
                url = urlsplit(href)
                if url.scheme or url.netloc or not url.path:
                    continue
                yield pytest.param(source, line_number, href, id=f"{source.relative_to(ROOT)}:{line_number}")


@pytest.mark.parametrize(("source", "line_number", "href"), list(see_also_links()))
def test_local_see_also_link_resolves_within_skill(source, line_number, href):
    # A relative href starts at the containing reference document, not SKILL.md.
    target = (source.parent / unquote(urlsplit(href).path)).resolve()
    skill = source.parent.parent.resolve()
    assert target.is_relative_to(skill) and target.is_file(), (
        f"{source.relative_to(ROOT)}:{line_number}: unresolved local href {href!r}"
    )
