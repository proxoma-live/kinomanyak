"""Normalize a CC0 subset of The Movies Dataset (see README for provenance)."""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent
COUNTRIES = dict(zip(
    "US GB FR AU DE CA ES IT RU JP KR CN IN SE NZ HK MX BR IE AT FI DK BE CH NL SU".split(),
    "США|Великобритания|Франция|Австралия|Германия|Канада|Испания|Италия|Россия|Япония|Южная Корея|Китай|Индия|Швеция|Новая Зеландия|Гонконг|Мексика|Бразилия|Ирландия|Австрия|Финляндия|Дания|Бельгия|Швейцария|Нидерланды|СССР".split("|"),
    strict=True))
LANGUAGES = dict(zip(
    "en fr es de it ru zh ja ko pt ar hi pl sv cn nl he el".split(),
    "английский французский испанский немецкий итальянский русский китайский японский корейский португальский арабский хинди польский шведский кантонский нидерландский иврит греческий".split(),
    strict=True))
GENRES = dict(zip(
    "Comedy|Romance|Adventure|Action|Thriller|Horror|Family|Animation|Drama|Crime|Fantasy|Science Fiction|War|Mystery|History|Western|Music|Documentary".split("|"),
    "комедия мелодрама приключения боевик триллер ужасы семейный мультфильм драма криминал фэнтези фантастика военный детектив исторический вестерн музыка документальный".split(),
    strict=True))


def build():
    films = json.loads((DATA.parent/"films.json").read_text(encoding="utf-8"))
    for line in (DATA/"movies_subset.jsonl").read_text(encoding="utf-8").splitlines():
        tmdb, imdb, title, year, minutes, genres, countries, languages, plot = json.loads(line)
        films.append(dict(id=f"tmdb-{tmdb}", title=title, year=year, minutes=minutes,
                          genres=[GENRES[g] for g in genres],
                          countries=[COUNTRIES[c] for c in countries],
                          languages=[LANGUAGES[l] for l in languages],
                          description=plot, source=f"https://www.imdb.com/title/{imdb}/"))
    return films


if __name__ == "__main__":
    (DATA.parent/"films_big.json").write_text(
        json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
