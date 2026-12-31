"""Parse skill YAML frontmatter using PyYAML."""

from __future__ import annotations

import re
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - exercised only on minimal user systems.
    yaml = None


ROOT = Path(__file__).resolve().parents[1]
CLOSING_FENCE = re.compile(r"\n---[ \t]*(?=\n|\Z)")


def error(message: str) -> str:
    return f"ERROR: {message}"


def normalize_scalar(value: object) -> object:
    if not isinstance(value, str):
        return value
    return re.sub(r"\s+", " ", value).strip()


def _load_unique_yaml(text: str) -> object:
    # Check each mapping before PyYAML expands merge aliases. A local key may
    # intentionally override an inherited default, but two explicitly written
    # keys in the same mapping are ambiguous.
    merge_key = object()

    class UniqueKeyLoader(yaml.SafeLoader):
        def __init__(self, stream):
            super().__init__(stream)
            self.checked_mappings = set()

        def flatten_mapping(self, node):
            if node not in self.checked_mappings:
                self.checked_mappings.add(node)
                seen = set()
                for key_node, _ in node.value:
                    if key_node.tag == "tag:yaml.org,2002:merge":
                        key = merge_key
                    elif key_node.tag == "tag:yaml.org,2002:value":
                        key = key_node.value
                    else:
                        key = self.construct_object(key_node)
                    try:
                        duplicate = key in seen
                        seen.add(key)
                    except TypeError:
                        raise yaml.constructor.ConstructorError(
                            "while constructing a mapping", node.start_mark,
                            "found unhashable key", key_node.start_mark,
                        ) from None
                    if duplicate:
                        raise yaml.constructor.ConstructorError(
                            "while constructing a mapping", node.start_mark,
                            f"found duplicate key {key_node.value!r}", key_node.start_mark,
                        )
            super().flatten_mapping(node)

    return yaml.load(text, Loader=UniqueKeyLoader)


def parse_frontmatter(path: Path, *, text: str | None = None) -> tuple[dict[str, object], list[str]]:
    if text is None:
        text = path.read_text(encoding="utf-8")

    if not text.startswith("---\n"):
        return {}, [error(f"{path.relative_to(ROOT)} is missing YAML frontmatter")]

    closing = CLOSING_FENCE.search(text, 3)
    if closing is None:
        return {}, [error(f"{path.relative_to(ROOT)} has unterminated YAML frontmatter")]

    frontmatter_text = text[4:closing.start()]

    if yaml is not None:
        try:
            parsed = _load_unique_yaml(frontmatter_text)
        except yaml.YAMLError as exc:
            return {}, [error(f"{path.relative_to(ROOT)} has invalid YAML frontmatter: {exc}")]
        if not isinstance(parsed, dict):
            return {}, [error(f"{path.relative_to(ROOT)} frontmatter must be a YAML mapping")]
        return {str(key): value if key == "compatibility" else normalize_scalar(value)
                for key, value in parsed.items()}, []

    return {}, [error(f"{path.relative_to(ROOT)} YAML frontmatter requires PyYAML")]
