"""Resumable evaluations. A completed query includes all of its model calls."""
import argparse
import json
import os
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from check import passed
from kino import ROOT, DEFAULT, catalog, configure, pick

CLOUD = "gemini-3.1-flash-lite"
CLOUD2 = "gemini-3-flash-preview"


@contextmanager
def recording(path):
    previous = os.environ.get("KINO_LOG")
    os.environ["KINO_LOG"] = str(path)
    try:
        yield
    finally:
        if previous is None:
            del os.environ["KINO_LOG"]
        else:
            os.environ["KINO_LOG"] = previous


def read(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def batches(rows, cases):
    group = []
    count = 0
    for row in rows:
        if row["request"]["query"] != cases[count % len(cases)]["query"]:
            raise ValueError("Запросы или их порядок изменились")
        group.append(row)
        if row["step"] == "choice":
            yield group
            group = []
            count += 1
    if group:
        raise ValueError("Неполный запрос в журнале")


def measure(client, model, films, cases, runs, log, fn=pick, pause=0):
    log.parent.mkdir(parents=True, exist_ok=True)
    rows = read(log)
    if any(r["model"] != model for r in rows):
        raise ValueError("В журнале другая модель")
    done = len(list(batches(rows, cases)))
    part = log.with_suffix(".pending")
    for i in range(done, runs * len(cases)):
        case = cases[i % len(cases)]
        print(f"{model} {i+1}/{runs*len(cases)}", flush=True)
        for attempt in range(4):
            part.write_text("", encoding="utf-8")
            with recording(part):
                outcome, _ = fn(client, model, case["query"], films)
            calls = read(part)
            if outcome in {"no_connection", "error_401", "error_403", "error_404", "error_400"}:
                raise RuntimeError(f"{model}: {outcome}")
            if outcome == "error_429" or outcome.startswith("error_5"):
                if attempt == 3:
                    raise RuntimeError(f"{model}: {outcome}. Повторите запуск позже.")
                time.sleep(60 * (attempt+1))
                continue
            if not calls or calls[-1]["step"] != "choice":
                raise RuntimeError(f"{model}: фильтры не получены ({outcome})")
            break
        with log.open("a", encoding="utf-8") as output:
            for row in calls:
                row.update(run=i // len(cases) + 1, case=i % len(cases) + 1)
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
        part.unlink()
        if pause:
            time.sleep(pause)


def report(log, cases):
    rows = read(log)
    groups = list(batches(rows, cases))
    n = len(cases)
    if not groups or len(groups) % n or len({r["model"] for r in rows}) != 1:
        raise ValueError("Ожидается целое число прогонов одной модели")
    scores = []
    violations = 0
    for i, group in enumerate(groups):
        row = group[-1]
        expected = cases[i % n]["expect"]
        violations += len(row.get("violations", [])) + len(set(row["ids"]) & set(expected.get("forbid", [])))
        scores.append(passed(row["outcome"], row["ids"], expected))
    return dict(model=rows[0]["model"], n=len(groups), runs=len(groups)//n,
                passed=sum(scores), first=sum(scores[:n]),
                all=sum(all(scores[i::n]) for i in range(n)),
                unknown=sum(len(r["rejected"]) for r in rows), violations=violations,
                seconds=round(sum(r["seconds"] for r in rows), 2),
                input=sum(r["usage"].get("prompt_tokens", 0) for r in rows),
                output=sum(r["usage"].get("completion_tokens", 0) for r in rows),
                usd=None if any(r.get("usd") is None for r in rows) else round(sum(r["usd"] for r in rows), 6),
                outcomes=dict(Counter(g[-1]["outcome"] for g in groups)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["cloud", "cloud2", "ollama", "report"])
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    cases = json.loads((ROOT / "queries.json").read_text(encoding="utf-8"))
    models = {"cloud": CLOUD, "cloud2": CLOUD2, "ollama": DEFAULT}
    if args.target in models:
        client, model = configure(models[args.target])
        os.environ["KINO_MODE"] = "rare"
        measure(client, model, catalog(), cases, args.runs, ROOT/".bench"/f"{args.target}.jsonl",
                pause=10 if args.target in ("cloud", "cloud2") else 0)
    for name in models:
        path = ROOT/".bench"/f"{name}.jsonl"
        if path.exists():
            count = sum(r["step"] == "choice" for r in read(path))
            if count > 0 and count % len(cases) == 0:
                print(json.dumps(report(path, cases), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc))
