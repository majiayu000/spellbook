#!/bin/bash

# Spellbook Installer
# https://github.com/majiayu000/spellbook

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Config
REPO_URL="${SPELLBOOK_REPO_URL:-https://github.com/majiayu000/spellbook.git}"
LEGACY_REPO_URL="https://github.com/majiayu000/claude-arsenal.git"
CLAUDE_DIR="$HOME/.claude"
CLAUDE_SKILLS_DIR="$CLAUDE_DIR/skills"
CLAUDE_AGENTS_DIR="$CLAUDE_DIR/agents"
CODEX_SKILLS_DIR="${CODEX_SKILLS_DIR:-$HOME/.agents/skills}"
LEGACY_CODEX_SKILLS_DIR="${CODEX_HOME:-$HOME/.codex}/skills"
INSTALL_DIR="$HOME/.spellbook"
LEGACY_INSTALL_DIR="$HOME/.claude-arsenal"
TARGET="claude"
# main follows the development branch; latest or vX.Y.Z pins a release tag.
SPELLBOOK_VERSION="${SPELLBOOK_VERSION:-main}"

# Print banner
print_banner() {
    echo -e "${BLUE}"
    echo "╔═══════════════════════════════════════════════════════════╗"
    echo "║                                                           ║"
    echo "║                  Spellbook Installer                      ║"
    echo "║     122 Skills | 7 Agents | Claude + Codex Ready          ║"
    echo "║                                                           ║"
    echo "╚═══════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

# Print colored message
info() { echo -e "${BLUE}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

# Check prerequisites
check_prerequisites() {
    info "Checking prerequisites..."

    if ! command -v git &> /dev/null; then
        error "Git is not installed. Please install git first."
    fi

    if ! command -v python3 &> /dev/null; then
        error "Python 3 is not installed. Please install Python 3 first (see docs/installation.md)."
    fi
    if ! python3 -c 'import yaml' &> /dev/null; then
        error "Spellbook requires PyYAML for Python 3. Install PyYAML in the environment used by python3, then retry (see docs/installation.md)."
    fi

    success "Prerequisites check passed"
}

validate_version() {
    case "$SPELLBOOK_VERSION" in
        main|latest) return ;;
    esac

    if [[ ! "$SPELLBOOK_VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        error "Invalid version: $SPELLBOOK_VERSION (expected main, latest, or a release tag such as v0.2.0)"
    fi
}

# Turn --version latest into the newest vX.Y.Z tag on the remote.
resolve_version() {
    [ "$SPELLBOOK_VERSION" = "latest" ] || return 0

    local tag
    tag=$(git ls-remote --tags --refs --sort=-version:refname "$REPO_URL" 'v*' \
        | sed 's#.*refs/tags/##' \
        | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' \
        | head -n 1) || true

    if [ -z "$tag" ]; then
        error "Could not find a release tag at $REPO_URL"
    fi

    SPELLBOOK_VERSION="$tag"
    info "Latest release: $SPELLBOOK_VERSION"
}

# Move an existing checkout (current directory) to the requested version.
update_checkout() {
    if [ "$SPELLBOOK_VERSION" = "main" ]; then
        if ! git symbolic-ref -q HEAD >/dev/null; then
            info "Switching from a pinned release back to main..."
            git checkout --quiet main
        fi
        git pull --quiet
        return
    fi

    git fetch --quiet --tags origin
    if ! git rev-parse -q --verify "refs/tags/$SPELLBOOK_VERSION^{commit}" >/dev/null; then
        error "Release $SPELLBOOK_VERSION not found at $(git remote get-url origin)"
    fi
    git checkout --quiet --detach "refs/tags/$SPELLBOOK_VERSION"
}

# Clone or update repository
setup_repo() {
    info "Setting up Spellbook repository..."
    resolve_version

    if [ -d "$INSTALL_DIR" ]; then
        info "Updating existing installation..."
        cd "$INSTALL_DIR"
        update_checkout
    elif [ -d "$LEGACY_INSTALL_DIR" ]; then
        info "Migrating existing Claude Arsenal checkout..."
        mv "$LEGACY_INSTALL_DIR" "$INSTALL_DIR"
        cd "$INSTALL_DIR"
        git remote set-url origin "$REPO_URL" 2>/dev/null || true
        if [ "$SPELLBOOK_VERSION" = "main" ]; then
            git pull --quiet || git pull --quiet "$LEGACY_REPO_URL" main
        else
            update_checkout
        fi
    else
        info "Cloning repository..."
        local clone_args=(--quiet)
        if [ "$SPELLBOOK_VERSION" != "main" ]; then
            clone_args+=(--branch "$SPELLBOOK_VERSION")
        fi
        if ! git clone "${clone_args[@]}" "$REPO_URL" "$INSTALL_DIR"; then
            warn "Primary Spellbook URL unavailable; falling back to legacy Claude Arsenal URL"
            git clone "${clone_args[@]}" "$LEGACY_REPO_URL" "$INSTALL_DIR"
        fi
    fi

    success "Repository ready at $INSTALL_DIR ($(git -C "$INSTALL_DIR" describe --tags --always 2>/dev/null || echo "$SPELLBOOK_VERSION"))"
}

# Target helpers
target_includes_claude() {
    [ "$TARGET" = "claude" ] || [ "$TARGET" = "all" ]
}

target_includes_codex() {
    [ "$TARGET" = "codex" ] || [ "$TARGET" = "all" ]
}

validate_target() {
    case "$TARGET" in
        claude|codex|all) ;;
        *) error "Invalid target: $TARGET (expected claude, codex, or all)" ;;
    esac
}

validate_skill_name() {
    local skill_name="$1"
    if [[ ! "$skill_name" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]]; then
        error "Invalid skill name: $skill_name (expected kebab-case lowercase letters, digits, and hyphens)"
    fi
}

# Create target directories
setup_directories() {
    info "Setting up target directories for: $TARGET"

    if target_includes_claude; then
        mkdir -p "$CLAUDE_SKILLS_DIR"
        mkdir -p "$CLAUDE_AGENTS_DIR"
    fi

    if target_includes_codex; then
        mkdir -p "$CODEX_SKILLS_DIR"
    fi

    success "Directories created"
}

list_installable_skill_names() {
    for skill_dir in "$INSTALL_DIR/skills"/*/; do
        if [ -f "$skill_dir/SKILL.md" ]; then
            basename "${skill_dir%/}"
        fi
    done

    for skill_file in "$INSTALL_DIR/skills"/*.SKILL.md; do
        if [ -f "$skill_file" ]; then
            basename "$skill_file" .SKILL.md
        fi
    done
}

check_skill_conflicts() {
    local duplicates
    duplicates=$(list_installable_skill_names | sort | uniq -d)

    if [ -n "$duplicates" ]; then
        error "Duplicate skill install names found. Resolve these before installing:\n$duplicates"
    fi
}

validate_registry() {
    if [ ! -f "$INSTALL_DIR/scripts/validate_skills.py" ]; then
        warn "Skill validator not found; skipping registry validation"
        return
    fi

    if ! command -v python3 &> /dev/null; then
        error "python3 is required for skill registry validation."
    fi

    python3 "$INSTALL_DIR/scripts/validate_skills.py" --check
}

is_managed_path() {
    local path="$1"
    [ -n "$path" ] || return 1

    case "$path" in
        "$INSTALL_DIR"|"$INSTALL_DIR"/*|"$LEGACY_INSTALL_DIR"|"$LEGACY_INSTALL_DIR"/*)
            return 0
            ;;
        *)
            return 1
            ;;
    esac
}

read_managed_target() {
    local path="$1"
    readlink "$path" 2>/dev/null || readlink -f "$path" 2>/dev/null || true
}

is_current_installable_skill() {
    local skill_name="$1"

    skill_metadata_path "$skill_name" >/dev/null
}

skill_metadata_path() {
    local skill_name="$1"

    if [ -f "$INSTALL_DIR/skills/$skill_name/SKILL.md" ]; then
        printf "%s\n" "$INSTALL_DIR/skills/$skill_name/SKILL.md"
        return 0
    fi

    if [ -f "$INSTALL_DIR/skills/$skill_name.SKILL.md" ]; then
        printf "%s\n" "$INSTALL_DIR/skills/$skill_name.SKILL.md"
        return 0
    fi

    return 1
}

runtime_id_for_name() {
    local runtime_name="$1"

    case "$runtime_name" in
        "Claude Code"|claude|claude_code) printf "%s\n" "claude_code" ;;
        "Codex"|codex) printf "%s\n" "codex" ;;
        *) error "Unsupported runtime target: $runtime_name" ;;
    esac
}

skill_supports_runtime() {
    local skill_md="$1"
    local runtime_id="$2"
    local status=0

    if ! command -v python3 &> /dev/null; then
        error "python3 is required for runtime compatibility filtering."
    fi

    # Prefer the managed checkout (also works for curl | bash); sourced tests
    # and direct checkout use can use the parser next to this installer.
    local helper_dir="$INSTALL_DIR/scripts"
    if [ ! -f "$helper_dir/skill_frontmatter.py" ]; then
        helper_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/scripts"
    fi

    python3 - "$skill_md" "$runtime_id" "$helper_dir" <<'PY' || status=$?
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[3])
import skill_frontmatter
from runtime_compatibility import compatibility_object, validate_compatibility

skill_md = Path(sys.argv[1])
runtime_id = sys.argv[2]
skill_frontmatter.ROOT = skill_md.parent
frontmatter, messages = skill_frontmatter.parse_frontmatter(skill_md)
messages.extend(validate_compatibility(frontmatter, str(skill_md), skill_frontmatter.error))
if messages:
    print("\n".join(messages), file=sys.stderr)
    sys.exit(2)
runtimes = compatibility_object(frontmatter)["runtimes"]
if "unspecified" in runtimes or "portable" in runtimes or runtime_id in runtimes:
    sys.exit(0)
sys.exit(10)
PY

    if [ "$status" -eq 10 ]; then
        return 1
    fi

    if [ "$status" -eq 2 ]; then
        error "Invalid runtime compatibility metadata in $skill_md"
    fi

    if [ "$status" -ne 0 ]; then
        error "Failed to inspect runtime compatibility metadata in $skill_md"
    fi

    return 0
}

is_current_installable_skill_for_runtime() {
    local skill_name="$1"
    local runtime_id="$2"
    local skill_md

    skill_md=$(skill_metadata_path "$skill_name") || return 1
    skill_supports_runtime "$skill_md" "$runtime_id"
}

prune_stale_managed_skills_from_dir() {
    local skills_dir="$1"
    local runtime_name="$2"
    local runtime_id

    runtime_id=$(runtime_id_for_name "$runtime_name")

    [ -d "$skills_dir" ] || return 0

    local pruned=0
    local skill_path
    for skill_path in "$skills_dir"/*; do
        [ -e "$skill_path" ] || [ -L "$skill_path" ] || continue

        local skill_name
        skill_name=$(basename "$skill_path")

        if is_current_installable_skill_for_runtime "$skill_name" "$runtime_id"; then
            continue
        fi

        if remove_managed_skill_link "$skill_path"; then
            pruned=$((pruned + 1))
        fi
    done

    if [ "$pruned" -gt 0 ]; then
        info "Pruned $pruned stale managed skill(s) for $runtime_name"
    fi
}

prune_all_managed_skills_from_dir() {
    local skills_dir="$1"
    local runtime_name="$2"

    [ -d "$skills_dir" ] || return 0

    local pruned=0
    local skill_path
    for skill_path in "$skills_dir"/*; do
        [ -e "$skill_path" ] || [ -L "$skill_path" ] || continue

        if remove_managed_skill_link "$skill_path"; then
            pruned=$((pruned + 1))
        fi
    done

    if [ "$pruned" -gt 0 ]; then
        info "Pruned $pruned legacy managed skill(s) for $runtime_name"
    fi
}

prune_legacy_codex_skills() {
    if [ "$CODEX_SKILLS_DIR" = "$LEGACY_CODEX_SKILLS_DIR" ]; then
        return
    fi

    prune_all_managed_skills_from_dir "$LEGACY_CODEX_SKILLS_DIR" "legacy Codex"
}

remove_managed_skill_link() {
    local target="$1"
    local linked_skill

    if [ -L "$target" ]; then
        linked_skill=$(read_managed_target "$target")
        if is_managed_path "$linked_skill"; then
            rm -f "$target" || error "Unable to remove managed symlink: $target"
            return 0
        fi
    elif [ -d "$target" ] && [ -L "$target/SKILL.md" ]; then
        linked_skill=$(read_managed_target "$target/SKILL.md")
        if is_managed_path "$linked_skill"; then
            rm -f "$target/SKILL.md" || error "Unable to remove managed symlink: $target/SKILL.md"
            # Ownership of the entry link does not imply ownership of user files
            # stored alongside it. Remove only an empty wrapper directory.
            rmdir "$target" 2>/dev/null || warn "Preserving remaining files in $target"
            return 0
        fi
    fi
    return 1
}

prune_managed_skill_target() {
    if remove_managed_skill_link "$1/$2"; then
        return 0
    fi
    return 0
}

prepare_directory_skill_target() {
    local skills_dir="$1"
    local skill_name="$2"
    local target="$skills_dir/$skill_name"

    if [ -e "$target" ] || [ -L "$target" ]; then
        if ! remove_managed_skill_link "$target"; then
            warn "Skipping $skill_name: unmanaged install target $target"
            return 1
        fi
    fi
    if [ -e "$target" ] || [ -L "$target" ]; then
        warn "Skipping $skill_name: remaining files prevent replacing $target"
        return 1
    fi
}

prepare_file_skill_target() {
    local skills_dir="$1"
    local skill_name="$2"
    local target="$skills_dir/$skill_name"

    if [ -L "$target" ]; then
        if ! remove_managed_skill_link "$target"; then
            warn "Skipping $skill_name: unmanaged install target $target"
            return 1
        fi
    elif [ -e "$target" ] && [ ! -d "$target" ]; then
        warn "Skipping $skill_name: unmanaged install target $target"
        return 1
    fi

    local entry="$target/SKILL.md"
    if [ -L "$entry" ]; then
        local linked_skill
        linked_skill=$(read_managed_target "$entry")
        if ! is_managed_path "$linked_skill"; then
            warn "Skipping $skill_name: unmanaged install entry $entry"
            return 1
        fi
    elif [ -e "$entry" ]; then
        warn "Skipping $skill_name: unmanaged install entry $entry"
        return 1
    fi

    mkdir -p "$target"
}

# Install all skills into one runtime target
install_all_skills_to_dir() {
    local skills_dir="$1"
    local runtime_name="$2"
    local runtime_id

    runtime_id=$(runtime_id_for_name "$runtime_name")

    info "Installing all skills for $runtime_name..."
    prune_stale_managed_skills_from_dir "$skills_dir" "$runtime_name"

    local count=0

    # Install directory-based skills
    for skill_dir in "$INSTALL_DIR/skills"/*/; do
        if [ -f "$skill_dir/SKILL.md" ]; then
            skill_name=$(basename "$skill_dir")
            if ! skill_supports_runtime "$skill_dir/SKILL.md" "$runtime_id"; then
                continue
            fi
            if ! prepare_directory_skill_target "$skills_dir" "$skill_name"; then
                continue
            fi
            ln -sfn "$skill_dir" "$skills_dir/$skill_name"
            count=$((count + 1))
        fi
    done

    # Install file-based skills (.SKILL.md files)
    for skill_file in "$INSTALL_DIR/skills"/*.SKILL.md; do
        if [ -f "$skill_file" ]; then
            skill_name=$(basename "$skill_file" .SKILL.md)
            if ! skill_supports_runtime "$skill_file" "$runtime_id"; then
                continue
            fi
            if ! prepare_file_skill_target "$skills_dir" "$skill_name"; then
                continue
            fi
            ln -sfn "$skill_file" "$skills_dir/$skill_name/SKILL.md"
            count=$((count + 1))
        fi
    done

    success "Installed $count skills for $runtime_name"
}

# Install all skills
install_all_skills() {
    if target_includes_claude; then
        install_all_skills_to_dir "$CLAUDE_SKILLS_DIR" "Claude Code"
    fi

    if target_includes_codex; then
        prune_legacy_codex_skills
        install_all_skills_to_dir "$CODEX_SKILLS_DIR" "Codex"
    fi
}

# Install specific skills into one runtime target
install_skills_to_dir() {
    local skills_dir="$1"
    local runtime_name="$2"
    shift 2
    local runtime_id skill

    runtime_id=$(runtime_id_for_name "$runtime_name")

    info "Installing selected skills for $runtime_name: $*"

    local count=0

    for skill in "$@"; do
        validate_skill_name "$skill"

        # Check if directory-based skill
        if [ -f "$INSTALL_DIR/skills/$skill/SKILL.md" ]; then
            if ! skill_supports_runtime "$INSTALL_DIR/skills/$skill/SKILL.md" "$runtime_id"; then
                prune_managed_skill_target "$skills_dir" "$skill"
                warn "  ✗ $skill (not compatible with $runtime_name)"
                continue
            fi
            if ! prepare_directory_skill_target "$skills_dir" "$skill"; then
                continue
            fi
            ln -sfn "$INSTALL_DIR/skills/$skill" "$skills_dir/$skill"
            count=$((count + 1))
            info "  ✓ $skill"
        # Check if file-based skill
        elif [ -f "$INSTALL_DIR/skills/$skill.SKILL.md" ]; then
            if ! skill_supports_runtime "$INSTALL_DIR/skills/$skill.SKILL.md" "$runtime_id"; then
                prune_managed_skill_target "$skills_dir" "$skill"
                warn "  ✗ $skill (not compatible with $runtime_name)"
                continue
            fi
            if ! prepare_file_skill_target "$skills_dir" "$skill"; then
                continue
            fi
            ln -sfn "$INSTALL_DIR/skills/$skill.SKILL.md" "$skills_dir/$skill/SKILL.md"
            count=$((count + 1))
            info "  ✓ $skill"
        else
            error "Unknown skill: $skill. Run the installer with --list to see available skills."
        fi
    done

    success "Installed $count skills for $runtime_name"
}

# Install specific skills
install_skills() {
    local -a selected
    local i
    IFS=',' read -ra selected <<< "$1"

    # Validate the whole request before linking or pruning skills in either runtime.
    for i in "${!selected[@]}"; do
        selected[$i]=$(printf '%s' "${selected[$i]}" | xargs)
        validate_skill_name "${selected[$i]}"
        is_current_installable_skill "${selected[$i]}" ||
            error "Unknown skill: ${selected[$i]}. Run the installer with --list to see available skills."
    done

    if target_includes_claude; then
        install_skills_to_dir "$CLAUDE_SKILLS_DIR" "Claude Code" "${selected[@]}"
    fi

    if target_includes_codex; then
        prune_legacy_codex_skills
        install_skills_to_dir "$CODEX_SKILLS_DIR" "Codex" "${selected[@]}"
    fi
}

# Install all agents
install_agents() {
    info "Installing agents..."

    local count=0

    for agent_file in "$INSTALL_DIR/agents"/*.md; do
        if [ -f "$agent_file" ]; then
            agent_name=$(basename "$agent_file")
            ln -sfn "$agent_file" "$CLAUDE_AGENTS_DIR/$agent_name"
            count=$((count + 1))
        fi
    done

    success "Installed $count agents"
}

# List available skills
list_skills() {
    echo -e "\n${BLUE}Available Skills:${NC}\n"

    echo "Directory-based skills:"
    for skill_dir in "$INSTALL_DIR/skills"/*/; do
        if [ -f "$skill_dir/SKILL.md" ]; then
            echo "  - $(basename "$skill_dir")"
        fi
    done

    echo -e "\nFile-based skills:"
    for skill_file in "$INSTALL_DIR/skills"/*.SKILL.md; do
        if [ -f "$skill_file" ]; then
            echo "  - $(basename "$skill_file" .SKILL.md)"
        fi
    done
}

# Uninstall
uninstall_from_skills_dir() {
    local skills_dir="$1"

    for skill_path in "$skills_dir"/*; do
        [ -e "$skill_path" ] || [ -L "$skill_path" ] || continue

        if remove_managed_skill_link "$skill_path"; then
            continue
        fi
    done
}

uninstall() {
    warn "Uninstalling Spellbook..."

    if target_includes_claude; then
        uninstall_from_skills_dir "$CLAUDE_SKILLS_DIR"

        for agent_file in "$CLAUDE_AGENTS_DIR"/*.md; do
            if [ -L "$agent_file" ]; then
                target=$(readlink -f "$agent_file" 2>/dev/null || readlink "$agent_file" 2>/dev/null)
                if is_managed_path "$target"; then
                    rm -f "$agent_file"
                fi
            fi
        done
    fi

    if target_includes_codex; then
        uninstall_from_skills_dir "$CODEX_SKILLS_DIR"
        prune_legacy_codex_skills
    fi

    if [ "$TARGET" = "all" ]; then
        rm -rf "$INSTALL_DIR"
        rm -rf "$LEGACY_INSTALL_DIR"
    else
        warn "Leaving shared source checkout at $INSTALL_DIR; use --target all --uninstall to remove it"
    fi

    success "Spellbook uninstalled for target: $TARGET"
}

# Print usage
usage() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --target TARGET       Install target: claude, codex, or all (default: claude)"
    echo "  --version VERSION     Release tag (e.g. v0.2.0), latest, or main (default: main)"
    echo "  --all                 Install all skills and supported agents"
    echo "  --skills SKILL_LIST   Install specific skills (comma-separated)"
    echo "  --agents              Install only Claude Code agents"
    echo "  --list                List available skills"
    echo "  --validate            Validate skill registry and metadata"
    echo "  --uninstall           Remove Spellbook symlinks for the selected target"
    echo "  --help                Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0 --target all --all"
    echo "  $0 --target all --version latest"
    echo "  $0 --target codex --skills typescript-project,python-project"
    echo "  $0 --list"
}

parse_args() {
    POSITIONAL=()
    while [ $# -gt 0 ]; do
        case "$1" in
            --target)
                if [ -z "${2:-}" ]; then
                    error "Please provide a target: claude, codex, or all"
                fi
                TARGET="$2"
                shift 2
                ;;
            --version)
                if [ -z "${2:-}" ]; then
                    error "Please provide a version: a release tag such as v0.2.0, latest, or main"
                fi
                SPELLBOOK_VERSION="$2"
                shift 2
                ;;
            *)
                POSITIONAL+=("$1")
                shift
                ;;
        esac
    done

    set -- "${POSITIONAL[@]}"
    # Validate the whole operation before dispatch, especially before uninstall.
    if [[ "${1:-}" == "--skills" ]]; then
        if [[ -z "${2:-}" || "$2" == -* ]]; then
            error "Please provide a comma-separated list of skills"
        fi
        if (( $# > 2 )); then
            error "Unexpected argument after skill list: $3"
        fi
    elif (( $# > 1 )); then
        error "Unexpected argument after $1: $2"
    fi
    PARSED_ARGS=("$@")
}

install_supported_agents() {
    if target_includes_claude; then
        install_agents
    elif [ "$TARGET" = "codex" ]; then
        warn "Agents are Claude Code-specific; skipping agents for Codex target"
    fi
}

# Main
main() {
    parse_args "$@"
    set -- "${PARSED_ARGS[@]}"

    print_banner
    validate_target
    validate_version

    if [ $# -eq 0 ]; then
        check_prerequisites
        setup_repo
        check_skill_conflicts
        validate_registry
        setup_directories
        install_all_skills
        install_supported_agents
    else
        case "$1" in
            --all)
                check_prerequisites
                setup_repo
                check_skill_conflicts
                validate_registry
                setup_directories
                install_all_skills
                install_supported_agents
                ;;
            --skills)
                check_prerequisites
                setup_repo
                check_skill_conflicts
                validate_registry
                setup_directories
                install_skills "$2"
                ;;
            --agents)
                check_prerequisites
                setup_repo
                setup_directories
                install_supported_agents
                ;;
            --list)
                check_prerequisites
                setup_repo
                check_skill_conflicts
                list_skills
                exit 0
                ;;
            --validate)
                check_prerequisites
                setup_repo
                check_skill_conflicts
                validate_registry
                exit 0
                ;;
            --uninstall)
                uninstall
                exit 0
                ;;
            --help|-h)
                usage
                exit 0
                ;;
            *)
                error "Unknown option: $1\nRun '$0 --help' for usage."
                ;;
        esac
    fi

    echo ""
    success "Installation complete!"
    echo ""
    info "Next steps:"
    if target_includes_claude; then
        echo "  - Claude Code: type '/' to see installed skills"
    fi
    if target_includes_codex; then
        echo "  - Codex: restart Codex so it reloads $CODEX_SKILLS_DIR"
    fi
    echo "  - Start using skills like /typescript-project"
    echo ""
    info "Installation directory: $INSTALL_DIR"
    if target_includes_claude; then
        info "Claude skills directory: $CLAUDE_SKILLS_DIR"
    fi
    if target_includes_codex; then
        info "Codex skills directory: $CODEX_SKILLS_DIR"
    fi
    echo ""
}

# Bash leaves BASH_SOURCE empty when reading the installer from stdin.
if [[ -z "${BASH_SOURCE[0]:-}" || "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
