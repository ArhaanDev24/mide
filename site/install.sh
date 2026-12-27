#!/bin/sh
# Installs mide for this user only. Nothing here needs an administrator password.
set -eu
site="${MIDE_SITE:?Copy the whole line from the mide website, including MIDE_SITE}"
wheel="mide-@VERSION@-py3-none-any.whl"

say() { printf '\n%s\n' "$1"; }

if ! command -v uv >/dev/null 2>&1; then
  say "Getting uv, the installer mide uses"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$PATH"
  export PATH
fi

say "Installing mide. It can take a few minutes the first time."
if ! uv tool install --force --python 3.12 --torch-backend auto "mide[model] @ $site/$wheel"; then
  say "The full install didn't work here, so trying the small one. It checks models but can't run them."
  uv tool install --force --python 3.12 "mide @ $site/$wheel"
fi
uv tool update-shell >/dev/null 2>&1 || true

say "Done. Open a new terminal window and type:  mide"
