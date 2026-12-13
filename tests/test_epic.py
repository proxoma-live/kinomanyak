import json
from pathlib import Path
import pytest
from conftest import Fake, answer
import kino


def test_dataset_and_normalization():
    from data.large import build
    films = json.loads(Path("films_big.json").read_text())
    assert films == build()
    assert len(films) == len({f["id"] for f in films}) >= 1000
    assert all(f["genres"] and f["languages"] and f["countries"] and f["description"]
               and f["year"] > 1800 and f["minutes"] > 0 for f in films)
    assert all("Drama" not in f["genres"] and "US" not in f["countries"] for f in films)


def test_retrieval(films, journal):
    films[0].update(description="A dog finds a lost child.", title="Lucky")
    films[1].update(description="A musician returns to the city.", title="Music")
    assert kino.candidates("про собаку", films, k=1) == ["kz-01"]
    assert kino.candidates("ит туралы кино", films, k=1) == ["kz-01"]
    assert kino.candidates("Комедия на казахском до 100 минут",films) == ["kz-04"]
    assert kino.candidates("Фильм 2065 года", films) == []
    assert kino.candidates("приключения", films, k=0) == []


def test_small_prompt(journal):
    films = kino.catalog()
    ids = kino.candidates("кино", films)
    assert len(ids) == len(set(ids)) == 30
    alien = next(f for f in films if f["id"] not in ids)
    client = Fake(answer(ids[0]), answer(alien["id"]))
    assert kino.pick_big(client, "m", "кино", films) == ("ok", [ids[0]])
    assert journal()[-1]["request"]["catalog"] == ids
    assert alien["title"] not in str(client.calls[-1]["messages"])
    assert kino.pick_big(client, "m", "кино", films) == ("invalid", [])


def test_recall_and_evidence(films, journal, tmp_path):
    from epic import recall
    from evidence import collect
    from benchmark import measure
    cases = [{"query":"драма","expect":{"must":["kz-02"]}},
             {"query":"2031 год","expect":{"no_match":True}}]
    assert recall(films, cases) == (1, 1)
    path = tmp_path/"runs.jsonl"
    measure(Fake(answer("kz-02"),answer(status="no_match")), "m", films, cases, 1, path)
    rows = collect(path, cases, films, "m", 1, "rare")
    assert len(rows) == 4
    with pytest.raises(ValueError):
        collect(path, cases, films, "m", 3, "rare")
    with pytest.raises(ValueError):
        collect(path, cases, films[2:], "m", 1, "rare")


def test_reuse_without_stale_vectors(films, journal):
    from retrieval import document_vector
    document_vector.cache_clear()
    client = Fake(answer("kz-02"), answer("kz-02"))
    kino.pick_big(client, "m", "про чабана", films)
    before = document_vector.cache_info()
    films[1]["description"] = "A new story about a musician."
    kino.pick_big(client, "m", "про музыку", films)
    after = document_vector.cache_info()
    assert after.hits - before.hits == len(films)-1
    assert after.misses - before.misses == 1
    assert len(client.calls) == 2
