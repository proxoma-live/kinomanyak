# Kinomanyak starter specification

Target levels are Common and Legendary. This initial specification covers the public contract and the first dialogue behaviors. The full assignment is in the Desktop handout, `Инструкция для студентов.pdf`.

## Public contract

- **C1** When another module imports `kino`, the module shall expose `pick(client, model, query, films)` silently, without prompting, loading a catalog, creating a client, or contacting a model.
- **C2** When the user runs `uv run kino.py "запрос"`, the finished CLI shall pass the configured client, model, query and catalog to `pick`.
- **C3** When asked for recommendations, `pick` shall use the supplied client, model and catalog. It shall send the complete catalog as Unicode JSON inside `<каталог>` and the query inside `<запрос>`, identify both as data, and include one example answer. It shall use `client.chat.completions.parse` with a Pydantic response containing `status`, `reason` and `picks` (each with `film_id` and `why`).
- **C4** When a selection succeeds, `pick` shall print one to three distinct films, using the supplied catalog for title, year, minutes and description and the model for the reason. It shall return `("ok", ids)` with the IDs it actually showed.
- **C5** If a response contains an unknown ID or fails schema validation, `pick` shall return `("invalid", [])` and show no films. If the model reports no match, refuses, or truncates its response, or if the connection or API fails, it shall return an empty ID list with the corresponding outcome (`no_match`, `refusal`, `length`, `no_connection` or `error_<code>`).
- **C6** When a model call finishes, the program shall append its supplied model name, request data and outcome to `calls.jsonl`, with rejected IDs for invalid choices when available.

## Legendary dialogue

- **L1** When a request is ambiguous, the bot shall ask one clarifying question and return the outcome `clarify` with an empty ID list.
- **L2** When the user asks for more in the same conversation, the bot shall omit films already shown.
- **L3** When the user excludes a film, the bot shall respect that exclusion through the end of that conversation.

## Development plan

1. Review C4–C5. Write and commit failing offline tests using a fake client for an unknown ID, a repeated ID and a no-match response. Then implement the smallest behavior that passes each test.
2. Expand the specification and tests before each remaining Common feature. Assemble a sourced 40–60 film catalog with at least five Kazakhstani films. Build the 15-query suite, student evaluation scripts, real call log and README evidence, including the ten-film memory experiment.
3. Add a pre-commit hook and GitHub Actions running offline pytest. Test dialogue sequences before implementing the Telegram bot. Verify the free local path with Ollama and qwen3.5:4b using reasoning_effort="none".
4. For Legendary reliability, prepare the Rare evaluation set of at least 30 queries with expectations. Run it five times on one model. Report the single-run and all-five success rates, local model quality and a phone demo of up to two minutes in the README.

## Acceptance criteria

- **C4a** When IDs repeat, pick shall keep the first reason for each ID in order and show at most three unique results.
- **C5a** If any ID (even after position three) is foreign, or an ok list is empty, pick shall reject the entire answer before printing it. When status is no_match, it shall display a fixed message without model-supplied titles.
- **C6a** When a choice completes, the journal shall contain the query, candidate IDs, elapsed seconds, usage when available, shown IDs and rejected IDs, without credentials.
- **C5b** If the SDK reports refusal, truncation, transport failure, validation failure or HTTP error, pick shall return the specified outcome and log one call, without leaking exception text.
- **C7** When invoked from the command line, the program shall default to qwen3.5:4b on Ollama with reasoning disabled, read configuration from the environment and report cost in USD using configured per-million rates (unknown if absent for cloud).
- **C8** When the memory experiment runs, it shall ask for year and runtime by title only for ten distinct films, compare both fields in code and keep each prediction in the log.
- **C9** When using the optional offline Transformers backend, the program shall use the same SDK parse interface, constrain structured fields with model logits and report measured token counts. It shall never read query expectations or use catalog facts for the memory prompt.
- **C10** When loading the catalog, the CLI shall read 40–60 sourced records with unique string IDs, including at least five from Kazakhstan, and keep Russian descriptions.

## Evaluation and delivery

- **C11** When check.py runs, it shall evaluate 30 different Russian and Kazakh queries with explicit expectations. It shall require the expected outcome, at least one must ID when supplied and zero forbidden IDs, and report counts, rejections, elapsed time and success rates. When repeated, it shall report first-run and all-runs success over the same questions.
- **C12** When show.py reads a journal, it shall group real calls by model and step, distinguish memory attempts from recommendations and total usage, time, rejected IDs and known charges.
- **L1a** When status is clarify, pick shall print a single question and no films. When the user answers, the conversation shall combine the answer with the pending request.
- **L2a** When the user requests more, the conversation shall reuse the last criteria, excluding all previously shown IDs. If no candidates remain it shall say so without another model call.
- **L3a** When a user says they have seen a title it shall be removed for that conversation. When /start or /reset arrives, that user's state in the chat shall reset. Telegram shall isolate users, use an environment token, and send the same text as the dialogue function.
- **L4** When checking a commit, pre-commit and GitHub Actions shall run offline tests using the lockfile. The red specification commits precede installation of the hook.
- **C9a** When the small offline decoder receives a catalog, it shall keep the full prompt and narrow legal IDs by explicit year, maximum duration, language and genre, then lexical relevance to titles and descriptions. If no record meets hard constraints, only no_match is legal. This is a deterministic aid to local inference, independent of evaluation expectations. The standard Ollama and cloud paths shall leave the choice to the server.

- **C13** When asked to audit a saved benchmark, the report shall recompute the score from recorded IDs and outcomes in suite order, flag incomplete or reordered evidence, separate memory calls and avoid new model requests or journal writes.

## Rare and cloud integration

- **R1** When pick uses a server supporting structured responses, it shall first call Filters with six nullable fields and catalog vocabularies. It shall send only matching records to Choice, recheck each returned ID against the original filter, and log both stages. If no records match, the choice prompt shall contain an empty catalog, and code shall never show a film.
- **R1a** When prompting for Filters or Choice, the system instructions shall explicitly request raw JSON without markdown fences, list the required schema fields for Filters, and include one valid JSON example so servers without grammar enforcement still return schema-valid JSON. Choice shall also instruct `no_match` when `<каталог>` is empty (`[]`).
- **R2** When a filter request fails, pick shall report that outcome without making a choice request. A known ID outside the filter shall count as a constraint violation separately from an unknown ID.
- **R3** When a Gemini model is selected, credentials shall be sent only to Google's OpenAI-compatible endpoint. `cloud2` (`gemini-3.5-flash-lite`, text rates as in V2) is supported for the 3-run Rare comparison alongside `gemini-3.1-flash-lite`, while `qwen3.5:4b` serves `--live` and the `$0` Telegram bot. When the bot is running, its live journal shall be kept out of the submission. When a connection cannot be established the diagnostic shall not include credentials.
- **R4** When a benchmark is launched, it shall measure a configurable number of runs (defaulting to three) per model on the same 30 cases, retain distinct steps and actual usage, separate incomplete requests, resume after interruption and report cost estimates, time, pass rates, unknown IDs and violations. When reporting five runs for one model, it shall compute the intersection of case successes.
- **L5** When a new evidence set is incorporated, the original single-run report shall remain reproducible. A repeated or partial set shall not be counted as a complete new run. When cloud evidence contains five runs, the importer shall record all five runs for Legendary reliability and also report the three-run Rare slice alongside the local model.

## Epic retrieval and evidence

- **E1** When building films_big.json, the importer shall normalize source fields for at least 1,000 distinct real films with descriptions. It shall preserve all small catalog IDs and reference the dataset and its license.
- **E2** When candidates(query, films, k=30) runs, it shall use no model, apply explicit metadata constraints, and return up to k IDs ranked by cosine similarity over multilingual features extracted from the title, metadata and plot.
- **E3** When pick_big runs, it shall expose only retrieved records to the model, apply normal ID validation and never present a film outside that subset.
- **E4** Before sending a large prompt, the experiment shall count tokens, measure must recall independently, and use the same queries and cloud model for the full and reduced prompts. It shall retain real journal data and compare quality, tokens, time and cost.
- **E5** When including a finished experiment, the importer shall check model, question order, completeness and IDs, append only new completed records and rebuild the README tables from these records. The original Common evidence shall remain separately auditable.

## Verification and optimization

- **V1** When the user requests an offline audit, show.py shall check all labeled experiments in the committed journal, without needing .bench, a network connection or a model. If the number or order of runs, stages, case indices, filter outcomes, IDs, supplied catalogs or experiment models is inconsistent, it shall report a failure. A partial benchmark shall resume only with a matching input prefix.
- **V2** When Gemini 3.5 Flash-Lite text usage is available, reports shall estimate list cost from the documented rates, keeping null historical charges unchanged in the raw journal. Rebuilding the report without .bench shall preserve verified token-count metadata. When a completed run is already present, a shorter import shall not replace it.
- **V3** When a request describes the time of the story rather than a release date, filter extraction shall leave release dates open. If a returned year range matches a clearly marked story decade without release wording, code shall relax that range. When genres are not expressly requested the prompt shall instruct the model not to infer them from plot details.
- **V4** When using local Qwen3.5, requests shall cap generated tokens, disable reasoning and allow enough time to process long catalogs on CPU. For Telegram only, if the available catalog is large, the bot shall retrieve at most twelve candidates before calling pick. The public pick function shall continue sending the complete eligible catalog. On a vague initial request the bot shall ask one question without waiting for inference.
- **E6** When repeated queries use the same catalog, retrieval shall reuse document term counts, recompute per-pool inverse document frequencies and keep rankings unchanged. Editing a title, plot, year, country, language or genre shall invalidate that document's cached terms.
