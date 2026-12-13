"""Compare ten title-only predictions with the catalog."""
from pydantic import BaseModel
from kino import call, catalog, configure


class Facts(BaseModel):
    year: int
    minutes: int


def experiment(client, model, films):
    errors = failures = 0
    for film in films[:10]:
        title = film["title"]
        messages = [{"role": "user", "content": f'What year was the movie "{title}" released '
                     'and what is its runtime in minutes? Reply in JSON with year and minutes.'}]

        def compare(facts, row):
            row["prediction"] = facts.model_dump()
            row["actual"] = {k: film[k] for k in ("year", "minutes")}
            return "ok" if row["actual"] == row["prediction"] else "mismatch"

        outcome, _, row = call(client, model, messages, Facts, "memory", {"title": title}, compare)
        errors += outcome == "mismatch"
        failures += outcome not in ("ok", "mismatch")
        print(title, row.get("prediction"), row.get("actual"), outcome, flush=True)
    print(f"Расхождений: {errors}, без ответа: {failures}")
    return errors


if __name__ == "__main__":
    experiment(*configure(), catalog())
