"""Validate machine-readable dependency metadata for skill helper scripts."""

from __future__ import annotations

import ast
import re
import shlex
from collections.abc import Iterator
from pathlib import Path


IMPORT_TO_REQUIREMENT = {
    "PIL": "Pillow",
    "anthropic": "anthropic",
    "bs4": "beautifulsoup4",
    "pilmoji": "pilmoji",
    "requests": "requests",
    "yaml": "PyYAML",
}

LOCAL_SCRIPT_IMPORT_ROOTS = {
    "scripts",
}

BARE_URL_REQUIREMENT_PREFIXES = (
    "git+",
    "hg+",
    "svn+",
    "bzr+",
    "http://",
    "https://",
    "file://",
)

BEAUTIFULSOUP_PARSER_REQUIREMENTS = {
    "lxml": "lxml",
    "lxml-xml": "lxml",
    "xml": "lxml",
    "html5": "html5lib",
    "html5lib": "html5lib",
}


def _normalize_package_name(name: str) -> str:
    return name.lower().replace("_", "-")


class RequirementParseError(ValueError):
    """Raised when requirements.txt includes cannot be resolved safely."""


def python_import_roots(path: Path) -> set[str]:
    """Return top-level import names used by one Python source file."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return set()

    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root:
                    imports.add(root)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            root = node.module.split(".", 1)[0]
            if root:
                imports.add(root)
    return imports


def _requirement_include_path(requirements_path: Path, include_path: str, requirements_root: Path) -> Path:
    include = (requirements_path.parent / include_path).resolve()
    try:
        include.relative_to(requirements_root)
    except ValueError as exc:
        raise RequirementParseError(f"requirements include escapes skill folder: {include_path}") from exc
    if not include.exists():
        raise RequirementParseError(f"requirements include not found: {include_path}")
    if not include.is_file():
        raise RequirementParseError(f"requirements include is not a file: {include_path}")
    return include


def _logical_requirement_lines(text: str) -> Iterator[str]:
    parts: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            # A comment ends a continuation and cannot continue the next line.
            line = " " + line
        elif line.endswith("\\"):
            parts.append(line[:-1])
            continue
        parts.append(line)
        yield "".join(parts)
        parts.clear()
    if parts:
        yield "".join(parts)


def _strip_inline_comment(line: str) -> str:
    in_single_quote = False
    in_double_quote = False
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "'" and not in_double_quote:
            in_single_quote = not in_single_quote
            continue
        if char == '"' and not in_single_quote:
            in_double_quote = not in_double_quote
            continue
        if (
            char == "#"
            and not in_single_quote
            and not in_double_quote
            and (index == 0 or line[index - 1].isspace())
        ):
            return line[:index].rstrip()
    return line


def _requirement_tokens(line: str) -> list[str]:
    try:
        return shlex.split(line, comments=False)
    except ValueError as exc:
        raise RequirementParseError(f"invalid requirements line: {line}") from exc


def _requirement_include_value(line: str) -> str | None:
    tokens = _requirement_tokens(line)
    if not tokens:
        return None

    option = tokens[0]
    if option in {"-r", "--requirement"}:
        if len(tokens) < 2 or not tokens[1]:
            raise RequirementParseError(f"requirements include missing file: {option}")
        return tokens[1]
    if option.startswith("--requirement="):
        include_path = option.split("=", 1)[1]
        if not include_path:
            raise RequirementParseError(f"requirements include missing file: --requirement")
        return include_path
    if option.startswith("-r"):
        include_path = option[2:]
        if not include_path:
            raise RequirementParseError(f"requirements include missing file: -r")
        return include_path
    return None


def _editable_requirement_value(line: str) -> str | None:
    tokens = _requirement_tokens(line)
    if not tokens:
        return None

    option = tokens[0]
    if option in {"-e", "--editable"}:
        if len(tokens) < 2 or not tokens[1]:
            raise RequirementParseError(f"editable requirement missing target: {option}")
        return tokens[1]
    if option.startswith("--editable="):
        editable_path = option.split("=", 1)[1]
        if not editable_path:
            raise RequirementParseError("editable requirement missing target: --editable")
        return editable_path
    if option.startswith("-e"):
        editable_path = option[2:]
        if not editable_path:
            raise RequirementParseError("editable requirement missing target: -e")
        return editable_path
    return None


def _bare_url_requirement_name(line: str) -> str | None:
    if not line.startswith(BARE_URL_REQUIREMENT_PREFIXES):
        return None

    fragment = line.split("#", 1)[1] if "#" in line else ""
    for part in fragment.split("&"):
        if not part.startswith("egg="):
            continue
        name = re.split(r"\s|<|>|=|!|~|\[", part.split("=", 1)[1].strip(), maxsplit=1)[0]
        if name:
            return _normalize_package_name(name)
        break
    raise RequirementParseError(f"bare URL requirements must include #egg=<package>: {line}")


def declared_requirements(
    requirements_path: Path,
    seen: set[Path] | None = None,
    requirements_root: Path | None = None,
    active: frozenset[Path] = frozenset(),
) -> set[str]:
    """Return normalized package names from a requirements.txt file."""
    if not requirements_path.exists():
        return set()

    resolved_requirements_path = requirements_path.resolve()
    requirements_root = requirements_root or resolved_requirements_path.parent
    if resolved_requirements_path in active:
        raise RequirementParseError(
            f"recursive requirements include: {resolved_requirements_path.relative_to(requirements_root).as_posix()}"
        )
    seen = set() if seen is None else seen
    if resolved_requirements_path in seen:
        return set()
    seen.add(resolved_requirements_path)
    active = active | {resolved_requirements_path}

    packages: set[str] = set()
    for line in _logical_requirement_lines(requirements_path.read_text(encoding="utf-8")):
        stripped = _strip_inline_comment(line.strip()).strip()
        if not stripped or stripped.startswith("#"):
            continue

        include_path = _requirement_include_value(stripped)
        if include_path is not None:
            packages.update(
                declared_requirements(
                    _requirement_include_path(requirements_path, include_path, requirements_root),
                    seen,
                    requirements_root,
                    active,
                )
            )
            continue

        editable_path = _editable_requirement_value(stripped)
        if editable_path is not None:
            raise RequirementParseError(f"editable requirements are not supported: {editable_path}")

        if stripped.startswith("-"):
            continue

        if ";" in stripped:
            _, marker_text = stripped.split(";", 1)
            if not marker_text.strip():
                raise RequirementParseError(f"empty environment marker: {stripped}")
            # Script imports are unconditional, so marker-gated declarations do
            # not prove the package will be available at runtime.
            continue

        url_requirement_name = _bare_url_requirement_name(stripped)
        if url_requirement_name is not None:
            packages.add(url_requirement_name)
            continue

        name = re.split(r"\s|<|>|=|!|~|\[", stripped, maxsplit=1)[0]
        if name:
            packages.add(_normalize_package_name(name))
    return packages


def _beautifulsoup_call_names(tree: ast.AST) -> set[str]:
    names = {"BeautifulSoup"}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.level != 0 or node.module != "bs4":
            continue
        for alias in node.names:
            if alias.name == "BeautifulSoup":
                names.add(alias.asname or alias.name)
    return names


def _is_beautifulsoup_call(node: ast.Call, call_names: set[str]) -> bool:
    if isinstance(node.func, ast.Name):
        return node.func.id in call_names
    if isinstance(node.func, ast.Attribute):
        return node.func.attr == "BeautifulSoup"
    return False


def _assigned_expressions(tree: ast.AST) -> dict[str, list[ast.AST]]:
    assignments: dict[str, list[ast.AST]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assignments.setdefault(target.id, []).append(node.value)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
        ):
            assignments.setdefault(node.target.id, []).append(node.value)
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            assignments.setdefault(node.target.id, []).append(node.value)
    return assignments


def _string_literal_parser_dependencies(
    node: ast.AST,
    assignments: dict[str, list[ast.AST]],
    seen_names: set[str] | None = None,
) -> set[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        requirement = BEAUTIFULSOUP_PARSER_REQUIREMENTS.get(node.value)
        return {requirement} if requirement else set()
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        requirements: set[str] = set()
        for item in node.elts:
            requirements.update(_string_literal_parser_dependencies(item, assignments, seen_names))
        return requirements
    if isinstance(node, ast.Name):
        seen_names = seen_names or set()
        if node.id in seen_names:
            return set()
        requirements = set()
        for value in assignments.get(node.id, []):
            requirements.update(
                _string_literal_parser_dependencies(value, assignments, seen_names | {node.id})
            )
        return requirements
    if isinstance(node, ast.IfExp):
        return _string_literal_parser_dependencies(
            node.body,
            assignments,
            seen_names,
        ) | _string_literal_parser_dependencies(node.orelse, assignments, seen_names)
    return set()


def beautifulsoup_parser_dependencies(path: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return set()

    assignments = _assigned_expressions(tree)
    call_names = _beautifulsoup_call_names(tree)
    dependencies: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not _is_beautifulsoup_call(node, call_names):
            continue
        for arg in node.args[1:]:
            dependencies.update(_string_literal_parser_dependencies(arg, assignments))
        for keyword in node.keywords:
            if keyword.arg in {"features", "builder"}:
                dependencies.update(_string_literal_parser_dependencies(keyword.value, assignments))
    return dependencies


def required_script_dependencies(skill_dir: Path) -> set[str]:
    """Infer third-party package requirements for Python helper scripts."""
    scripts_dir = skill_dir / "scripts"
    if not scripts_dir.exists():
        return set()

    requirements: set[str] = set()
    for script in sorted(scripts_dir.rglob("*.py")):
        for import_root in python_import_roots(script):
            if import_root in LOCAL_SCRIPT_IMPORT_ROOTS:
                continue
            requirement = IMPORT_TO_REQUIREMENT.get(import_root)
            if requirement:
                requirements.add(requirement)
        requirements.update(beautifulsoup_parser_dependencies(script))
    return requirements


def validate_script_dependencies(
    *,
    root: Path,
    entry_path: str,
    entry_format: str,
    error,
) -> list[str]:
    if entry_format != "directory":
        return []

    skill_dir = (root / entry_path).parent
    required = required_script_dependencies(skill_dir)
    if not required:
        return []

    requirements_path = skill_dir / "requirements.txt"
    rel_requirements_path = requirements_path.relative_to(root)
    if not requirements_path.exists():
        required_list = ", ".join(sorted(required))
        return [
            error(
                f"{entry_path} imports third-party script packages but is missing "
                f"{rel_requirements_path}: {required_list}"
            )
        ]

    try:
        declared = declared_requirements(requirements_path)
    except RequirementParseError as exc:
        return [error(f"{rel_requirements_path} has invalid requirements include: {exc}")]

    missing = sorted(
        requirement
        for requirement in required
        if _normalize_package_name(requirement) not in declared
    )
    if missing:
        return [
            error(
                f"{rel_requirements_path} is missing script package declaration(s): "
                + ", ".join(missing)
            )
        ]
    return []
