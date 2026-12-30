#!/bin/sh
set -eu

REPO="${AGS_REPO:-Effizienzal/agent-search}"
VERSION="${AGS_VERSION:-latest}"
INSTALL_DIR="${AGS_INSTALL_DIR:-$HOME/.local/bin}"

DRY_RUN=0
UNINSTALL=0
INSTALL_SKILL=0

usage() {
    cat <<'EOF'
Usage: install.sh [OPTIONS]

Install agent-search (ags) from GitHub Releases.

Options:
  --version <tag>     Release tag to install (default: latest)
  --prefix <dir>      Install root; binary goes to <dir>/bin unless <dir> ends in /bin
  --install-skill     Also copy SKILL.md as a real directory (no symlinks) into detected
                      harness skill dirs (.agents, .claude, ~/.hermes)
  --dry-run           Print planned target, URL, install dir, and skill dirs; do not download or modify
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

# Skill targets: real directories (no symlinks). Only include dirs for detected harnesses.
detect_skill_dirs() {
    skill_dirs=""
    if [ -d ".agents" ]; then
        skill_dirs="$skill_dirs .agents/skills/ags"
    fi
    if [ -d ".claude" ] || [ -d "$HOME/.claude" ]; then
        skill_dirs="$skill_dirs .claude/skills/ags"
    fi
    if [ -d "$HOME/.hermes" ]; then
        skill_dirs="$skill_dirs $HOME/.hermes/skills/ags"
    fi
    # Trim leading space.
    printf '%s\n' "${skill_dirs# }"
}

copy_or_fetch_skill() {
    script_dir="$1"
    dest="$2"
    mkdir -p "$dest"
    if [ -f "$script_dir/.agents/skills/ags/SKILL.md" ]; then
        cp "$script_dir/.agents/skills/ags/SKILL.md" "$dest/SKILL.md"
    else
        curl -fsSL "https://raw.githubusercontent.com/$REPO/main/.agents/skills/ags/SKILL.md" -o "$dest/SKILL.md"
    fi
    echo "Installed skill to $dest/SKILL.md"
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
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        --uninstall)
            UNINSTALL=1
            shift
            ;;
        --install-skill)
            INSTALL_SKILL=1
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

skill_dirs="$(detect_skill_dirs)"

if [ "$DRY_RUN" = "1" ]; then
    echo "target: $target"
    echo "url: $base_url/$archive"
    echo "install_dir: $INSTALL_DIR"
    echo "skill_dirs:${skill_dirs:+ $skill_dirs}"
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
    script_dir="$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd || true)"
    if [ -z "$skill_dirs" ]; then
        echo "No harness skill directories detected; set up .agents/, .claude/, or ~/.hermes/ and re-run with --install-skill"
    else
        for dest in $skill_dirs; do
            copy_or_fetch_skill "$script_dir" "$dest"
        done
    fi
fi

case ":$PATH:" in
    *":$INSTALL_DIR:"*) ;;
    *)
        echo ""
        echo "Add $INSTALL_DIR to your PATH:"
        echo "  export PATH=\"$INSTALL_DIR:\$PATH\""
        ;;
esac
