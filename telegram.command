#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
export MODEL=qwen3.5:4b
uv run --frozen bot.py
