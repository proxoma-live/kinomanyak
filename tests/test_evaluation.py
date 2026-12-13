import json
from pathlib import Path
from conftest import Fake, answer


def test_benchmark_and_summary(films, journal, capsys):
    from check import evaluate
    from show import summarize
    cases = [{"query":"комедия", "expect":{"must":["kz-04"], "forbid":["kz-01"]}},
             {"query":"нет", "expect":{"no_match":True}}]
    client = Fake(answer("kz-04"), answer(status="no_match"),
                  answer("kz-04","kz-01"), answer("alien"))
    assert evaluate(client, "m", films, cases, 2) == [[True, True], [False, False]]
    out = capsys.readouterr().out
    assert "2/2" in out and "0/2" in out
    summarize(journal())
    summary = capsys.readouterr().out
    assert "80" in summary and "20" in summary and "invalid" in summary
    assert len(journal()) == 4


def test_suite():
    cases = json.loads(Path("queries.json").read_text())
    assert len({c["query"] for c in cases}) == len(cases) >= 30
    assert all(c["expect"].get("must") or c["expect"].get("no_match") for c in cases)


def test_process():
    assert "pytest" in Path(".pre-commit-config.yaml").read_text()
    assert "pytest" in Path(".github/workflows/tests.yml").read_text()


def test_offline_audit(films, journal):
    import pytest
    import show
    from check import evaluate
    from pathlib import Path

    cases = [{"query":"про бокс", "expect":{"must":["kz-01"]}},
             {"query":"нет такого кино", "expect":{"no_match":True}}]
    client = Fake(answer("kz-02"), answer(status="no_match"))
    scores = evaluate(client, "m", films, cases, 1)
    rows = journal()
    if not hasattr(show, "audit"):
        pytest.xfail("C13 is specified before implementation")
    assert show.audit(rows, cases) == scores[0] == [False, True]
    with pytest.raises(ValueError):
        show.audit(rows[:1], cases)
    with pytest.raises(ValueError):
        show.audit(rows[::-1], cases)
    assert rows == journal()
