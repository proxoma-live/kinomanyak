"""Offline, sparse multilingual TF-IDF vectors and cosine retrieval."""
import hashlib
import math
import re
from collections import Counter
from functools import lru_cache

# Each row is a shared feature. Prefix matching handles inflected forms.
CONCEPTS = """
dog puppy собак пес щен ит
cat kitten кош кот мысық
friend дружб друг друз дос
family семь отбас
father dad отц отец пап әке
mother mom матер мать мам ана
parents родител ата-ана
daughter доч қыз
son сын ұл
child kid дет ребен бала
girl девоч қыз
boy мальчик ұл
young юн молод жас
old стар қарт
school школ мектеп
teacher учител педаг мұғалім
love романти любов влюб ғашық махаббат
home house дом үй
sea ocean мор океан теңіз
train поезд поез пойыз
space космо ғарыш
time врем уақыт
memory memor памят естелік
dream снов сны сон сне арман
war войн воен соғыс
soldier солдат сарбаз
history истор тарих
city город қала
village дерев аул ауыл
mountain горы тау
steppe степ дала
horse лошад жылқы
wolf wolves волк қасқыр
shepherd чабан пастух шопан
bird eagle орл беркут құс бүркіт
music музык ән
piano пианин пианист фортепиано
drum барабан
jazz джаз
dance танц би
actor actress актер актрис
prison jail тюрьм заключ зек түрме
police cop полиц
crime кримин преступ қылмыс
murder kill убий өлті
detective детектив терге
mystery secret тайн секрет құпия
travel journey trip путеше саяхат
island остров арал
magic волшеб маги сиқыр
dragon дракон айдаһар
robot робот
alien иноплан
planet планет ғаламшар
money деньг ақша
bank банк
game игр ойын
sport спорт
boxing boxer бокс
rich богат бай
poor бедн кедей
hotel гостини отел қонақүй
adventure приключ оқиғ
funny comedy смешн комед күлкі
animation cartoon мультф анимац
documentary документ деректі
zombie зомби
death смерт өлім
surviv выжив тірі
sister сестр сестер әпке
brother брат ағай
forest лесн лес орман
king корол патша
queen цариц королев ханшайым
crime mafia мафи
film кино фильм
"""
STOP = set("что чтобы про хочу нужно можно посмотреть какой чего фильм фильмы кино туралы көргім келеді the and from for with his her who has when after their into they this that this".split())
PREFIX = [(word, row.split()[0]) for row in CONCEPTS.splitlines() if row for word in row.split()]


def normalize(text):
    return text.casefold().replace("ё", "е")


@lru_cache(maxsize=32000)
def feature(word):
    for stem, concept in PREFIX:
        if word == stem or (len(stem) >= 4 and word.startswith(stem)):
            return concept
    return word[:5]


def vector(text):
    return Counter(feature(w) for w in re.findall(r"[^\W_]+", normalize(text))
                   if w not in STOP and len(w) >= 2)


@lru_cache(maxsize=2048)
def document_vector(text):
    # Content is the cache key, so editing a film cannot reuse stale terms.
    return vector(text)


def restrict(query, films):
    q = normalize(query)
    year = re.search(r"\b(?:19|20)\d{2}\b", q)
    minutes = re.search(r"до (\d+) мин", q)
    limit = int(minutes[1]) if minutes else (90 if "полутора часов" in q else
                                            120 if "двух часов" in q else None)
    lang = next((name for word, name in [
        ("на казахск","казахский"), ("қазақ","казахский"), ("на японск","японский"),
        ("на корейск","корейский"), ("на испанск","испанский"), ("на русск","русский"),
        ("на английск","английский")] if word in q), None)
    include, exclude = set(), set()
    for genre in sorted({g for f in films for g in f["genres"]}):
        stem = genre[:5]
        if re.search(r"\b" + stem, q):
            negative = re.search(r"\b(?:не|кроме|без) " + stem, q)
            (exclude if negative else include).add(genre)
    for f in films:
        if year and f["year"] != int(year[0]) or limit is not None and f["minutes"] > limit:
            continue
        if lang and lang not in f["languages"]:
            continue
        if not include.issubset(f["genres"]) or exclude.intersection(f["genres"]):
            continue
        if "кроме " + normalize(f["title"]) in q or "без " + normalize(f["title"]) in q:
            continue
        yield f


def candidates(query, films, k=30):
    if k <= 0:
        return []
    pool = list(restrict(query, films))
    docs = [document_vector(" ".join([f["title"], f["description"], str(f["year"]),
                             *f["genres"], *f["countries"], *f["languages"]])) for f in pool]
    df = Counter(w for doc in docs for w in doc)
    idf = {word: 1 + math.log((len(pool)+1)/(count+1)) for word, count in df.items()}
    query_terms = vector(query)
    query_weights = {w: (1+math.log(tf)) * idf[w] for w, tf in query_terms.items() if w in idf}

    def score(index):
        doc = docs[index]
        # Query length is the same for every item and cancels in ranking.
        if query_weights.keys().isdisjoint(doc):
            return 0
        squared = dot = 0
        for term, tf in doc.items():
            value = idf[term] if tf == 1 else (1+math.log(tf))*idf[term]
            squared += value*value
            dot += value*query_weights.get(term, 0)
        return dot / math.sqrt(squared)

    # Equal scores must not favour films that were in the small catalog.
    def order(index):
        digest = hashlib.sha256(str(pool[index]["id"]).encode()).digest()
        return -score(index), digest
    ranked = sorted(range(len(pool)), key=order)
    return [pool[i]["id"] for i in ranked[:k]]
