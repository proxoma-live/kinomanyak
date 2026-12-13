"""Import only complete and validated benchmark files, keeping Common data."""
import json
from collections import Counter
from pathlib import Path

from benchmark import CLOUD, CLOUD2, estimate, read, statistics, verify
from kino import DEFAULT, LOCAL, ROOT, catalog


def collect(path, cases, films, model, runs, kind):
    rows = read(path)
    verify(rows, cases, films, model, runs, kind)
    return rows


def experiments(small, big):
    return {
        "reliability": ("common", LOCAL, (5,), small),
        "cloud": ("rare", CLOUD, (3, 5), small),
        "cloud2": ("rare", CLOUD2, (3,), small),
        "ollama": ("rare", DEFAULT, (3,), small),
        "top30": ("top30", CLOUD, (1,), big),
        "full": ("full", CLOUD, (1,), big),
    }


def verified_reports(rows, cases, small, big):
    configs = experiments(small, big)
    for name in dict.fromkeys(r["experiment"] for r in rows if "experiment" in r):
        if name not in configs:
            raise ValueError(f"Неизвестный эксперимент {name}")
        mode, model, allowed, films = configs[name]
        group = [r for r in rows if r.get("experiment") == name]
        stats = statistics(group, cases)
        if stats["runs"] not in allowed:
            raise ValueError(f"Неполный эксперимент {name}")
        verify(group, cases, films, model, stats["runs"], mode)
        if name == "cloud" and stats["runs"] == 5:
            yield "cloud (3x Rare)", statistics(group[:6 * len(cases)], cases)
        yield name, stats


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
    for name, (mode, model, allowed, films) in experiments(small, big).items():
        path = folder/f"{name}.jsonl"
        if not path.exists():
            continue
        incoming = read(path)
        previous = [r for r in rows if r.get("experiment") == name]
        n = sum(r["step"] == "choice" for r in incoming)
        if n not in {count*len(cases) for count in allowed} or len(incoming) < len(previous):
            print(f"{name}: неполный прогон, сохранены прежние данные")
            continue
        verify(incoming, cases, films, model, n // len(cases), mode)
        updated = [dict(r, experiment=name) for r in incoming]
        if updated != previous:
            rows = [r for r in rows if r.get("experiment") != name] + updated
    for name, stats in verified_reports(rows, cases, small, big):
        if stats["usd"] is None:
            stats["usd"] = "неизвестна"
        stats["rate"] = f"{stats['passed']/stats['n']:.1%}"
        lines.append(("| " + name + " | {model} | {runs} | {passed}/{n} ({rate}) | {unknown} | {violations} "
                      "| {input} / {output} | {seconds} | {usd} |").format(**stats))
        if stats["runs"] == 5:
            n = len(cases)
            extra.append(f"В первом прогоне пройдено {stats['first']}/{n} ({stats['first']/n:.1%}). "
                         f"Во всех пяти — {stats['all']}/{n} ({stats['all']/n:.1%}).")
    if not any("experiment" in r for r in rows):
        raise SystemExit("Нет полных измерений для импорта.")
    metadata = folder/"tokens.json"
    if not metadata.exists():
        metadata = ROOT/"results"/"tokens.json"
    if metadata.exists():
        tokens = json.loads(metadata.read_text())["tokens"]
        extra.append(f"Полный каталог по счётчику Gemini занял {tokens} токенов.")
    lines += ["", "¹ Для Gemini приведена оценка по стандартному тарифу без скидок и бесплатной квоты. "
              "Для локальной модели указана плата за API.", "", *extra, "",
              f"Общий журнал содержит {len(rows)} вызовов. Исходы {dict(Counter(r['outcome'] for r in rows))}. "
              f"Модели {dict(Counter(r['model'] for r in rows))}. "
              f"Сумма записанных полей usd — ${sum(r.get('usd') or 0 for r in rows):.4f}. "
              f"С учётом оценки для пропущенных цен — ${sum(estimate(r) or 0 for r in rows):.4f}. "
              f"Чужих ID {sum(len(r['rejected']) for r in rows)}."]
    tmp = journal.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
    tmp.replace(journal)
    md.write_text(head+"\n\n"+"\n".join(lines)+"\n",encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
