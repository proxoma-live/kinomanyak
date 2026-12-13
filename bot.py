"""Telegram long polling with isolated in-memory conversations."""
import io
import os
import re
import time
from contextlib import redirect_stdout
from dataclasses import dataclass, field
from urllib.error import URLError
from urllib.request import urlopen, Request
import json

from kino import DEFAULT, catalog, configure, pick
from retrieval import candidates as retrieve


@dataclass
class State:
    query: str = ""
    pending: bool = False
    excluded: set = field(default_factory=set)


class Conversations:
    def __init__(self):
        self.sessions = {}

    def reply(self, client, model, films, key, text):
        text = text.strip()
        normalized = text.casefold().replace("ё", "е")
        if normalized in ("/start", "/reset"):
            self.sessions.pop(key, None)
            return "Начнём заново. Какое кино хотите посмотреть?"
        state = self.sessions.setdefault(key, State())
        if model == DEFAULT and normalized.rstrip("!?. ") in {
            "кино", "хочу кино", "хочу фильм", "что посмотреть", "посоветуй фильм"
        }:
            state.query, state.pending = text, True
            return "Какой жанр или сюжет вам интересен?"
        seen = re.search(r"уже (?:по)?смотрел[аи]?\s+(.+)", normalized)
        if seen:
            for film in films:
                title = film["title"].casefold().replace("ё", "е")
                if re.search(r"(?<!\w)" + re.escape(title) + r"(?!\w)", seen[1]):
                    state.excluded.add(film["id"])
            text = text[:seen.start()].strip(", .")
        if not text or re.match(r"^(?:еще|тағы|/more)\b", normalized):
            if not state.query:
                return "Какой фильм вам хотелось бы посмотреть?"
            query = state.query
        elif state.pending:
            query = f"{state.query}. Уточнение: {text}"
        else:
            query = text
        candidates = [f for f in films if f["id"] not in state.excluded]
        if not candidates:
            return "Фильмы закончились. Введите /reset, чтобы начать заново."
        if model == DEFAULT and len(candidates) > 12:
            ids = retrieve(query, candidates, k=12)
            if not ids:
                return "В каталоге нет подходящего фильма."
            index = {film["id"]: film for film in candidates}
            candidates = [index[i] for i in ids]
        output = io.StringIO()
        with redirect_stdout(output):
            outcome, ids = pick(client, model, query, candidates)
        if outcome in ("ok", "clarify", "no_match"):
            state.query = query
            state.pending = outcome == "clarify"
            state.excluded.update(ids)
        return output.getvalue().strip()


def handle(update, bot, client, model, films, send):
    message = update.get("message", {})
    if not message.get("text"):
        return
    chat = message["chat"]["id"]
    key = (chat, message["from"]["id"])
    response = bot.reply(client, model, films, key, message["text"])
    send(chat, response)


def main():
    client, model = configure()
    os.environ.setdefault("KINO_LOG", ".telegram.jsonl")
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Задайте TELEGRAM_BOT_TOKEN в .env")

    def api(method, **params):
        request = Request(f"https://api.telegram.org/bot{token}/{method}",
                          data=json.dumps(params).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=45) as response:
            return json.load(response)["result"]

    def send(chat, text):
        for pos in range(0, len(text), 4000):
            api("sendMessage", chat_id=chat, text=text[pos:pos+4000])

    bot, films, offset = Conversations(), catalog(), 0
    while True:
        try:
            for update in api("getUpdates", offset=offset, timeout=25, allowed_updates=["message"]):
                handle(update, bot, client, model, films, send)
                offset = update["update_id"] + 1
        except (URLError, TimeoutError):
            print("Ошибка Telegram. Повтор через 5 секунд.")
            time.sleep(5)


if __name__ == "__main__":
    main()
