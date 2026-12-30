#!/usr/bin/env python3
"""Validate Spellbook skill metadata and generated registry files."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path

from skill_artifact_checks import (
    local_support_references,
    skill_markdown_body,
    unresolved_placeholder_tokens,
)
import skill_frontmatter
from runtime_compatibility import compatibility_object, validate_compatibility
from skill_dependency_checks import validate_script_dependencies
from skill_path_safety import UnsafePathError, safe_kebab_name, safe_output_path


ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / "skills"
REGISTRY_JSON = ROOT / "registry" / "skills.json"
REGISTRY_DOC = ROOT / "docs" / "skill-registry.md"
TAGS_JSON = ROOT / "registry" / "tags.json"
REVIEWS_FILE = ROOT / "registry" / "skill_reviews.json"
TAG_OVERRIDES_FILE = ROOT / "registry" / "tag_overrides.yml"
LANDING_PAGE = ROOT / "docs" / "index.html"
SKILL_BROWSER = ROOT / "docs" / "skills.html"
BROWSER_DATA_START = "/* registry-data:start */"
BROWSER_DATA_END = "/* registry-data:end */"

ALLOWED_FRONTMATTER_KEYS = {
    "name",
    "description",
    "license",
    "allowed-tools",
    "metadata",
    "compatibility",
}
CATEGORY_BY_NAME = {
    # Development architecture
    "typescript-project": "Development Architecture",
    "python-project": "Development Architecture",
    "rust-project": "Development Architecture",
    "golang-web": "Development Architecture",
    "zig-project": "Development Architecture",
    "harmonyos-app": "Development Architecture",
    "architecture-foundation": "Development Architecture",
    "architecture-research": "Development Architecture",
    "dev-architecture-playbook": "Development Architecture",
    "elegant-architecture": "Development Architecture",
    "rust-best-practices": "Development Architecture",
    "react-best-practices": "Development Architecture",
    "react-hooks-best-practices": "Development Architecture",
    # Product lifecycle
    "product-discovery": "Product Lifecycle",
    "prd-master": "Product Lifecycle",
    "technical-spec": "Product Lifecycle",
    "product-analytics": "Product Lifecycle",
    "metric-reconciliation": "Product Lifecycle",
    "product-manager-toolkit": "Product Lifecycle",
    "product-ux-expert": "Product Lifecycle",
    "idea-to-product": "Product Lifecycle",
    "idea-team": "Product Lifecycle",
    "idea-research": "Product Lifecycle",
    "idea-devils-advocate": "Product Lifecycle",
    "idea-analogist": "Product Lifecycle",
    # API and backend
    "api-design": "API & Backend",
    "auth-security": "API & Backend",
    "database-patterns": "API & Backend",
    "data-contract-migrations": "API & Backend",
    "structured-logging-lite": "API & Backend",
    # Delivery workflow
    "agent-qa-testing": "Delivery Workflow",
    "app-user-story-qa": "Delivery Workflow",
    "codebase-audit": "Delivery Workflow",
    "loop-close": "Delivery Workflow",
    "contribution-architect": "Delivery Workflow",
    "contributor": "Delivery Workflow",
    "npm-supply-chain-check": "Delivery Workflow",
    "project-health-auditor": "Delivery Workflow",
    "repo-scaffold": "Delivery Workflow",
    "security-threat-model": "Delivery Workflow",
    "systematic-debugging": "Delivery Workflow",
    "test-driven-development": "Delivery Workflow",
    "comprehensive-testing": "Delivery Workflow",
    "vibeguard": "Delivery Workflow",
    "git-commit-smart": "Delivery Workflow",
    "push-all": "Delivery Workflow",
    "devops-excellence": "Operations & Deploy",
    "observability-sre": "Operations & Deploy",
    "release-engineering": "Operations & Deploy",
    # UI and frontend
    "app-ui-design": "UI/UX & Frontend",
    "css-debug": "UI/UX & Frontend",
    "figma-to-code": "UI/UX & Frontend",
    "figma-to-react": "UI/UX & Frontend",
    "frontend-design": "UI/UX & Frontend",
    "illustrated-gallery": "UI/UX & Frontend",
    "ascii-backdrop": "UI/UX & Frontend",
    "code-built-3d": "UI/UX & Frontend",
    "form-motion": "UI/UX & Frontend",
    "hud-interface": "UI/UX & Frontend",
    "playwright-automation": "UI/UX & Frontend",
    "ui-designer": "UI/UX & Frontend",
    "ui-design-system": "UI/UX & Frontend",
    "ui-ux-pro-max": "UI/UX & Frontend",
    "web-asset-generator": "UI/UX & Frontend",
    "web-artifacts-builder": "UI/UX & Frontend",
    # AI and agent workflows
    "agentsmd-scaffold": "AI & Agent Workflow",
    "agentsmd-optimize": "AI & Agent Workflow",
    "ask-opencli": "AI & Agent Workflow",
    "flowguard": "AI & Agent Workflow",
    "brainstorming": "AI & Agent Workflow",
    "capability-distill": "AI & Agent Workflow",
    "codex": "AI & Agent Workflow",
    "codex-agent": "AI & Agent Workflow",
    "codex-fluent": "AI & Agent Workflow",
    "codex-log-guard": "Operations & Deploy",
    "config-secrets-environments": "Operations & Deploy",
    "codex-retrospective": "AI & Agent Workflow",
    "model-inference-optimize": "AI & Agent Workflow",
    "multi-ai-research": "AI & Agent Workflow",
    "multi-model-orchestrator": "AI & Agent Workflow",
    "sol-luna-router": "AI & Agent Workflow",
    "repo-agent-context-audit": "AI & Agent Workflow",
    "review-agent-harness": "AI & Agent Workflow",
    "agentsmd-scaffold": "AI & Agent Workflow",
    "review-gate": "AI & Agent Workflow",
    "skill-creator": "AI & Agent Workflow",
    "skill-audit": "AI & Agent Workflow",
    "skill-checkup": "AI & Agent Workflow",
    "skill-ecosystem-doctor": "AI & Agent Workflow",
    "skill-lifeguard": "AI & Agent Workflow",
    "skill-usage-stats": "AI & Agent Workflow",
    "strategic-compact": "AI & Agent Workflow",
    "threads": "AI & Agent Workflow",
    # Operations
    "clash-doctor": "Operations & Deploy",
    "clash-routes": "Operations & Deploy",
    "ip-check": "Operations & Deploy",
    "cliproxy-newapi-stack": "Operations & Deploy",
    "disk-cleaner": "Operations & Deploy",
    "gemma4-local-deploy": "Operations & Deploy",
    "gpu-use": "Operations & Deploy",
    "incident-slo-runbook": "Operations & Deploy",
    "optimize-network": "Operations & Deploy",
    "performance-capacity": "Operations & Deploy",
    "rustdesk-doctor": "Operations & Deploy",
    "server-security": "Operations & Deploy",
    "system-doctor": "Operations & Deploy",
    "vscode-doctor": "Operations & Deploy",
    # Content and reporting
    "blender-editable-3d": "Content & Research",
    "blender-reference-to-3d": "Content & Research",
    "build-product-demo": "Content & Research",
    "github-trending": "Content & Research",
    "humanizer": "Content & Research",
    "slides": "Content & Research",
    "trip-planner": "Content & Research",
    "avoidance-coach": "Content & Research",
    "weekly": "Content & Research",
    "xray": "Content & Research",
    "xiaohongshu": "Content & Research",
    "xiaohongshu-netfeel-guardian": "Content & Research",
    "code-film": "Content & Research",
    "motion-stack": "Content & Research",
    "repo-film": "Content & Research",
}


# Tag extraction: curated keyword -> tag mapping. Each keyword is matched as a
# whole word against the lower-cased name + description. Word boundaries are
# defined as any non-alphanumeric character (including whitespace, punctuation,
# and the start/end of string). This avoids false positives like "guide" -> "ui".
# Tags stay coarse and stable so the search index is predictable.
TAG_KEYWORDS: dict[str, tuple[str, ...]] = {
    # Languages and runtimes
    "rust": ("rust", "cargo"),
    "python": ("python", "pytest", "uv"),
    "typescript": ("typescript", "ts", "tsx", "tsc"),
    "javascript": ("javascript", "js", "node.js", "nodejs"),
    "go": ("golang", "go"),
    "zig": ("zig",),
    "react": ("react", "next.js", "nextjs"),
    "harmonyos": ("harmonyos", "arkts", "arkui"),
    # Domains
    "frontend": ("frontend", "ui", "css", "tailwind", "html"),
    "backend": ("backend", "api", "rest", "graphql", "grpc"),
    "database": ("database", "postgres", "redis", "sqlite", "sql"),
    "auth": ("auth", "oauth", "jwt", "rbac"),
    "devops": ("devops", "kubernetes", "docker", "ci/cd", "github actions", "terraform"),
    "observability": ("observability", "logging", "tracing", "metric", "prometheus", "grafana"),
    "testing": ("testing", "tdd", "pytest", "jest", "vitest"),
    "security": ("security", "vulnerability", "cve"),
    "performance": ("performance", "optimization"),
    # Workflow style
    "code-review": ("review", "pull request"),
    "debugging": ("debug", "diagnose"),
    "refactoring": ("refactor",),
    "architecture": ("architecture", "system design"),
    "documentation": ("document", "prd", "rfc", "adr"),
    # AI workflows
    "agent": ("agent", "auto-run-agent", "subagent", "orchestrator"),
    "multi-ai": ("multi-ai", "grok", "gemini", "openai"),
    "mcp": ("mcp", "model context protocol"),
    "prompt": ("prompt",),
    "browser": ("browser", "playwright", "chrome", "puppeteer"),
    # Product
    "product-management": ("rice", "moscow", "jtbd", "kano"),
    "ux": ("ux", "wcag", "accessibility"),
    "design-system": ("figma",),
    # Operations
    "proxy": ("proxy", "clash", "mihomo", "vpn"),
    "deploy": ("deploy", "vps"),
    "system": ("disk", "cpu", "memory"),
    # Content
    "content": ("video", "youtube", "xiaohongshu", "wallpaper", "music"),
    "writing": ("blog", "humanize"),
}


_CJK_RE = re.compile(r"[一-鿿]")
_ASCII_LETTER_RE = re.compile(r"[A-Za-z]")


def detect_language(text: str) -> str:
    """Detect the natural language of a description. Returns 'zh', 'en', or 'mixed'."""
    if not isinstance(text, str) or not text:
        return "en"
    has_cjk = bool(_CJK_RE.search(text))
    has_latin = bool(_ASCII_LETTER_RE.search(text))
    if has_cjk and has_latin:
        # Treat predominantly-Chinese descriptions with stray English brand names as zh.
        cjk_count = len(_CJK_RE.findall(text))
        latin_count = len(_ASCII_LETTER_RE.findall(text))
        if cjk_count >= latin_count // 3:
            return "zh"
        return "mixed"
    if has_cjk:
        return "zh"
    return "en"


def load_tag_overrides() -> dict[str, list[str]]:
    """Load manual per-skill tag overrides. Returns {} when the file is missing
    or PyYAML is unavailable. The override file must be a YAML mapping of
    skill-name -> list-of-tags.
    """
    if not TAG_OVERRIDES_FILE.exists():
        return {}
    text = TAG_OVERRIDES_FILE.read_text(encoding="utf-8")
    if yaml is None:
        # Without PyYAML we cannot safely parse arbitrary YAML; treat as empty
        # rather than guess. CI installs PyYAML so the production path is covered.
        return {}
    try:
        loaded = yaml.safe_load(text) or {}
    except yaml.YAMLError:
        return {}
    if not isinstance(loaded, dict):
        return {}
    overrides: dict[str, list[str]] = {}
    for key, value in loaded.items():
        if not isinstance(key, str):
            continue
        if isinstance(value, list):
            overrides[key] = [str(item).strip() for item in value if str(item).strip()]
    return overrides


def _matches_keyword(haystack: str, keyword: str) -> bool:
    """Whole-word match for a keyword inside a lower-cased haystack.

    Word boundaries are any non-alphanumeric character or string edge. Hyphens
    and dots inside multi-word keywords (for example, ``ci/cd`` or ``next.js``)
    are treated as content, so the keyword is matched as one literal token.
    """
    if not keyword:
        return False
    pattern = re.escape(keyword.lower())
    return re.search(rf"(?:^|[^a-z0-9]){pattern}(?:$|[^a-z0-9])", haystack) is not None


def extract_tags(name: str, description: str, overrides: dict[str, list[str]]) -> list[str]:
    """Return a sorted, deduplicated list of tags for a skill.

    Whole-word match against TAG_KEYWORDS, plus any explicit override entries.
    Overrides are unioned with detected tags, never replace them, so the
    automatic safety net stays in place if curators forget a tag.
    """
    haystack = f" {name.lower()} {description.lower()} "
    tags: set[str] = set()
    for tag, keywords in TAG_KEYWORDS.items():
        for keyword in keywords:
            if _matches_keyword(haystack, keyword):
                tags.add(tag)
                break
    for extra in overrides.get(name, []):
        tags.add(extra.lower())
    return sorted(tags)


@dataclass(frozen=True)
class SkillEntry:
    install_name: str
    path: str
    format: str
    frontmatter: dict[str, object]
    review: dict[str, object] | None = None


def with_reviews(entries: list[SkillEntry]) -> list[SkillEntry]:
    """Attach editorial reviews to public docs, leaving installer metadata unchanged."""
    def unique_members(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"skill_reviews.json contains duplicate member {key!r}")
            result[key] = value
        return result

    reviews = json.loads(REVIEWS_FILE.read_text(encoding="utf-8"), object_pairs_hook=unique_members)
    if not isinstance(reviews, dict):
        raise ValueError("skill_reviews.json must map skill names to reviews")
    unknown = reviews.keys() - {entry.install_name for entry in entries}
    if unknown:
        raise ValueError(f"Reviews for unknown skills: {sorted(unknown)}")
    for name, review in reviews.items():
        if not isinstance(review, dict) or review.keys() - {"tier", "note", "evidence", "origin"}:
            raise ValueError(f"{name}: invalid skill review")
        if review.get("tier") not in ("Recommended", "Experimental", "Reference"):
            raise ValueError(f"{name}: invalid review tier")
        if not isinstance(review.get("note"), str) or not review["note"].strip():
            raise ValueError(f"{name}: a review note is required")
        sources = review.get("evidence", [])
        if not isinstance(sources, list):
            raise ValueError(f"{name}: evidence must be a list")
        paths = sources + ([review["origin"]] if "origin" in review else [])
        for path in paths:
            if not isinstance(path, str) or not re.fullmatch(r"[A-Za-z0-9_./-]+[.]md", path):
                raise ValueError(f"{name}: invalid evidence path")
            source = safe_output_path(ROOT, path, kind="evidence")
            if (not source.is_file() or not source.resolve().is_relative_to(ROOT.resolve())
                    or source.relative_to(ROOT.resolve()).as_posix() != path):
                raise ValueError(f"{name}: missing or unsafe evidence {path}")
        if review["tier"] == "Recommended" and not sources:
            raise ValueError(f"{name}: recommendations need a linked evidence report")
    return [replace(entry, review=reviews.get(entry.install_name)) for entry in entries]


def error(message: str) -> str:
    return f"ERROR: {message}"


def warning(message: str) -> str:
    return f"WARN: {message}"


yaml = skill_frontmatter.yaml


def parse_frontmatter(path: Path, *, text: str | None = None) -> tuple[dict[str, object], list[str]]:
    skill_frontmatter.ROOT = ROOT
    skill_frontmatter.yaml = yaml
    return skill_frontmatter.parse_frontmatter(path, text=text)


def discover_skills() -> list[SkillEntry]:
    if yaml is None:
        raise RuntimeError(
            "Skill discovery requires PyYAML. Install PyYAML in the Python environment running this command."
        )
    entries: list[SkillEntry] = []

    for skill_dir in sorted(path for path in SKILLS_DIR.iterdir() if path.is_dir()):
        skill_md = skill_dir / "SKILL.md"
        if skill_md.exists():
            frontmatter, _ = parse_frontmatter(skill_md)
            entries.append(
                SkillEntry(
                    install_name=skill_dir.name,
                    path=skill_md.relative_to(ROOT).as_posix(),
                    format="directory",
                    frontmatter=frontmatter,
                )
            )

    for skill_file in sorted(SKILLS_DIR.glob("*.SKILL.md")):
        frontmatter, _ = parse_frontmatter(skill_file)
        entries.append(
            SkillEntry(
                install_name=skill_file.name.removesuffix(".SKILL.md"),
                path=skill_file.relative_to(ROOT).as_posix(),
                format="file",
                frontmatter=frontmatter,
            )
        )

    return sorted(entries, key=lambda entry: entry.install_name)


def validate_entries(entries: list[SkillEntry]) -> list[str]:
    messages: list[str] = []
    seen_install_names: dict[str, str] = {}
    seen_frontmatter_names: dict[str, str] = {}

    for entry in entries:
        try:
            safe_kebab_name(entry.install_name, kind="install name")
            safe_output_path(ROOT, entry.path, kind="skill registry path")
        except UnsafePathError as exc:
            messages.append(error(f"{entry.path} has unsafe registry path or install name: {exc}"))
            continue

        path = ROOT / entry.path
        frontmatter, parse_messages = parse_frontmatter(path)
        messages.extend(parse_messages)

        previous_path = seen_install_names.get(entry.install_name)
        if previous_path:
            messages.append(error(f"duplicate install name {entry.install_name}: {previous_path}, {entry.path}"))
        seen_install_names[entry.install_name] = entry.path

        unexpected = set(frontmatter) - ALLOWED_FRONTMATTER_KEYS
        if unexpected:
            messages.append(
                error(
                    f"{entry.path} has unsupported frontmatter keys: {', '.join(sorted(unexpected))}"
                )
            )
        messages.extend(validate_compatibility(frontmatter, entry.path, error))

        name = frontmatter.get("name")
        description = frontmatter.get("description")

        if not isinstance(name, str) or not name.strip():
            messages.append(error(f"{entry.path} is missing non-empty name"))
        else:
            name = name.strip()
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
                messages.append(error(f"{entry.path} name is not kebab-case: {name}"))
            if name != entry.install_name:
                messages.append(
                    error(f"{entry.path} name {name} does not match install name {entry.install_name}")
                )
            previous_frontmatter_path = seen_frontmatter_names.get(name)
            if previous_frontmatter_path:
                messages.append(error(f"duplicate frontmatter name {name}: {previous_frontmatter_path}, {entry.path}"))
            seen_frontmatter_names[name] = entry.path

        if not isinstance(description, str) or not description.strip():
            messages.append(error(f"{entry.path} is missing non-empty description"))
        elif len(description.strip()) > 1024:
            messages.append(warning(f"{entry.path} description exceeds 1024 characters"))

        body = skill_markdown_body(path)
        for token in unresolved_placeholder_tokens(body):
            messages.append(error(f"{entry.path} contains unresolved placeholder token: {token}"))

        for ref in local_support_references(
            install_name=entry.install_name,
            entry_path=entry.path,
            entry_format=entry.format,
            body=body,
            root=ROOT,
        ):
            if ref.unsafe_reason:
                messages.append(error(f"{entry.path} references unsafe support path {ref.ref}: {ref.unsafe_reason}"))
            elif not ref.target.exists():
                messages.append(error(f"{entry.path} references missing support file: {ref.ref}"))

        messages.extend(
            validate_script_dependencies(
                root=ROOT,
                entry_path=entry.path,
                entry_format=entry.format,
                error=error,
            )
        )

        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > 500:
            messages.append(warning(f"{entry.path} is {line_count} lines; consider progressive disclosure"))

    return messages


def registry_payload(entries: list[SkillEntry]) -> list[dict[str, object]]:
    overrides = load_tag_overrides()
    payload: list[dict[str, object]] = []
    for entry in entries:
        description = entry.frontmatter.get("description", "")
        description_text = description if isinstance(description, str) else ""
        tags = extract_tags(entry.install_name, description_text, overrides)
        language = detect_language(description_text)
        payload.append(
            {
                "name": entry.install_name,
                "category": CATEGORY_BY_NAME.get(entry.install_name, "Uncategorized"),
                "format": entry.format,
                "path": entry.path,
                "description": description,
                "language": language,
                "compatibility": compatibility_object(entry.frontmatter),
                "tags": tags,
            }
        )
    return payload


def tags_payload(entries: list[SkillEntry]) -> dict[str, object]:
    """Build a tag -> [skill names] index for fast offline lookup."""
    payload = registry_payload(entries)
    tag_to_names: dict[str, list[str]] = {}
    for item in payload:
        name = str(item["name"])
        for tag in item.get("tags", []) or []:
            tag_to_names.setdefault(str(tag), []).append(name)
    sorted_index = {tag: sorted(set(names)) for tag, names in sorted(tag_to_names.items())}
    counts = {tag: len(names) for tag, names in sorted_index.items()}
    return {
        "total_skills": len(payload),
        "total_tags": len(sorted_index),
        "tag_counts": counts,
        "index": sorted_index,
    }


def render_tags_json(entries: list[SkillEntry]) -> str:
    return json.dumps(tags_payload(entries), ensure_ascii=False, indent=2) + "\n"


def render_registry_json(entries: list[SkillEntry]) -> str:
    return json.dumps(registry_payload(entries), ensure_ascii=False, indent=2) + "\n"


def render_browser_data_block(entries: list[SkillEntry]) -> str:
    """Render the registry fields consumed by the static skill browser."""
    reviews = {entry.install_name: entry.review for entry in entries}
    browser_records = [
        {
            "name": item["name"],
            "category": item["category"],
            "description": item["description"],
            "tags": item["tags"],
            "language": item["language"],
            "path": item["path"],
            "review": reviews[item["name"]] or {"tier": "Experimental"},
        }
        for item in registry_payload(entries)
    ]
    rows = ",\n".join(
        json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        for record in browser_records
    )
    # JSON is embedded in a script element, so keep HTML-sensitive characters
    # escaped even when a skill description contains markup-like text.
    rows = (
        rows.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    return f"{BROWSER_DATA_START}\nconst SKILLS = [\n{rows}\n];\n{BROWSER_DATA_END}"


def render_browser_document(document: str, entries: list[SkillEntry]) -> str:
    """Replace exactly one generated browser data block, preserving the shell."""
    if document.count(BROWSER_DATA_START) != 1 or document.count(BROWSER_DATA_END) != 1:
        raise ValueError("docs/skills.html must contain exactly one generated data block")
    start = document.index(BROWSER_DATA_START)
    end = document.index(BROWSER_DATA_END)
    if end < start:
        raise ValueError("docs/skills.html must contain an ordered generated data block")
    end += len(BROWSER_DATA_END)
    return document[:start] + render_browser_data_block(entries) + document[end:]


def escape_table_cell(value: object) -> str:
    text = str(value).replace("\n", " ").replace("|", "\\|")
    return re.sub(r"\s+", " ", text).strip()


def render_registry_doc(entries: list[SkillEntry]) -> str:
    payload = registry_payload(entries)
    tiers = {e.install_name: (e.review or {}).get("tier", "Experimental") for e in entries}
    lines = [
        "# Skill Registry",
        "",
        "<!-- Generated by scripts/validate_skills.py --write. Do not edit manually. -->",
        "",
        f"Total installable skills: {len(payload)}",
        "",
        "See [tier criteria](skill-tiers.md) and the [skill browser](https://majiayu000.github.io/spellbook/skills.html) for review notes.",
        "",
        "| Name | Category | Format | Lang | Runtime | Tags | Path | Description | Tier |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for item in payload:
        path = escape_table_cell(item["path"])
        tags = ", ".join(item.get("tags", []) or [])
        runtimes = ", ".join(item["compatibility"]["runtimes"])
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{escape_table_cell(item['name'])}`",
                    escape_table_cell(item["category"]),
                    escape_table_cell(item["format"]),
                    escape_table_cell(item.get("language", "en")),
                    escape_table_cell(runtimes),
                    escape_table_cell(tags),
                    f"[{path}](../{path})",
                    escape_table_cell(item["description"]),
                    escape_table_cell(tiers[item["name"]]),
                ]
            )
            + " |"
        )
    lines.append("")
    lines.append(
        "Tag index: see [`registry/tags.json`](../registry/tags.json). Run "
        "`python3 scripts/validate_skills.py search <query>` for offline lookup."
    )
    return "\n".join(lines) + "\n"


def check_file(path: Path, expected: str) -> list[str]:
    if not path.exists():
        return [error(f"{path.relative_to(ROOT)} is missing; run scripts/validate_skills.py --write")]

    actual = path.read_text(encoding="utf-8")
    if actual != expected:
        return [error(f"{path.relative_to(ROOT)} is out of date; run scripts/validate_skills.py --write")]
    return []


def check_browser_file(entries: list[SkillEntry]) -> list[str]:
    if not SKILL_BROWSER.exists():
        return [error("docs/skills.html is missing; run scripts/validate_skills.py --write")]
    actual = SKILL_BROWSER.read_text(encoding="utf-8")
    try:
        expected = render_browser_document(actual, entries)
    except ValueError as exc:
        return [error(str(exc))]
    if actual != expected:
        return [error("docs/skills.html is out of date; run scripts/validate_skills.py --write")]
    return []


def render_landing_counts(document: str, skill_count: int) -> str:
    """Update the one catalog total in the static hero."""
    start, end = "<!--skill-count-->", "<!--/skill-count-->"
    rendered, slots = re.subn(
        rf"{start}[0-9]+{end}", f"{start}{skill_count}{end}", document
    )
    if slots != 1 or document.count(start) != slots or document.count(end) != slots:
        raise ValueError("docs/index.html requires one pair of skill-count markers")
    return rendered


def check_landing_counts(skill_count: int) -> list[str]:
    if not LANDING_PAGE.exists():
        return [error("docs/index.html is missing")]
    actual = LANDING_PAGE.read_text(encoding="utf-8")
    try:
        expected = render_landing_counts(actual, skill_count)
    except ValueError as exc:
        return [error(str(exc))]
    if actual != expected:
        return [error("docs/index.html skill counts are stale; run scripts/validate_skills.py --write")]
    return []


def check_readme_counts(skill_count: int) -> list[str]:
    messages: list[str] = []
    checks = [
        (ROOT / "README.md", rf"{skill_count} Cross-Runtime Skills", rf"skills-{skill_count}-"),
        (ROOT / "README_CN.md", rf"{skill_count} 个跨 Runtime Skills", rf"skills-{skill_count}-"),
        (ROOT / "install.sh", rf"{skill_count} Skills | 7 Agents", None),
    ]

    for path, required_text, badge_text in checks:
        text = path.read_text(encoding="utf-8")
        if required_text not in text:
            messages.append(error(f"{path.relative_to(ROOT)} does not contain current count text: {required_text}"))
        if badge_text and badge_text not in text:
            messages.append(error(f"{path.relative_to(ROOT)} does not contain current badge count: {badge_text}"))

    return messages


def write_generated_files(entries: list[SkillEntry]) -> None:
    landing = render_landing_counts(LANDING_PAGE.read_text(encoding="utf-8"), len(entries))
    browser = render_browser_document(SKILL_BROWSER.read_text(encoding="utf-8"), entries)
    REGISTRY_JSON.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_JSON.write_text(render_registry_json(entries), encoding="utf-8")
    REGISTRY_DOC.write_text(render_registry_doc(entries), encoding="utf-8")
    TAGS_JSON.write_text(render_tags_json(entries), encoding="utf-8")
    LANDING_PAGE.write_text(landing, encoding="utf-8")
    SKILL_BROWSER.write_text(browser, encoding="utf-8")


def search_skills(
    entries: list[SkillEntry],
    query: str,
    *,
    tag_filter: str | None = None,
    language_filter: str | None = None,
) -> list[dict[str, object]]:
    """Offline keyword + tag + language search over the registry.

    The query is split on whitespace; every token must match somewhere in name,
    description, category, or tags (AND semantics, case-insensitive). When a
    tag filter is supplied the skill must carry that tag. When a language
    filter is supplied the skill description must match it.
    """
    payload = registry_payload(entries)
    tokens = [token.strip().lower() for token in re.split(r"\s+", query or "") if token.strip()]
    results: list[dict[str, object]] = []
    for item in payload:
        if language_filter and item.get("language") != language_filter:
            continue
        if tag_filter and tag_filter.lower() not in [t.lower() for t in item.get("tags", []) or []]:
            continue
        haystack = " ".join(
            [
                str(item.get("name", "")),
                str(item.get("description", "")),
                str(item.get("category", "")),
                " ".join(item.get("tags", []) or []),
            ]
        ).lower()
        if all(token in haystack for token in tokens):
            results.append(item)
    return results


def render_search_results(results: list[dict[str, object]]) -> str:
    if not results:
        return "No skills match the query.\n"
    lines = [f"Found {len(results)} skill(s):", ""]
    for item in results:
        tags = ", ".join(item.get("tags", []) or []) or "-"
        description = str(item.get("description", "")).strip().replace("\n", " ")
        if len(description) > 160:
            description = description[:157] + "..."
        lines.append(f"- {item['name']} [{item.get('category','')}] ({item.get('language','en')})")
        lines.append(f"    tags: {tags}")
        lines.append(f"    path: {item['path']}")
        lines.append(f"    {description}")
    return "\n".join(lines) + "\n"


def run_search_command(args: argparse.Namespace) -> int:
    entries = discover_skills()
    results = search_skills(
        entries,
        " ".join(args.query),
        tag_filter=args.tag,
        language_filter=args.language,
    )
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(render_search_results(results), end="")
    return 0 if results else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check generated registry files and README counts")
    parser.add_argument("--write", action="store_true", help="Regenerate registry files")
    subparsers = parser.add_subparsers(dest="command")

    search_parser = subparsers.add_parser(
        "search",
        help="Search skills by keyword, tag, or language (offline, no network).",
    )
    search_parser.add_argument("query", nargs="*", help="Free-text query tokens (AND semantics)")
    search_parser.add_argument("--tag", help="Restrict results to a single tag, e.g. --tag rust")
    search_parser.add_argument(
        "--language",
        choices=["en", "zh", "mixed"],
        help="Restrict results by description language",
    )
    search_parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    args = parser.parse_args()

    if args.command == "search":
        return run_search_command(args)

    entries = discover_skills()
    messages = validate_entries(entries)
    try:
        entries = with_reviews(entries)
    except (OSError, ValueError) as exc:
        print(error(str(exc)))
        return 1

    validation_errors = [message for message in messages if message.startswith("ERROR:")]

    if args.write and not validation_errors:
        try:
            write_generated_files(entries)
        except (OSError, ValueError) as exc:
            messages.append(error(str(exc)))

    if args.check:
        messages.extend(check_file(REGISTRY_JSON, render_registry_json(entries)))
        messages.extend(check_file(REGISTRY_DOC, render_registry_doc(entries)))
        messages.extend(check_file(TAGS_JSON, render_tags_json(entries)))
        messages.extend(check_browser_file(entries))
        messages.extend(check_landing_counts(len(entries)))
        messages.extend(check_readme_counts(len(entries)))

    errors = [message for message in messages if message.startswith("ERROR:")]
    warnings = [message for message in messages if message.startswith("WARN:")]

    for message in errors + warnings:
        print(message)

    print(f"Validated {len(entries)} installable skills: {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
