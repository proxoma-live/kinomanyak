"""Optional CPU inference for Qwen3-0.6B, with an in-process SDK transport."""
import json
import time
import uuid

import httpx2
import openai


def local_client(generate):
    class InProcess(httpx2.BaseTransport):
        def handle_request(self, request):
            body = json.loads(request.content)
            result, n, m = generate(body["messages"], body["response_format"]["json_schema"])
            text = json.dumps(result, ensure_ascii=False)
            return httpx2.Response(200, json=dict(
                id="local-" + uuid.uuid4().hex, created=int(time.time()),
                model=body["model"], object="chat.completion",
                choices=[dict(index=0, finish_reason="stop",
                              message=dict(role="assistant", content=text))],
                usage=dict(prompt_tokens=n, completion_tokens=m, total_tokens=n+m)))

    return openai.OpenAI(api_key="local", base_url="http://localhost/v1", max_retries=0,
                         http_client=httpx2.Client(transport=InProcess()))


class Generator:
    """Use a JSON grammar for the two schemas and cache shared prompt tokens."""

    def __init__(self, model):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        torch.set_num_threads(4)
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(model)
        self.model = AutoModelForCausalLM.from_pretrained(model).eval()
        self.cache = None
        self.tokens = []

    def advance(self, ids):
        for pos in range(0, len(ids), 512):
            chunk = ids[pos:pos+512]
            output = self.model(self.torch.tensor([chunk]), past_key_values=self.cache,
                                use_cache=True, logits_to_keep=1)
            self.cache = output.past_key_values
            self.tokens.extend(chunk)
            self.logits = output.logits[0, -1]

    def feed(self, text):
        self.advance(self.tokenizer.encode(text, add_special_tokens=False))

    def select(self, alternatives):
        """Decode a token at a time along the legal paths of an enum."""
        paths = {s: self.tokenizer.encode(s, add_special_tokens=False) for s in alternatives}
        while len(paths) > 1:
            allowed = sorted({ids[0] for ids in paths.values()})
            best = allowed[self.logits[allowed].argmax().item()]
            self.advance([best])
            paths = {s: ids[1:] for s, ids in paths.items() if ids[0] == best}
        value, rest = next(iter(paths.items()))
        self.advance(rest)
        return value

    def number(self, length, stop=None):
        digits = ""
        for i in range(length):
            choices = list("123456789" if not i else "0123456789")
            if stop and i == length - 1:
                choices.append(stop)
            digit = self.select(choices)
            if digit == stop:
                break
            digits += digit
        return int(digits)

    def facts(self):
        self.feed('{"year":')
        year = self.number(4)
        self.feed(',"minutes":')
        return dict(year=year, minutes=self.number(3, "}"))

    def choice(self, messages, schema):
        content = messages[-1]["content"]
        films, _ = json.JSONDecoder().raw_decode(content.split("<каталог>", 1)[1])
        self.feed('{"status":"')
        statuses = schema["schema"]["properties"]["status"]["enum"]
        query = content.split("<запрос>", 1)[1].split("</запрос>", 1)[0]
        legal = shortlist(query, films)
        status = self.select(statuses) if legal else "no_match"
        if status != "ok" or not films:
            return dict(status=status if films else "no_match", reason="", picks=[])
        self.feed('","reason":"","picks":[{"film_id":"')
        keys = {str(f["id"]) + '"': f["id"] for f in films if f["id"] in legal}
        fid = keys[self.select(keys)]
        self.feed(',"why":"')
        words = []
        for _ in range(28):
            token = self.logits.argmax().item()
            if token in self.tokenizer.all_special_ids:
                break
            words.append(token)
            if any(mark in self.tokenizer.decode([token]) for mark in ('"', '.', '!', '?', '\n')):
                break
            self.advance([token])
        why = self.tokenizer.decode(words).split('"')[0].strip()
        return dict(status=status, reason="", picks=[dict(film_id=fid, why=why)])

    def __call__(self, messages, schema):
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, enable_thinking=False)
        with self.torch.inference_mode():
            shared = 0
            for old, new in zip(self.tokens, prompt[:-1]):
                if old != new:
                    break
                shared += 1
            if self.cache is not None:
                self.cache.crop(shared)
                del self.tokens[shared:]
            self.advance(prompt[shared:])
            if schema["name"] == "Facts":
                data = self.facts()
            elif schema["name"] == "Choice":
                data = self.choice(messages, schema)
            else:
                raise ValueError("Unsupported structured output schema")
        size = len(self.tokenizer.encode(json.dumps(data, ensure_ascii=False)))
        return data, len(prompt), size


def shortlist(query, films):
    """Resolve simple explicit constraints and rank Russian word stems."""
    import re
    q = query.casefold().replace("ё", "е")
    year = re.search(r"\b(?:19|20)\d\d\b", q)
    limit = re.search(r"до (\d+) мин", q)
    language = next((lang for root, lang in [
        ("казахск", "казахский"), ("қазақ", "казахский"), ("японск", "японский"),
        ("на корейск", "корейский"), ("на английск", "английский"),
        ("на русск", "русский"), ("на испанск", "испанский")] if root in q), None)
    required, forbidden = set(), set()
    for root, genre in [("комед", "комедия"), ("драм", "драма"), ("ужас", "ужасы"),
                        ("мультф", "мультфильм"), ("анимац", "мультфильм"),
                        ("фантаст", "фантастика"), ("боевик", "боевик"), ("триллер", "триллер"),
                        ("приключен", "приключения"), ("семейн", "семейный"),
                        ("мюзикл", "мюзикл"), ("фэнтези", "фэнтези"),
                        ("военн", "военный"), ("истор", "исторический"),
                        ("деректі", "документальный"), ("криминал", "криминал")]:
        if re.search(r"\b" + root, q):
            target = forbidden if re.search(r"(?:без|не|кроме) " + root, q) else required
            target.add(genre)
    words = set(re.findall(r"[а-яәғқңөұүі]{4,}", q)) - {
        "хочу", "фильм", "кино", "посмотреть", "кроме", "года", "только", "какой"}
    scores = {}
    for f in films:
        if year and f["year"] != int(year[0]) or limit and f["minutes"] > int(limit[1]):
            continue
        if language and language not in f["languages"]:
            continue
        if not required.issubset(f["genres"]) or forbidden.intersection(f["genres"]):
            continue
        title = f["title"].casefold().replace("ё", "е")
        if "кроме " + title in q or "без " + title in q:
            continue
        text = title + " " + f["description"].casefold().replace("ё", "е")
        scores[f["id"]] = sum(len(w[:5]) for w in words if re.search(r"\b" + w[:5], text))
    best = max(scores.values(), default=0)
    return [fid for fid, score in scores.items() if score == best]
