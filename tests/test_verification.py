import json

import pytest

from conftest import Fake, answer
from bot import Conversations
from kino import DEFAULT, catalog, pick
import benchmark


def test_qwen_limits_and_setting_do_not_hide_films(films, journal):
    client = Fake(answer("kz-01"))
    client.filters = {"year_from": 1990, "year_to": 1999}
    assert pick(client, DEFAULT, "история про спортсмена в девяностые", films) == ("ok", ["kz-01"])
    assert journal()[0]["filters"]["year_from"] is None
    assert journal()[0]["raw_filters"]["year_to"] == 1999
    assert all(c["reasoning_effort"] == "none" for c in client.calls)
    assert 0 < client.calls[0]["max_tokens"] < client.calls[1]["max_tokens"] <= 512
    assert "жанры" in client.calls[0]["messages"][0]["content"]
    assert "сюжет" in client.calls[0]["messages"][0]["content"]
    assert len(journal()[-1]["request"]["catalog"]) == len(films)


def test_release_date_kept(films, journal):
    client = Fake(answer(status="no_match"))
    client.filters = {"year_from": 1990, "year_to": 1999}
    pick(client, "m", "фильм, снятый в девяностые", films)
    assert journal()[-1]["request"]["catalog"] == []
    assert "raw_filters" not in journal()[0]


def test_fast_dialogue(journal):
    client = Fake(answer("kz-01"))
    bot = Conversations()
    assert bot.reply(client, DEFAULT, catalog(), 4, "Хочу кино").count("?") == 1
    assert not client.calls
    assert "Рэкетир" in bot.reply(client, DEFAULT, catalog(), 4, "про боксёра Саяна")
    assert len(journal()[-1]["request"]["catalog"]) <= 12


@pytest.mark.parametrize("problem", ["wrong_run", "cross_model", "invalid_filter", "duplicate", "over_limit", "bad_step"])
def test_experiment_integrity(problem, tmp_path, films, journal):
    from evidence import verify
    cases = [{"query":"драма","expect":{"must":["kz-01"]}}]
    log = tmp_path/"cloud.jsonl"
    benchmark.measure(Fake(answer("kz-01")), "m", films, cases, 1, log)
    rows = benchmark.read(log)
    verify(rows, cases, films, "m", 1, "rare")
    if problem == "wrong_run":
        rows[0]["run"] = 2
    elif problem == "cross_model":
        rows[0]["model"] = "other"
    elif problem == "invalid_filter":
        rows[0]["outcome"] = "invalid"
    elif problem == "duplicate":
        rows[1]["ids"] *= 2
    elif problem == "over_limit":
        rows[1]["ids"] = [f["id"] for f in films]
    else:
        rows[0]["step"] = "other"
    with pytest.raises(ValueError):
        verify(rows, cases, films, "m", 1, "rare")


def test_report_estimates_without_rewriting_measurements(films, tmp_path, journal):
    log = tmp_path/"measured.jsonl"
    cases = [{"query":"драма","expect":{"must":["kz-01"]}}]
    benchmark.measure(Fake(answer("kz-01")), benchmark.CLOUD2, films, cases, 1, log)
    rows = benchmark.read(log)
    for row in rows:
        row["usd"] = None
    before = json.dumps(rows)
    stats = benchmark.statistics(rows, cases)
    assert stats["usd"] == pytest.approx(0.000037)
    assert json.dumps(rows) == before


def test_mismatch_stops_resume(films, tmp_path, journal):
    log = tmp_path/"measured.jsonl"
    cases = [{"query":"драма","expect":{"must":["kz-01"]}}]
    benchmark.measure(Fake(answer("kz-01")), "m", films, cases, 1, log)
    with pytest.raises(ValueError):
        benchmark.measure(Fake(), "m", films[1:], cases, 1, log)
