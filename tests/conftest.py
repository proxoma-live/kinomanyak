import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest


class Fake:
    def __init__(self, *answers):
        self.answers = iter(answers)
        self.calls = []
        self.filters = {}
        self.chat = NS(completions=NS(parse=self.parse))

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        answer = self.filters if kwargs["response_format"].__name__ == "Filters" else next(self.answers)
        if isinstance(answer, Exception):
            raise answer
        parsed = kwargs["response_format"].model_validate(answer) if answer is not None else None
        message = NS(parsed=parsed, refusal=answer is None)
        return NS(choices=[NS(message=message, finish_reason="stop")],
                  usage=NS(prompt_tokens=20, completion_tokens=5))


def answer(*ids, status="ok", reason=""):
    return dict(status=status, reason=reason,
                picks=[dict(film_id=i, why=f"Потому что {n}") for n, i in enumerate(ids)])


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch):
    for key in ("KINO_MODE", "KINO_LOG", "MODEL", "INPUT_USD_PER_M", "OUTPUT_USD_PER_M"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def films():
    return json.loads(Path("data/films_kz_example.json").read_text())


@pytest.fixture
def journal(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return lambda: [json.loads(line) for line in Path("calls.jsonl").read_text().splitlines()]
