import json
import pytest
from conftest import Fake, answer
from kino import pick


def test_unknown_rejects_everything(films, journal, capsys):
    client = Fake(answer("kz-02", "kz-03", "kz-04", "missing"))
    assert pick(client, "m", "кино", films) == ("invalid", [])
    assert journal()[-1]["rejected"] == ["missing"]
    assert "Шал" not in capsys.readouterr().out


def test_repeat_order_limit_and_prompt(films, journal, capsys):
    client = Fake(answer("kz-02", "kz-02", "kz-03", "kz-04", "kz-01"))
    assert pick(client, "m", "қазақша", films) == ("ok", ["kz-02", "kz-03", "kz-04"])
    out = capsys.readouterr().out
    assert out.count("Шал") == 1 and "Потому что 1" not in out
    for key in ("title", "year", "minutes", "description"):
        assert str(films[1][key]) in out
    call = client.calls[-1]
    prompt = " ".join(m["content"] for m in call["messages"])
    assert "<каталог>" + json.dumps(films, ensure_ascii=False) + "</каталог>" in prompt
    assert "<запрос>қазақша</запрос>" in prompt
    assert journal()[-1]["model"] == call["model"] == "m"


@pytest.mark.parametrize("payload,outcome", [
    (answer(status="no_match", reason="Чужой фильм"), "no_match"),
    (answer(), "invalid"), ({"status": "oops"}, "invalid"), (None, "refusal"),
])
def test_empty_results(payload, outcome, films, journal, capsys):
    assert pick(Fake(payload), "m", "кино", films) == (outcome, [])
    assert journal()[-1]["outcome"] == outcome
    assert "Чужой фильм" not in capsys.readouterr().out
