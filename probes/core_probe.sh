#!/bin/sh
set -eu
ver="$(blood --version)"
case "$ver" in
  *0.0.25*) ;;
  *) echo "unexpected blood version: $ver" >&2; exit 1 ;;
esac
printf 'PROBE_OK toolchain=0.0.25\n'
printf 'PROBE_OK version=%s\n' "$(printf '%s' "$ver" | awk '{print $2}')"
printf 'PROBE_OK cwd=%s\n' "$(pwd -P)"
