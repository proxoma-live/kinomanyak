#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
uv sync --frozen
mkdir -p .bench
uv run --frozen python benchmark.py cloud || echo "Gemini недоступен. Проверьте ключ и квоты."
if ! ollama list >/dev/null 2>&1; then
  open -a Ollama
  sleep 8
fi
ollama show qwen3.5:4b >/dev/null 2>&1 || ollama pull qwen3.5:4b
python3 -I check/kino_check.py . --live --json .bench/instructor.json || echo "См. .bench/instructor.json"
uv run --frozen python benchmark.py ollama
