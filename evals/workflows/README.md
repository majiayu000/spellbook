# Script-assisted workflow checks

A follow-up to [the text-only pilot](../outcomes/pilot-2026-12-12.md). The [protocol](protocol.md) sets out the inputs, four comparison conditions, repeats and scoring criteria. The first task uses synthetic RICE planning tables. The second uses compact markup reconstructed from captured Python weekly and TypeScript daily GitHub Trending rows.

[Read the results and download the evidence](report-2026-12-12.md).

## Run the tools directly

From the repository root with Python 3.11, check both ten-item CSVs and a deterministic thousand-item backlog against a separate decimal implementation. No model or API key is required.

```sh
python3 -m evals.workflows.direct
```

For your own CSV, use columns `name,reach,impact,confidence,effort`. Keep effort and capacity in the same units. The script walks ranked rows and skips items that do not fit. It does not search for a globally optimal portfolio.

```sh
python3 skills/product-manager-toolkit/scripts/rice_prioritizer.py features.csv --capacity 4.75 --output json
```

For a live leaderboard, install the [scraper dependencies](../../skills/github-trending/requirements.txt) in your Python environment and run the command below. Live rankings change. The evaluation uses the [frozen data](trending.json) rather than calling GitHub. The SHA in each capture identifies the full response text at sampling time. Only the four fields per row used to reconstruct inputs are retained.

```sh
python3 skills/github-trending/scripts/fetch_trending.py --since weekly --language Python --limit 10
```

## Replay existing evidence offline

Extract the [frozen responses](responses-2026-12-12.zip) into an empty folder and set `RUN_DIR` to that path. Use a checkout with matching inputs, instructions and scripts. Inspect the code before running it. The scoring command executes the bundled Python scripts locally, including the HTML parser. It needs the scraper dependencies but makes no model or network calls. It checks prompt, script and response hashes, rejects duplicate or incomplete condition sets and lists exact-match errors per response. Status other than `ok` means an unavailable observation. Check both `errors` and `script_errors` before drawing conclusions.

```sh
python3 -m evals.workflows.score "$RUN_DIR"
```

A script's JSON is saved with sorted keys for comparison. The scorer also replays the script to reconstruct the original prompt's key order. A different output or changed guidance invalidates the comparison.

## Optional fresh collection

Supply a new output directory and an available model. This uses an authenticated Codex CLI and consumes account quota. Each case costs **eight requests**. Omitting `--case` runs all four cases, or 32 requests. Source fixtures and the fixed skill text are included in the prompts. Model outputs are data, never executed. The runner disables tools, uses new temporary directories and records provider-reported token usage when available.

```sh
python3 -m evals.workflows.collect --case onboarding --model "$MODEL" --out "$RUN_DIR"
python3 -m evals.workflows.score "$RUN_DIR"
```

Use the two [planning inputs](planning.json) `onboarding` and `retention`, or the two leaderboard inputs `weekly` and `daily`. The four conditions share a script run per input and round. Only the assisted model sees its output. Do not count the shared script time four times. Input token totals include the CLI's own context. Never infer a billed amount from them.
