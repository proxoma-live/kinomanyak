# Working on Kinomanyak

Read SPEC.md and the course handout before changing behavior. For each feature, update the EARS requirement, write a failing test with an injected fake client, and commit the requirement and test before implementing the feature. Run `uv run pytest` from this directory. Keep ordinary tests offline.

Keep the public signature and import behavior in SPEC.md. Put CLI startup behind the main guard. Keep credentials in the environment or an ignored local .env file. Record evaluation results only from actual runs.

The two scripts in check/ are instructor tools and should be kept together and unedited. The future root-level check.py is the student's query runner. The instructor checker evaluates the latest commit. The five records in data/films_kz_example.json are starter data for the eventual films.json.
