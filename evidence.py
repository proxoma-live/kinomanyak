"""Import only complete and validated benchmark files, keeping Common data."""
import json
from collections import Counter
from pathlib import Path

from benchmark import CLOUD, CLOUD2, batches, read, report
from kino import DEFAULT, LOCAL, ROOT, Filters, candidates, catalog


def collect(path, cases, films, model, runs, kind):
    rows = read(path)
    groups = list(batches(rows, cases))
    if len(groups) != runs * len(cases):
        raise ValueError("Несовпадение числа запросов")
    for i, group in enumerate(groups):
        if any(row["model"] != model for row in group):
            raise ValueError("Несовпадение модели")
        expected = ["filters", "choice"] if kind == "rare" else ["choice"]
        if [r["step"] for r in group] != expected:
            raise ValueError("Неполные этапы запроса")
        row = group[-1]
        if row["outcome"].startswith("error_") or row["outcome"] == "no_connection":
            raise ValueError("Ошибка подключения или API")
        if kind == "rare":
            filters = Filters.model_validate(group[0]["filters"])
            ids = [f["id"] for f in films if filters.accepts(f)]
        elif kind == "top30":
            ids = candidates(cases[i % len(cases)]["query"], films)
        else:
            ids = [f["id"] for f in films]
        if row["request"]["catalog"] != ids or not set(row["ids"]).issubset(ids):
            raise ValueError("Несовпадение каталога")
        if (row["outcome"] == "ok") != bool(row["ids"]):
            raise ValueError("Несовпадение исхода и выдачи")
    return rows


def main():
    folder = ROOT/".bench"
    cases = json.loads((ROOT/"queries.json").read_text(encoding="utf-8"))
    small = catalog()
    big = json.loads((ROOT/"films_big.json").read_text(encoding="utf-8"))
    journal = ROOT/"calls.jsonl"
    rows = read(journal)
    md = ROOT/"README.md"
    start = "<!-- measurements -->"
    head = md.read_text(encoding="utf-8").split(start)[0].rstrip()
    lines = [start, "## Измеренные результаты дополнительных прогонов", "",
             "| Режим | Модель | Прогонов | Верно | Чужие ID | Нарушения | Вход / выход | Секунды | USD¹ |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    extra = []
    for name, mode, model, runs, films in [
        ("reliability","common",LOCAL,5,small), ("cloud","rare",CLOUD,5,small),
        ("cloud2","rare",CLOUD2,3,small), ("ollama","rare",DEFAULT,3,small),
        ("top30","top30",CLOUD,1,big), ("full","full",CLOUD,1,big)]:
        path = folder/f"{name}.jsonl"
        if not path.exists():
            continue
        choices_count = sum(r["step"] == "choice" for r in read(path))
        expected_runs = 3 if name == "cloud" and choices_count == 3 * len(cases) else runs
        if choices_count < expected_runs * len(cases):
            print(f"{name}: прогон ещё не завершён")
            continue
        verified = collect(path, cases, films, model, expected_runs, mode)
        rows = [row for row in rows if row.get("experiment") != name]
        rows.extend(dict(r, experiment=name) for r in verified)
    for name in dict.fromkeys(row["experiment"] for row in rows if "experiment" in row):
        group = [r for r in rows if r.get("experiment") == name]
        folder.mkdir(exist_ok=True)
        path = folder/"summary.jsonl"
        if name == "cloud" and sum(r["step"] == "choice" for r in group) == 5 * len(cases):
            rare_slice = [row for batch in list(batches(group, cases))[:3 * len(cases)] for row in batch]
            path.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rare_slice), encoding="utf-8")
            rare_stats = report(path, cases)
            if rare_stats["usd"] is None:
                rare_stats["usd"] = "неизвестна"
            lines.append(("| cloud (3x Rare) | {model} | {runs} | {passed}/{n} | {unknown} | {violations} "
                          "| {input} / {output} | {seconds} | {usd} |").format(**rare_stats))
        path.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in group), encoding="utf-8")
        stats = report(path, cases)
        if stats["usd"] is None:
            stats["usd"] = "неизвестна"
        lines.append(("| " + name + " | {model} | {runs} | {passed}/{n} | {unknown} | {violations} "
                      "| {input} / {output} | {seconds} | {usd} |").format(**stats))
        if stats["runs"] == 5:
            n = len(cases)
            extra.append(f"В первом прогоне пройдено {stats['first']}/{n} ({stats['first']/n:.1%}). "
                         f"Во всех пяти — {stats['all']}/{n} ({stats['all']/n:.1%}).")
    if not any("experiment" in r for r in rows):
        raise SystemExit("Нет полных измерений для импорта.")
    if (folder/"tokens.json").exists():
        tokens = json.loads((folder/"tokens.json").read_text())["tokens"]
        extra.append(f"Полный каталог по счётчику Gemini занял {tokens} токенов.")
    lines += ["", "¹ Для Gemini приведена оценка по стандартному тарифу без скидок и бесплатной квоты. "
              "Для локальной модели указана плата за API.", "", *extra, "",
              f"Общий журнал содержит {len(rows)} вызовов. Исходы {dict(Counter(r['outcome'] for r in rows))}. "
              f"Модели {dict(Counter(r['model'] for r in rows))}. "
              f"Сумма оценок ${sum(r.get('usd') or 0 for r in rows):.4f}. "
              f"Чужих ID {sum(len(r['rejected']) for r in rows)}."]
    tmp = journal.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
    tmp.replace(journal)
    md.write_text(head+"\n\n"+"\n".join(lines)+"\n",encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
