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
# llama.cpp makes GGUF models small and fast. It is ready-made for most computers. Where it isn't, mide works without it.
get() { uv tool install --force --refresh-package mide --reinstall-package mide --python 3.12 "$@"; }
if ! get --torch-backend auto --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu --no-build-package llama-cpp-python "mide[model,gguf] @ $site/$wheel" \
  && ! get --torch-backend auto "mide[model] @ $site/$wheel"; then
  say "The full install didn't work here, so trying the small one. It checks models but can't run them."
  get "mide @ $site/$wheel"
fi
uv tool update-shell >/dev/null 2>&1 || true

say "Done. From now on, type  mide  in a new terminal window. Starting it now."
mide_bin="$(uv tool dir --bin)/mide"
if [ -z "${MIDE_NO_START:-}" ] && (: </dev/tty) 2>/dev/null; then
  exec "$mide_bin" </dev/tty
fi
