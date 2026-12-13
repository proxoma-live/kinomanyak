"""Summarize the journal, keeping experiments separate."""
import argparse
import json
from benchmark import estimate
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
        charges = [estimate(r) for r in group]
        price = "неизвестна" if None in charges else f"${sum(charges):.6f}"
        print(model, step, len(group), dict(counts),
              f"токены вход/выход={tokens[0]}/{tokens[1]} цена={price}",
              f"секунд={sum(r['seconds'] for r in group):.2f}",
              f"отклонено={sum(len(r['rejected']) for r in group)}")


def audit(rows, cases):
    from check import passed
    choices = [r for r in rows if r["step"] == "choice" and "experiment" not in r]
    if [r["request"]["query"] for r in choices] != [c["query"] for c in cases]:
        raise ValueError("Нужен один полный прогон в порядке queries.json")
    if len({r["model"] for r in choices}) != 1:
        raise ValueError("В прогоне разные модели")
    scores = []
    for n, (row, case) in enumerate(zip(choices, cases), 1):
        score = passed(row["outcome"], row["ids"], case["expect"])
        if not score:
            print(f"№{n} {case['query']} → {row['outcome']} {row['ids']}, ожидание {case['expect']}")
        scores.append(score)
    print(f"Пройдено {sum(scores)}/{len(scores)} ({sum(scores)/len(scores):.1%})")
    if any("experiment" in row for row in rows):
        from evidence import verified_reports
        from kino import ROOT, catalog
        big = json.loads((ROOT/"films_big.json").read_text(encoding="utf-8"))
        for name, stats in verified_reports(rows, cases, catalog(), big):
            print(f"{name}: {stats['passed']}/{stats['n']}, "
                  f"первый {stats['first']}/{len(cases)}, все {stats['all']}/{len(cases)}")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--log", type=Path, default=Path("calls.jsonl"))
    args = parser.parse_args()
    with args.log.open(encoding="utf-8") as log:
        rows = [json.loads(line) for line in log if line.strip()]
    summarize(rows)
    if args.audit:
        queries = Path(__file__).with_name("queries.json")
        try:
            audit(rows, json.loads(queries.read_text(encoding="utf-8")))
        except (KeyError, ValueError, TypeError) as exc:
            parser.error(str(exc))
