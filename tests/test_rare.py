import json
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


def test_json_format_instructions(films, journal):
    client = Fake(answer("kz-04"))
    assert kino.pick(client, "m", "кино", films) == ("ok", ["kz-04"])
    filters_sys = client.calls[0]["messages"][0]["content"]
    choice_sys = client.calls[1]["messages"][0]["content"]
    for field in ("max_minutes", "year_from", "year_to", "languages", "exclude_genres", "must_genres"):
        assert field in filters_sys
    assert "JSON" in filters_sys and "{" in filters_sys
    assert "JSON" in choice_sys and "markdown" in choice_sys.lower()


def test_benchmark_five_runs_and_evidence(films, journal, tmp_path, monkeypatch):
    import sys
    import benchmark
    import evidence

    cases = [{"query": "комедия", "expect": {"must": ["kz-04"]}},
             {"query": "пусто", "expect": {"no_match": True}}]
    client = Fake(
        answer("kz-04"), answer(status="no_match"),
        answer("kz-04"), answer(status="no_match"),
        answer("kz-04"), answer(status="no_match"),
        answer("kz-04"), answer(status="no_match"),
        answer("kz-01"), answer(status="no_match"),
    )
    bench_dir = tmp_path / ".bench"
    bench_dir.mkdir()
    (tmp_path / "queries.json").write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "films.json").write_text(json.dumps(films, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "films_big.json").write_text(json.dumps(films, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "calls.jsonl").write_text("", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Test\n", encoding="utf-8")

    monkeypatch.setattr(benchmark, "ROOT", tmp_path)
    monkeypatch.setattr(benchmark, "configure", lambda _m: (client, benchmark.CLOUD))
    monkeypatch.setattr(benchmark, "catalog", lambda: films)
    monkeypatch.setattr(benchmark.time, "sleep", lambda _s: None)
    monkeypatch.setattr(sys, "argv", ["benchmark.py", "cloud", "--runs", "5"])
    benchmark.main()

    cloud_rows = benchmark.read(bench_dir / "cloud.jsonl")
    assert len(cloud_rows) == 20
    full_stats = benchmark.report(bench_dir / "cloud.jsonl", cases)
    assert (full_stats["runs"], full_stats["first"], full_stats["all"]) == (5, 2, 1)

    monkeypatch.setattr(evidence, "ROOT", tmp_path)
    monkeypatch.setattr(evidence, "catalog", lambda: films)
    evidence.main()
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "6/6" in readme and "9/10" in readme and "1/2 (50.0%)" in readme


@pytest.mark.xfail(strict=True, reason="TDD red phase: cloud2 pricing, empty-catalog hint, and cloud2 evidence not yet added")
def test_cloud2_pricing_empty_catalog_hint_and_evidence(films, journal, tmp_path, monkeypatch):
    import sys
    import benchmark
    import evidence

    assert kino.cost("gemini-2.5-flash-lite", {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000}) == pytest.approx(0.50)
    assert kino.cost("gemini-2.5-flash-lite", {"prompt_tokens": 100}) is None
    assert "[]" in kino.SYSTEM and "no_match" in kino.SYSTEM
    assert benchmark.CLOUD2 == "gemini-2.5-flash-lite"

    cases = [{"query": "комедия", "expect": {"must": ["kz-04"]}}]
    client = Fake(answer("kz-04"), answer("kz-04"), answer("kz-04"))
    bench_dir = tmp_path / ".bench"
    bench_dir.mkdir()
    (tmp_path / "queries.json").write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "films.json").write_text(json.dumps(films, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "films_big.json").write_text(json.dumps(films, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "calls.jsonl").write_text("", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Test\n", encoding="utf-8")

    monkeypatch.setattr(benchmark, "ROOT", tmp_path)
    monkeypatch.setattr(benchmark, "configure", lambda _m: (client, benchmark.CLOUD2))
    monkeypatch.setattr(benchmark, "catalog", lambda: films)
    monkeypatch.setattr(benchmark.time, "sleep", lambda _s: None)
    monkeypatch.setattr(sys, "argv", ["benchmark.py", "cloud2"])
    benchmark.main()

    monkeypatch.setattr(evidence, "ROOT", tmp_path)
    monkeypatch.setattr(evidence, "catalog", lambda: films)
    evidence.main()
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "gemini-2.5-flash-lite" in readme and "3/3" in readme
