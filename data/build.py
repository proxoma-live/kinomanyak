"""Rebuild films.json from transcribed infobox fields and original summaries."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COUNTRIES = dict(zip(
    "United States|United Kingdom|Japan|South Korea|Australia|Hungary|Jordan|Russia|Kazakhstan|Germany|Mongolia".split("|"),
    "США|Великобритания|Япония|Южная Корея|Австралия|Венгрия|Иордания|Россия|Казахстан|Германия|Монголия".split("|"),
    strict=True,
))
LANGUAGES = dict(zip("English Japanese Korean Russian Kazakh".split(),
                     "английский японский корейский русский казахский".split(), strict=True))
GENRES = dict(zip(
    "Animation Family Comedy Adventure Fantasy SciFi Action Romance Drama Thriller Horror Mystery War History Music Musical Crime Documentary".split(),
    "мультфильм семейный комедия приключения фэнтези фантастика боевик мелодрама драма триллер ужасы детектив военный исторический музыка мюзикл криминал документальный".split(),
    strict=True,
))


def build():
    films = json.loads((ROOT / "films_kz_example.json").read_text(encoding="utf-8"))
    sources = (ROOT / "sources.tsv").read_text(encoding="utf-8").splitlines()
    notes = (ROOT / "synopses.tsv").read_text(encoding="utf-8").splitlines()
    for row, note in zip(sources, notes, strict=True):
        fid, year, minutes, countries, languages, slug = row.split("\t")
        title, genres, description = note.split("\t")
        films.append(dict(id=fid, title=title, year=int(year), minutes=int(minutes),
                          genres=[GENRES[g] for g in genres.split()],
                          countries=[COUNTRIES[c] for c in countries.split(",")],
                          languages=[LANGUAGES[l] for l in languages.split(",")],
                          description=description, source="https://en.wikipedia.org/wiki/" + slug))
    return films


if __name__ == "__main__":
    (ROOT.parent / "films.json").write_text(
        json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
