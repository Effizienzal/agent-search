#!/bin/sh
# Idempotent installer/uninstaller for ags drop-in harness adoption files.
# Usage:
#   tools/install_harnesses.sh --install   --target-dir DIR
#   tools/install_harnesses.sh --uninstall --target-dir DIR
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
ACTION=
TARGET=
while [ $# -gt 0 ]; do
    case "$1" in
        --install) ACTION=install ;;
        --uninstall) ACTION=uninstall ;;
        --target-dir)
            [ $# -ge 2 ] || { echo "install_harnesses: --target-dir needs a value" >&2; exit 2; }
            TARGET=$2
            shift
            ;;
        --target-dir=*)
            TARGET=${1#*=}
            ;;
        -h|--help)
            echo "usage: $0 (--install|--uninstall) --target-dir DIR"
            exit 0
            ;;
        *)
            echo "install_harnesses: unknown argument: $1" >&2
            exit 2
            ;;
    esac
    shift
done

if [ -z "$ACTION" ] || [ -z "$TARGET" ]; then
    echo "usage: $0 (--install|--uninstall) --target-dir DIR" >&2
    exit 2
fi

STATE="$TARGET/.ags-harness-state"
FILES="bin/rg bin/fd harnesses/AGENT_CARD.md harnesses/opencode/ags-override.ts harnesses/pi/ags-override.ts harnesses/claude/pretool_bash_ags.sh"

source_for() {
    case "$1" in
        bin/rg) echo "$ROOT/shims/rg" ;;
        bin/fd) echo "$ROOT/shims/fd" ;;
        harnesses/AGENT_CARD.md) echo "$ROOT/harnesses/AGENT_CARD.md" ;;
        harnesses/opencode/ags-override.ts) echo "$ROOT/harnesses/opencode/ags-override.ts" ;;
        harnesses/pi/ags-override.ts) echo "$ROOT/harnesses/pi/ags-override.ts" ;;
        harnesses/claude/pretool_bash_ags.sh) echo "$ROOT/harnesses/claude/pretool_bash_ags.sh" ;;
    esac
}

is_exec() {
    case "$1" in
        bin/rg|bin/fd|harnesses/claude/pretool_bash_ags.sh) return 0 ;;
        *) return 1 ;;
    esac
}

if [ "$ACTION" = "install" ]; then
    if [ ! -d "$TARGET" ]; then
        mkdir -p "$TARGET"
        echo "root_created=1" > /dev/null
        ROOT_CREATED=1
    else
        ROOT_CREATED=0
    fi
    if [ ! -d "$STATE" ]; then
        mkdir -p "$STATE/backup"
        echo "root_created=$ROOT_CREATED" > "$STATE/meta"
        : > "$STATE/manifest"
        : > "$STATE/created_dirs"
        # Record directories that did not exist before install.
        for d in bin harnesses harnesses/opencode harnesses/pi harnesses/claude; do
            if [ ! -d "$TARGET/$d" ]; then
                echo "$d" >> "$STATE/created_dirs"
            fi
        done
    fi
    for f in $FILES; do
        src=$(source_for "$f")
        dst="$TARGET/$f"
        d=$(dirname "$f")
        [ "$d" = "." ] || mkdir -p "$TARGET/$d"
        if ! grep -q "^$f	" "$STATE/manifest" 2>/dev/null; then
            if [ -e "$dst" ] || [ -L "$dst" ]; then
                mkdir -p "$STATE/backup/$(dirname "$f")"
                cp -p "$dst" "$STATE/backup/$f"
                printf '%s\tpresent\n' "$f" >> "$STATE/manifest"
            else
                printf '%s\tabsent\n' "$f" >> "$STATE/manifest"
            fi
        fi
        cp "$src" "$dst"
        if is_exec "$f"; then chmod +x "$dst"; else chmod 644 "$dst"; fi
    done
    echo "installed ags harnesses into $TARGET"
    exit 0
fi

# Uninstall
if [ ! -d "$STATE" ]; then
    echo "no ags harness install state found in $TARGET"
    exit 0
fi
if [ -f "$STATE/manifest" ]; then
    while IFS='	' read -r f state; do
        [ -n "$f" ] || continue
        dst="$TARGET/$f"
        case "$state" in
            present)
                mkdir -p "$(dirname "$dst")"
                cp -p "$STATE/backup/$f" "$dst"
                ;;
            absent)
                rm -f "$dst"
                ;;
        esac
    done < "$STATE/manifest"
fi
ROOT_CREATED=0
[ -f "$STATE/meta" ] && ROOT_CREATED=$(sed -n 's/^root_created=//p' "$STATE/meta")
CREATED_DIRS=
if [ -f "$STATE/created_dirs" ]; then
    CREATED_DIRS=$(sort -r "$STATE/created_dirs")
fi
rm -rf "$STATE"
if [ "$ROOT_CREATED" = "1" ]; then
    rm -rf "$TARGET"
else
    if [ -n "$CREATED_DIRS" ]; then
        printf '%s\n' "$CREATED_DIRS" | while IFS= read -r d; do
            [ -n "$d" ] && [ -d "$TARGET/$d" ] && rmdir "$TARGET/$d" 2>/dev/null || true
        done
    fi
fi
echo "uninstalled ags harnesses from $TARGET"
