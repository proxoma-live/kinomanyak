"""Run the same labeled queries against the configured client."""
import argparse
import json
from collections import Counter
from kino import ROOT, catalog, configure, pick, journal_path


def passed(outcome, ids, expect):
    if expect.get("no_match"):
        return outcome == "no_match" and not ids
    must = set(expect.get("must", []))
    return (outcome == "ok" and bool(ids) and (not must or bool(must.intersection(ids)))
            and not set(ids).intersection(expect.get("forbid", [])))


def evaluate(client, model, films, cases, runs):
    results = []
    for run in range(runs):
        counts = Counter()
        scores = []
        rejected = violations = 0
        log = journal_path()
        start = log.stat().st_size if log.exists() else 0
        for n, case in enumerate(cases, 1):
            outcome, ids = pick(client, model, case["query"], films)
            counts[outcome] += 1
            ok = passed(outcome, ids, case["expect"])
            scores.append(ok)
            violations += bool(set(ids).intersection(case["expect"].get("forbid", [])))
            print(n, case["query"], outcome, ids, "✓" if ok else "✗", flush=True)
        with log.open("rb") as stream:
            stream.seek(start)
            rows = [json.loads(line) for line in stream]
        rejected = sum(len(row["rejected"]) for row in rows)
        violations += sum(len(r.get("violations", [])) for r in rows)
        print(f"Прогон {run+1}: ok={counts['ok']} no_match={counts['no_match']} "
              f"invalid={counts['invalid']} чужих id={rejected} запретов нарушено={violations} "
              f"пройдено={sum(scores)}/{len(cases)} ({sum(scores)/len(cases):.1%}) "
              f"секунд={sum(row['seconds'] for row in rows):.2f}")
        results.append(scores)
    print(f"Первый: {sum(results[0])}/{len(cases)}, "
          f"все {runs}: {sum(map(all, zip(*results)))}/{len(cases)}")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    evaluate(*configure(), catalog(), json.loads((ROOT / "queries.json").read_text(encoding="utf-8")),
             args.runs)
