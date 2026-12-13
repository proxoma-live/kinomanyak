"""Summarize the journal, keeping experiments separate."""
import json
from collections import Counter, defaultdict
from pathlib import Path


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["model"], row["step"]].append(row)
    for (model, step), group in groups.items():
        counts = Counter(r["outcome"] for r in group)
        tokens = [sum(r["usage"].get(k, 0) for r in group)
                  for k in ("prompt_tokens", "completion_tokens")]
        price = ("неизвестна" if any(r.get("usd") is None for r in group)
                 else f"${sum(r['usd'] for r in group):.6f}")
        print(model, step, len(group), dict(counts),
              f"токены вход/выход={tokens[0]}/{tokens[1]} цена={price}",
              f"секунд={sum(r['seconds'] for r in group):.2f}",
              f"отклонено={sum(len(r['rejected']) for r in group)}")


if __name__ == "__main__":
    with Path("calls.jsonl").open(encoding="utf-8") as log:
        summarize(json.loads(line) for line in log if line.strip())
