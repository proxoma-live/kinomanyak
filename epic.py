"""Compare the same cloud model on all records and on retrieved records."""
import argparse
import json
import os
from pathlib import Path

from benchmark import CLOUD, measure, report
from kino import ROOT, candidates, choose, configure, pick_big


def recall(films, cases):
    targets = [case for case in cases if case["expect"].get("must")]
    hits = sum(bool(set(case["expect"]["must"]).intersection(candidates(case["query"], films)))
               for case in targets)
    return hits, len(targets)


def count_gemini(catalog):
    import httpx2
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{CLOUD}:countTokens"
    response = httpx2.post(url, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                          json={"contents":[{"parts":[{"text":catalog}]}]}, timeout=90)
    response.raise_for_status()
    return response.json()["totalTokens"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud", action="store_true", help="30 short and 30 full prompts")
    parser.add_argument("--tokenizer", type=Path, help="Optional local tokenizer.json")
    args = parser.parse_args()
    films = json.loads((ROOT/"films_big.json").read_text(encoding="utf-8"))
    cases = json.loads((ROOT/"queries.json").read_text(encoding="utf-8"))
    catalog = json.dumps(films, ensure_ascii=False)
    if args.tokenizer:
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file(str(args.tokenizer))
        print("Catalog tokens:", len(tokenizer.encode(catalog, add_special_tokens=False).ids))
    hits, total = recall(films, cases)
    print(f"Recall@30 = {hits}/{total} ({hits/total:.1%})", flush=True)
    if not args.cloud:
        return
    client, model = configure(CLOUD)
    tokens = count_gemini(catalog)
    print(f"{model}: {tokens} input tokens in one complete catalog", flush=True)
    folder = ROOT/".bench"
    folder.mkdir(exist_ok=True)
    (folder/"tokens.json").write_text(json.dumps(dict(model=model, tokens=tokens)))
    for label, fn in [("top30", pick_big), ("full", choose)]:
        path = folder/f"{label}.jsonl"
        measure(client, model, films, cases, 1, path, fn, pause=10)
        print(label, report(path, cases), flush=True)


if __name__ == "__main__":
    main()
