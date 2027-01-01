#!/bin/sh
set -eu

REPO="${AGS_REPO:-Effizienzal/agent-search}"
VERSION="${AGS_VERSION:-latest}"
INSTALL_DIR="${AGS_INSTALL_DIR:-$HOME/.local/bin}"

DRY_RUN=0
UNINSTALL=0
INSTALL_SKILL=1
AGENTS_MD_MODE="ask"

usage() {
    cat <<'EOF'
Usage: install.sh [OPTIONS]

Install agent-search (ags) from GitHub Releases.

Options:
  --version <tag>     Release tag to install (default: latest)
  --prefix <dir>      Install root; binary goes to <dir>/bin unless <dir> ends in /bin
  --install-skill     Install SKILL.md into detected harness skill dirs (default: on)
  --no-install-skill  Skip installing SKILL.md
  --update-agents-md  Add/update the ags guidance block in AGENTS.md without prompting
  --no-agents-md      Do not prompt or modify AGENTS.md
  --dry-run           Print planned target, URL, install dir, and skill dirs; do not modify
  --uninstall         Remove agent-search and ags from the install dir
  -h, --help          Show this help

Environment:
  AGS_REPO, AGS_VERSION, AGS_INSTALL_DIR, AGS_BASE_URL
EOF
}

err() {
    echo "install.sh: $*" >&2
    exit 1
}

need_cmd() {
    command -v "$1" >/dev/null 2>&1 || err "required command not found: $1"
}

detect_target() {
    os="$(uname -s)"
    arch="$(uname -m)"
    case "$os:$arch" in
        Darwin:arm64)
            echo "darwin-arm64"
            ;;
        Darwin:x86_64)
            # Rosetta 2 reports x86_64 on Apple Silicon; sysctl.proc_translated == 1 means translated.
            if [ "$(sysctl -n sysctl.proc_translated 2>/dev/null || true)" = "1" ]; then
                echo "darwin-arm64"
            else
                err "prebuilt Intel macOS binaries are not published yet (Blood 0.0.25 is arm64-only on macOS); build from source or cross-compile"
            fi
            ;;
        Linux:x86_64|Linux:amd64)
            echo "linux-x86_64"
            ;;
        Linux:aarch64|Linux:arm64)
            echo "linux-arm64"
            ;;
        *)
            err "unsupported platform: $os $arch"
            ;;
    esac
}

verify_sha256() {
    file="$1"
    sums="$2"
    expected="$(awk -v f="$file" '$2 == f || $2 == "*" f { print $1; exit }' "$sums")"
    [ -n "$expected" ] || err "checksum entry not found for $file"
    if command -v sha256sum >/dev/null 2>&1; then
        actual="$(sha256sum "$file" | awk '{ print $1 }')"
    elif command -v shasum >/dev/null 2>&1; then
        actual="$(shasum -a 256 "$file" | awk '{ print $1 }')"
    else
        err "need sha256sum or shasum to verify release checksum"
    fi
    [ "$actual" = "$expected" ] || err "SHA-256 mismatch for $file (expected $expected, got $actual)"
}

# Parse flags before any download.
while [ $# -gt 0 ]; do
    case "$1" in
        --version)
            [ $# -ge 2 ] || err "--version requires a value"
            VERSION="$2"
            shift 2
            ;;
        --prefix)
            [ $# -ge 2 ] || err "--prefix requires a value"
            prefix="$2"
            while [ "$prefix" != "/" ] && [ "${prefix%/}" != "$prefix" ]; do
                prefix="${prefix%/}"
            done
            case "$prefix" in
                */bin) INSTALL_DIR="$prefix" ;;
                *) INSTALL_DIR="$prefix/bin" ;;
            esac
            shift 2
            ;;
        --install-skill)
            INSTALL_SKILL=1
            shift
            ;;
        --no-install-skill)
            INSTALL_SKILL=0
            shift
            ;;
        --update-agents-md)
            AGENTS_MD_MODE="yes"
            shift
            ;;
        --no-agents-md)
            AGENTS_MD_MODE="no"
            shift
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        --uninstall)
            UNINSTALL=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            err "unknown option: $1 (try --help)"
            ;;
    esac
done

if [ "$UNINSTALL" = "1" ]; then
    rm -f "$INSTALL_DIR/agent-search" "$INSTALL_DIR/ags"
    echo "Removed agent-search and ags from $INSTALL_DIR"
    exit 0
fi

target="$(detect_target)"
if [ "$VERSION" = "latest" ]; then
    base_url="https://github.com/$REPO/releases/latest/download"
    archive="agent-search-$target.tar.gz"
else
    case "$VERSION" in
        v*) tag="$VERSION" ;;
        *) tag="v$VERSION" ;;
    esac
    base_url="https://github.com/$REPO/releases/download/$tag"
    archive="agent-search-$tag-$target.tar.gz"
fi

# Allow overriding base URL for local smoke testing without network access.
if [ -n "${AGS_BASE_URL:-}" ]; then
    base_url="$AGS_BASE_URL"
fi

detect_skill_dirs() {
    found=""
    # Project-local harness directories (only when present).
    for pair in ".agents:skills/ags" ".claude:skills/ags" ".opencode:skills/ags" ".cursor:skills/ags"; do
        base="${pair%%:*}"
        sub="${pair#*:}"
        if [ -d "$base" ]; then
            found="${found}${base}/${sub}
"
        fi
    done
    # User-global harness directories (only when parent harness dir exists).
    for pair in "$HOME/.agents:skills/ags" "$HOME/.claude:skills/ags" "$HOME/.hermes:skills/ags" "$HOME/.config/opencode:skills/ags" "$HOME/.cursor:skills/ags" "$HOME/.gemini:skills/ags" "$HOME/.gemini/config:skills/ags"; do
        base="${pair%%:*}"
        sub="${pair#*:}"
        if [ -d "$base" ]; then
            found="${found}${base}/${sub}
"
        fi
    done
    # If no harness directory was detected yet, default to ~/.agents/skills/ags.
    if [ -z "$found" ]; then
        found="$HOME/.agents/skills/ags
"
    fi
    printf '%s' "$found"
}

install_skill_files() {
    src_skill="$1"
    if [ ! -f "$src_skill" ]; then
        echo "Warning: SKILL.md not found in release archive; skipping skill install." >&2
        return 0
    fi
    dirs="$(detect_skill_dirs)"
    printf '%s\n' "$dirs" | while IFS= read -r dest; do
        [ -n "$dest" ] || continue
        if [ -L "$dest" ]; then
            rm -f "$dest"
        fi
        mkdir -p "$dest"
        cp "$src_skill" "$dest/SKILL.md.tmp"
        chmod 644 "$dest/SKILL.md.tmp"
        mv "$dest/SKILL.md.tmp" "$dest/SKILL.md"
        echo "Installed SKILL.md to $dest/SKILL.md"
    done
}

agents_md_block() {
    cat <<'EOF'
<!-- ags:begin -->
## Code Search & Reading: Use `ags` (agent-search)

Prefer `ags` over `rg`/`grep`/`fd`/`find`/`ls`/`cat`/`head`/`tail`/`sed`:
- `ags glob [PAT...] [--depth MIN..MAX] [--tree-summary] [--tokens] [--code-only|--docs-only] --format text`
- `ags grep PAT [-e PAT ...] [--patterns-file PATH] [--loc|--counts|--scope --kind|--snippet] [--filter-kind K] [PATH...] --format text`
- `ags read PATH:A-B [PATH2:C-D ...] [--raw] [--outline] [--history[=N]] --format text` (or `--stdin [--trace]`)
- `ags find [WORDS...] [--name GLOB --path GLOB --content PAT --modified-since SPEC --changed] --format text`
- `ags graph index|symbol|callers|callees|impact|path SYM` (`[optional]`; run `graph index` first)
Load the `ags` skill (`SKILL.md`) for exit codes (`0`/`1`/`2`), `--spill auto|off`, and traps.
<!-- ags:end -->
EOF
}

update_agents_md_file() {
    target_file="$1"
    block="$(agents_md_block)"
    tmp_md="$(mktemp)"
    if [ -f "$target_file" ]; then
        awk '
            /^<!-- ags:begin -->$/ { skip=1; next }
            /^<!-- ags:end -->$/ { skip=0; next }
            !skip { print }
        ' "$target_file" > "$tmp_md"
        if [ -s "$tmp_md" ]; then
            printf '\n' >> "$tmp_md"
        fi
    fi
    printf '%s\n' "$block" >> "$tmp_md"
    mv "$tmp_md" "$target_file"
    echo "Updated $target_file with ags guidance"
}

maybe_update_agents_md() {
    target_file="AGENTS.md"
    if [ "$AGENTS_MD_MODE" = "no" ]; then
        return 0
    fi
    if [ "$AGENTS_MD_MODE" = "yes" ]; then
        update_agents_md_file "$target_file"
        return 0
    fi
    # Interactive prompt only when a controlling terminal is available (works with curl | sh).
    if [ -t 1 ] && [ -r /dev/tty ]; then
        printf "Add recommended ags instructions to %s? [Y/n] " "$target_file" > /dev/tty
        IFS= read -r answer < /dev/tty || answer="n"
        case "$answer" in
            ""|y|Y|yes|YES|Yes)
                update_agents_md_file "$target_file"
                ;;
            *)
                echo "Skipped $target_file (pass --update-agents-md later to add it)"
                ;;
        esac
    else
        echo "Skipped $target_file (non-interactive shell; re-run with --update-agents-md to add recommended ags guidance)"
    fi
}

if [ "$DRY_RUN" = "1" ]; then
    echo "target: $target"
    echo "url: $base_url/$archive"
    echo "install_dir: $INSTALL_DIR"
    echo "install_skill: $INSTALL_SKILL"
    if [ "$INSTALL_SKILL" = "1" ]; then
        printf '%s\n' "$(detect_skill_dirs)" | while IFS= read -r d; do
            [ -n "$d" ] && echo "skill_dir: $d"
        done
    fi
    echo "agents_md: $AGENTS_MD_MODE"
    exit 0
fi

need_cmd curl
need_cmd tar
need_cmd mktemp

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# SHA256SUMS.txt is fetched from the same origin as the archive: it verifies
# integrity/corruption and mirrors release metadata, not an independent trust root.
echo "Downloading $archive from $base_url..."
curl -fsSL "$base_url/$archive" -o "$tmp/$archive"
curl -fsSL "$base_url/SHA256SUMS.txt" -o "$tmp/SHA256SUMS.txt"

(
    cd "$tmp"
    verify_sha256 "$archive" "SHA256SUMS.txt"
)

mkdir -p "$tmp/extract"
tar -xzf "$tmp/$archive" -C "$tmp/extract"
[ -x "$tmp/extract/agent-search" ] || err "archive missing executable agent-search binary"

mkdir -p "$INSTALL_DIR"
cp "$tmp/extract/agent-search" "$INSTALL_DIR/agent-search.tmp"
chmod 755 "$INSTALL_DIR/agent-search.tmp"
mv "$INSTALL_DIR/agent-search.tmp" "$INSTALL_DIR/agent-search"
ln -sf "agent-search" "$INSTALL_DIR/ags"

echo "Installed agent-search and ags to $INSTALL_DIR"
"$INSTALL_DIR/ags" --version

if [ "$INSTALL_SKILL" = "1" ]; then
    skill_src="$tmp/extract/skills/ags/SKILL.md"
    if [ ! -f "$skill_src" ] && [ -f "$tmp/extract/SKILL.md" ]; then
        skill_src="$tmp/extract/SKILL.md"
    fi
    install_skill_files "$skill_src"
fi

maybe_update_agents_md

case ":$PATH:" in
    *":$INSTALL_DIR:"*) ;;
    *)
        echo ""
        echo "Add $INSTALL_DIR to your PATH:"
        echo "  export PATH=\"$INSTALL_DIR:\$PATH\""
        ;;
esac
