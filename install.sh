#!/bin/sh
set -eu

REPO="${AGS_REPO:-Effizienzal/agent-search}"
VERSION="${AGS_VERSION:-latest}"
INSTALL_DIR="${AGS_INSTALL_DIR:-$HOME/.local/bin}"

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
            err "prebuilt Intel macOS binaries are not published yet (Blood 0.0.25 is arm64-only on macOS); build from source or cross-compile"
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

need_cmd curl
need_cmd tar
need_cmd mktemp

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

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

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

case ":$PATH:" in
    *":$INSTALL_DIR:"*) ;;
    *)
        echo ""
        echo "Add $INSTALL_DIR to your PATH:"
        echo "  export PATH=\"$INSTALL_DIR:\$PATH\""
        ;;
esac
