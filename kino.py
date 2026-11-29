"""Starter for the Kinomanyak course project."""


def pick(client, model, query, films) -> tuple[str, list[str | int]]:
    """Scaffold. Eventually print selected films and return (outcome, shown_ids).

    Use the supplied client, model, query and catalog. For every outcome other
    than "ok", the ID list must be empty. See SPEC.md for the full contract.
    """
    raise NotImplementedError("Write the first recommendation test before implementing pick.")


if __name__ == "__main__":
    print("Kinomanyak starter. Recommendation logic is pending. See SPEC.md.")
