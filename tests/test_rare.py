import pytest
import kino
from conftest import Fake, answer


def test_two_stage(films, journal):
    client = Fake(answer("kz-04"))
    client.filters = dict(max_minutes=100, year_from=2010, year_to=2018,
                          languages=["казахский"], exclude_genres=["драма"],
                          must_genres=["комедия"])
    assert kino.pick(client, "m", "кино", films) == ("ok", ["kz-04"])
    first, second = client.calls
    assert first["response_format"]().model_dump() == dict.fromkeys(client.filters)
    assert "казахский" in str(first["messages"]) and "драма" in str(first["messages"])
    assert "Томирис" not in str(second["messages"])
    assert [r["step"] for r in journal()] == ["filters", "choice"]
    assert journal()[-1]["request"]["catalog"] == ["kz-04"]


def test_filtered_rejection(films, journal):
    client = Fake(answer("kz-04", "kz-03", "alien"))
    client.filters = {"max_minutes": 100}
    assert kino.pick(client,"m","кино",films) == ("invalid", [])
    assert journal()[-1]["violations"] == ["kz-03"]
    assert journal()[-1]["rejected"] == ["alien"]


def test_filter_refusal(films, journal):
    client = Fake(answer("kz-04"))
    client.filters = None
    assert kino.pick(client, "m", "кино", films) == ("refusal", [])
    assert len(journal()) == 1


def test_gemini_isolation(monkeypatch, films, journal, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:9")
    monkeypatch.setenv("KINO_LOG", str(tmp_path/"bot.jsonl"))
    monkeypatch.setattr(kino, "load_dotenv", lambda *_: None)
    client, name = kino.configure("gemini-3.1-flash-lite")
    assert str(client.base_url) == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert client.api_key == "test-only"
    kino.pick(Fake(answer("kz-01")), name, "кино", films)
    assert "test-only" not in (tmp_path/"bot.jsonl").read_text()
    assert not (tmp_path/"calls.jsonl").exists()


def test_benchmark(films, journal, tmp_path):
    from benchmark import measure, report
    cases = [{"query":"комедия","expect":{"must":["kz-04"]}},
             {"query":"пусто","expect":{"no_match":True}}]
    client = Fake(answer("kz-04"), answer(status="no_match"),
                  answer("kz-01"), answer(status="no_match"))
    log = tmp_path/"run.jsonl"
    measure(client,"m",films,cases,2,log)
    measure(client,"m",films,cases,2,log)
    assert len(client.calls) == 8
    stats = report(log, cases)
    assert (stats["passed"], stats["first"], stats["all"], stats["n"]) == (3, 2, 1, 4)
    assert stats["input"] == 160
    assert "test-only" not in log.read_text()
