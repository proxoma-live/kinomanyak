"""Resumable evaluations. A completed query includes all of its model calls."""
import argparse
import json
import os
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from check import passed
from kino import ROOT, DEFAULT, Filters, candidates, catalog, configure, cost, pick, pick_big

CLOUD = "gemini-3.1-flash-lite"
CLOUD2 = "gemini-3.5-flash-lite"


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


def verify(rows, cases, films, model, runs, kind):
    """Validate both stages and the catalog actually available for each choice."""
    groups = list(batches(rows, cases))
    if runs is not None and len(groups) != runs * len(cases):
        raise ValueError("Несовпадение числа запросов")
    expected = ["filters", "choice"] if kind == "rare" else ["choice"]
    for i, group in enumerate(groups):
        if [r["step"] for r in group] != expected:
            raise ValueError("Неполные этапы запроса")
        run, case = divmod(i, len(cases))
        for r in group:
            if r["model"] != model:
                raise ValueError("Несовпадение модели")
            if kind != "common" and (r.get("run"), r.get("case")) != (run+1, case+1):
                raise ValueError("Неверная нумерация запроса")
        if kind == "rare":
            if group[0]["outcome"] != "ok" or "filters" not in group[0]:
                raise ValueError("Не получены фильтры")
            filters = Filters.model_validate(group[0]["filters"])
            ids = [f["id"] for f in films if filters.accepts(f)]
        elif kind == "top30":
            ids = candidates(cases[case]["query"], films)
        else:
            ids = [f["id"] for f in films]
        row = group[-1]
        shown = row["ids"]
        if row["request"]["catalog"] != ids or not set(shown).issubset(ids):
            raise ValueError("Несовпадение каталога")
        if len(shown) > 3 or len(shown) != len(set(shown)):
            raise ValueError("Некорректное число фильмов или повтор")
        if row["outcome"] not in {"ok", "no_match", "invalid", "length", "refusal", "clarify"}:
            raise ValueError("Некорректный исход или ошибка связи")
        if (row["outcome"] == "ok") != bool(shown):
            raise ValueError("Несовпадение исхода и выдачи")
    return len(groups)


def estimate(row):
    """Keep historical receipts immutable, including originally unknown prices."""
    if row.get("usd") is not None:
        return row["usd"]
    if row["model"] in {CLOUD, CLOUD2}:
        return cost(row["model"], row["usage"])
    return None


def measure(client, model, films, cases, runs, log, fn=pick, pause=0):
    log.parent.mkdir(parents=True, exist_ok=True)
    rows = read(log)
    kind = "top30" if fn is pick_big else "rare" if fn is pick else "full"
    done = verify(rows, cases, films, model, None, kind)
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
    return statistics(read(log), cases)


def statistics(rows, cases):
    charges = [estimate(r) for r in rows]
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
                usd=None if None in charges else round(sum(charges), 6),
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
