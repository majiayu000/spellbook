"""Shared utilities for skill-creator scripts."""

from pathlib import Path

import yaml


def parse_skill_md(skill_path: Path) -> tuple[str, str, str]:
    """Read the name and description used by the runtime from YAML frontmatter."""
    content = (skill_path / "SKILL.md").read_text(encoding="utf-8")
    lines = content.split("\n")
    if lines[0].rstrip() != "---":
        raise ValueError("SKILL.md missing frontmatter (no opening ---)")

    # An indented --- can be part of a YAML block scalar. Retain the final
    # newline of the YAML document so its own chomping indicators apply.
    for i, line in enumerate(lines[1:], 1):
        if line.rstrip() == "---":
            break
    else:
        raise ValueError("SKILL.md missing frontmatter (no closing ---)")

    try:
        fields = yaml.safe_load("\n".join(lines[1:i]) + "\n")
    except yaml.YAMLError as exc:
        raise ValueError("SKILL.md contains invalid YAML frontmatter") from exc
    if not isinstance(fields, dict):
        raise ValueError("SKILL.md frontmatter must be a mapping")

    name, description = fields.get("name"), fields.get("description")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("SKILL.md name must be a non-blank string")
    if not isinstance(description, str) or not description.strip():
        raise ValueError("SKILL.md description must be a non-blank string")
    return name, description, content
