import json
from pathlib import Path

import httpx2
import openai
import pytest
from conftest import Fake, answer
import kino


def test_catalog_and_cli(monkeypatch, tmp_path, capsys):
    catalog = json.loads(Path("films.json").read_text())
    assert 40 <= len(catalog) == len({f["id"] for f in catalog}) <= 60
    assert sum("Казахстан" in f["countries"] for f in catalog) >= 5
    assert all(f["source"].startswith("https://") and f["minutes"] > 0 for f in catalog)
    client = Fake(answer(catalog[0]["id"]))
    monkeypatch.chdir(tmp_path)
    kino.main(["кино"], client=client, model="qwen3.5:4b")
    assert client.calls[0]["reasoning_effort"] == "none"
    assert catalog[0]["title"] in capsys.readouterr().out


def test_errors_and_cost(films, journal, monkeypatch):
    req = httpx2.Request("POST", "https://example.org")
    for error, expected in [
        (openai.APIConnectionError(request=req), "no_connection"),
        (openai.LengthFinishReasonError(completion=type("Cut", (), {"usage": None})()), "length"),
        (openai.APIStatusError("private", response=httpx2.Response(429, request=req),
                               body=None), "error_429"),
    ]:
        assert kino.pick(Fake(error), "m", "кино", films) == (expected, [])
        assert journal()[-1]["outcome"] == expected
    monkeypatch.setenv("INPUT_USD_PER_M", "1")
    monkeypatch.setenv("OUTPUT_USD_PER_M", "2")
    kino.pick(Fake(answer("kz-03")), "m", "кино", films)
    assert journal()[-1]["usd"] == pytest.approx(0.00003)


def test_memory_uses_only_titles(journal):
    from memory import experiment
    films = [dict(title=f"Title {i}", year=1993, minutes=112) for i in range(10)]
    client = Fake(*[dict(year=1993, minutes=112+i) for i in range(10)])
    assert experiment(client, "m", films) == 9
    assert len(journal()) == 10
    assert all("1993" not in str(c["messages"]) for c in client.calls)
    assert journal()[-1]["prediction"]["minutes"] == 121


def test_local_backend_through_sdk(journal):
    from local_backend import local_client
    from memory import Facts
    seen = []
    def generate(messages, schema):
        seen.append((messages, schema))
        return {"year": 2000, "minutes": 120}, 30, 12
    client = local_client(generate)
    r = client.chat.completions.parse(model="local", response_format=Facts,
                                     messages=[{"role":"user", "content":"Title"}])
    assert r.choices[0].message.parsed.year == 2000
    assert seen[0][1]["name"] == "Facts"
    assert r.usage.total_tokens == 42


def test_local_constraints(films, journal):
    from local_backend import shortlist
    assert shortlist("фильм 2047 года", films) == []
    assert shortlist("на казахском до 100 минут", films) == ["kz-04"]
    assert shortlist("найди фильм про чабана", films) == ["kz-02"]
    assert "kz-04" not in shortlist("без комедий", films)
    client = Fake(answer("kz-05"))
    assert kino.pick(client, "m", "драма", films)[1] == ["kz-05"]
