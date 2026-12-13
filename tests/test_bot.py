from conftest import Fake, answer


def test_dialogue(films, journal):
    from bot import Conversations
    bot = Conversations()
    client = Fake(answer(status="clarify", reason="Жанр? Год?"), answer("kz-02"),
                  answer("kz-04"), answer("kz-01"), answer("kz-01"))
    def send(text, uid=1):
        return bot.reply(client, "m", films, (4, uid), text)
    assert send("кино").count("?") == 1
    assert "Шал" in send("про чабана")
    assert "кино" in journal()[-1]["request"]["query"]
    assert "Бизнес" in send("Ещё, уже смотрел Рэкетир")
    request = journal()[-1]["request"]
    assert "про чабана" in request["query"]
    assert set(request["catalog"]) == {"kz-03", "kz-04", "kz-05"}
    assert "Рэкетир" in send("криминал", 2)
    send("/reset")
    assert "Рэкетир" in send("криминал")


def test_exhaustion_and_telegram(films, journal):
    from bot import Conversations, handle
    bot = Conversations()
    client = Fake(answer("kz-01"))
    update = {"message":{"chat":{"id":42},"from":{"id":1},"text":"криминал"}}
    sent = []
    handle(update, bot, client, "m", films[:1], lambda *args: sent.append(args))
    assert sent[0][0] == 42 and "Рэкетир" in sent[0][1]
    assert "закончились" in bot.reply(client, "m", films[:1], (42, 1), "еще")
    assert len(client.calls) == 1
