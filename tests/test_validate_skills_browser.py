import importlib.util
import json
import sys
from pathlib import Path, PureWindowsPath

import pytest


ROOT = Path(__file__).resolve().parents[1]
VALIDATE_SCRIPT = ROOT / "scripts" / "validate_skills.py"


def load_validate_skills():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        spec = importlib.util.spec_from_file_location(
            "validate_skills_browser_test", VALIDATE_SCRIPT
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(ROOT / "scripts"))
        sys.modules.pop("validate_skills_browser_test", None)


validate_skills = load_validate_skills()


def entry(name: str, description: str = "A useful skill"):
    return validate_skills.SkillEntry(
        install_name=name,
        path=f"skills/{name}/SKILL.md",
        format="directory",
        frontmatter={"description": description},
    )


def browser_template(block: str) -> str:
    return f"<html><head><title>Keep me</title></head><body>\n{block}\n<script>keep();</script>\n</body></html>\n"


def test_render_browser_document_replaces_only_the_generated_data_block():
    old_block = (
        f"{validate_skills.BROWSER_DATA_START}\n"
        "const SKILLS = [];\n"
        f"{validate_skills.BROWSER_DATA_END}"
    )
    original = browser_template(old_block)

    rendered = validate_skills.render_browser_document(original, [entry("alpha")])

    assert "<title>Keep me</title>" in rendered
    assert "<script>keep();</script>" in rendered
    assert '"name":"alpha"' in rendered
    assert rendered.count(validate_skills.BROWSER_DATA_START) == 1
    assert rendered.count(validate_skills.BROWSER_DATA_END) == 1


def test_render_browser_document_rejects_missing_or_duplicate_markers():
    with pytest.raises(ValueError, match="exactly one generated data block"):
        validate_skills.render_browser_document("<html></html>", [entry("alpha")])

    duplicate = browser_template(
        f"{validate_skills.BROWSER_DATA_START}\n"
        f"{validate_skills.BROWSER_DATA_END}\n"
        f"{validate_skills.BROWSER_DATA_START}\n"
        f"{validate_skills.BROWSER_DATA_END}"
    )
    with pytest.raises(ValueError, match="exactly one generated data block"):
        validate_skills.render_browser_document(duplicate, [entry("alpha")])

    reversed_markers = browser_template(
        f"{validate_skills.BROWSER_DATA_END}\n"
        f"{validate_skills.BROWSER_DATA_START}"
    )
    with pytest.raises(ValueError, match="ordered generated data block"):
        validate_skills.render_browser_document(reversed_markers, [entry("alpha")])


def test_render_browser_data_is_deterministic_and_uses_registry_fields():
    entries = [entry("beta", 'Use <beta> & "ship"'), entry("alpha")]

    first = validate_skills.render_browser_data_block(entries)
    second = validate_skills.render_browser_data_block(entries)

    assert first == second
    assert '"name":"beta"' in first
    assert '"description":"Use \\u003cbeta\\u003e \\u0026 \\"ship\\""' in first
    assert "</script>" not in first
    assert '"compatibility"' not in first
    assert '"format"' not in first


def test_browser_page_has_canonical_and_social_metadata():
    page = (ROOT / "docs" / "skills.html").read_text(encoding="utf-8")

    assert '<link rel="canonical" href="https://majiayu000.github.io/spellbook/skills.html">' in page
    assert '<meta property="og:url" content="https://majiayu000.github.io/spellbook/skills.html">' in page
    assert '<meta name="twitter:card" content="summary_large_image">' in page
    preview_url = "https://majiayu000.github.io/spellbook/assets/spellbook-preview.png"
    assert f'<meta property="og:image" content="{preview_url}">' in page
    assert f'<meta name="twitter:image" content="{preview_url}">' in page


def test_landing_counts_follow_catalog_size_without_rewriting_other_numbers():
    page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    original = len(validate_skills.discover_skills())
    updated = validate_skills.render_landing_counts(page, original + 1)

    assert f"{original + 1}<!--/skill-count--> cross-runtime skills" in updated
    assert updated.count("<!--skill-count-->") == 1
    with pytest.raises(ValueError, match="marker"):
        validate_skills.render_landing_counts(page + page, original)
    assert validate_skills.render_landing_counts(updated, original) == page


def test_landing_count_check_rejects_stale_or_missing_slots(tmp_path, monkeypatch):
    page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    landing = tmp_path / "index.html"
    monkeypatch.setattr(validate_skills, "LANDING_PAGE", landing)
    landing.write_text(page, encoding="utf-8")
    assert validate_skills.check_landing_counts(9999)
    landing.write_text(page.replace("<!--skill-count-->", "", 1), encoding="utf-8")
    assert "marker" in validate_skills.check_landing_counts(9999)[0]


def test_review_tiers_flow_into_docs_without_changing_install_metadata(tmp_path, monkeypatch):
    catalog = validate_skills
    entries = [entry("assessed"), entry("guide"), entry("new")]
    source = tmp_path / "reviews.json"
    monkeypatch.setattr(catalog, "REVIEWS_FILE", source)
    report = "evals/outcomes/pilot-2026-12-12.md"
    source.write_text(json.dumps({
        "assessed": {"tier": "Recommended", "note": "Use for <examples>", "evidence": [report]},
        "guide": {"tier": "Reference", "note": "Examples"},
    }), encoding="utf-8")
    reviewed = catalog.with_reviews(entries)
    assert catalog.registry_payload(entries) == catalog.registry_payload(reviewed)
    block = catalog.render_browser_data_block(reviewed)
    assert "<examples>" not in block
    rows = json.loads(block.split("const SKILLS = ")[1].split(";\n")[0])
    assert [item["review"]["tier"] for item in rows] == ["Recommended", "Reference", "Experimental"]
    assert rows[0]["review"]["evidence"] == [report]
    rendered = catalog.render_registry_doc(reviewed)
    records = [line.split("|") for line in rendered.splitlines() if line.startswith("| `")]
    assert {row[1].strip(): row[-2].strip() for row in records} == {
        "`assessed`": "Recommended", "`guide`": "Reference", "`new`": "Experimental"
    }


@pytest.mark.parametrize("change", [
    {"tier": "Unverified"},
    {"tier": "Recommended"},
    {"tier": "Recommended", "evidence": []},
    {"note": "   "},
    {"evidence": "docs/showcase.md"},
    {"origin": "https://example.org/fake.md"},
    {"evidence": ["../unsafe.md"]},
    {"evidence": ["docs/missing-report.md"]},
    {"evidence": ["docs/../README.md"]},
    {"extra": "typo"},
])
def test_reject_invalid_skill_review(tmp_path, monkeypatch, change):
    catalog = validate_skills
    source = tmp_path / "reviews.json"
    monkeypatch.setattr(catalog, "REVIEWS_FILE", source)
    review = {"tier": "Experimental", "note": "Review pending", **change}
    source.write_text(json.dumps({"alpha": review}), encoding="utf-8")
    with pytest.raises(ValueError):
        catalog.with_reviews([entry("alpha")])


def test_review_cannot_silently_survive_removing_a_skill(tmp_path, monkeypatch):
    source = tmp_path / "reviews.json"
    monkeypatch.setattr(validate_skills, "REVIEWS_FILE", source)
    source.write_text('{"old": {"tier": "Reference", "note": "A guide"}}', encoding="utf-8")
    with pytest.raises(ValueError, match="old"):
        validate_skills.with_reviews([entry("other")])


def test_discovery_emits_portable_catalog_paths(monkeypatch):
    class WindowsFixture(PureWindowsPath):
        def iterdir(self):
            return iter((self / "alpha",))

        def is_dir(self):
            return self.name == "alpha"

        def exists(self):
            return self.name == "SKILL.md"

        def glob(self, pattern):
            assert pattern == "*.SKILL.md"
            return iter((self / "beta.SKILL.md",))

    root = WindowsFixture("C:/checkout")
    monkeypatch.setattr(validate_skills, "ROOT", root)
    monkeypatch.setattr(validate_skills, "SKILLS_DIR", root / "skills")
    monkeypatch.setattr(validate_skills, "parse_frontmatter", lambda path: ({}, []))
    assert [entry.path for entry in validate_skills.discover_skills()] == [
        "skills/alpha/SKILL.md",
        "skills/beta.SKILL.md",
    ]
