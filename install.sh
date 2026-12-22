#!/bin/sh
# Install the Python CLI on macOS, Linux or WSL.
set -eu

case "${1-}" in
  "") local_checkout=false ;;
  --local) local_checkout=true ;;
  *) echo 'Usage: sh install.sh [--local]' >&2; exit 2 ;;
esac

if ! command -v uv >/dev/null 2>&1; then
  PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$PATH"
  export PATH
fi
if ! command -v uv >/dev/null 2>&1; then
  echo 'Installing uv to manage Python for Melitra.'
  installer=$(mktemp)
  trap 'rm -f "$installer"' EXIT
  curl -fsSL https://astral.sh/uv/install.sh -o "$installer"
  sh "$installer"
fi
if "$local_checkout"; then
  checkout=$(CDPATH='' cd "$(dirname "$0")" && pwd)
  preview="${XDG_DATA_HOME:-$HOME/.local/share}/melitra-cli-preview"
  export UV_TOOL_DIR="$preview/tools" UV_TOOL_BIN_DIR="$preview/bin"
  export PATH="$UV_TOOL_BIN_DIR:$PATH"
  uv tool install --python '>=3.10' --editable "$checkout"
else
  uv tool install --upgrade --python '>=3.10' melitra
  uv tool update-shell
fi
tool_bin=$(uv tool dir --bin)
export PATH="$tool_bin:$PATH"
cli="$tool_bin/melitra"
echo "Installed CLI: $cli"
if ! "$local_checkout" && [ -t 0 ]; then
  printf 'Check daily for Melitra updates in the menu? [y/N] '
  read -r answer || answer=''
  case "$answer" in y|Y|yes|Yes|YES) "$cli" update --enable ;; esac
fi
exec "$cli" get-started
