# Does the extra skill text help?

This pilot compares one request with the same request plus a short checklist or the full text of one skill. It measures task outcomes separately from installation, triggering and visual preference. The [protocol](protocol.md) defines the checks before reviewing outputs. [Inputs](cases.json) cover five skills in seven cases.

[Read the first pilot and inspect its frozen outputs](pilot-2026-12-12.md). [Compare the new web inputs, independent votes and isolated tool runs](repeat-2026-12-27.md).

## Reproduce one comparison

Use Python 3.11+, an authenticated Codex CLI supporting the flags in [run.py](run.py), and a model available to that account. Generation uses account quota. Each case makes three calls. With no `--case` filter the full pilot makes 21 calls.

Run from the repository root. Set `MODEL` to the model to test. Keep the run outside your checkout.

```sh
parent=$(mktemp -d)
run="$parent/results"
python3 evals/outcomes/run.py --model "$MODEL" --case finder --out "$run"
```

The CLI receives a fresh temporary directory, a read-only sandbox and instructions to use no tools. User configuration, host skill discovery, plugins, hooks, shell, memory and delegation are disabled for the invocation. Each completed turn must contain only reasoning or final-message items. Record the CLI version separately, since built-in instructions and token accounting can change between releases.

Each answer is stored as plain text. Keep it unchanged. `results.jsonl` records the requested model, input and output digests, observed usage when available, and wall time, including process startup. Input includes the CLI context and may include cached tokens. There is no price estimate. A tool event, CLI error, missing answer or timeout must stay visible as a collection failure.

## Check artifacts

Inspect generated HTML and scripts before rendering. They are untrusted code. Use a disposable, isolated environment with no secrets or personal browser profile. The browser runner blocks external requests and uses a fresh browser context per page. Those controls alone do not isolate hostile code from the host.

For HTML cases, provide Node, Playwright and a Chromium executable. The command below installs the test dependency into the temporary directory. Use a compatible browser via `CHROMIUM_PATH` or install the Playwright browser separately.

```sh
npm install --prefix "$parent" --ignore-scripts playwright@1.58.2
NODE_PATH="$parent/node_modules" node evals/outcomes/browser.cjs "$run"
```

The runner writes two screenshots and a check record per HTML artifact. The install task uses a stubbed browser clipboard to test delayed success and denial. The mobile prototype uses CSS text enlargement, not a native screen reader or device accessibility setting. Check visible labels and layout in the screenshots as well. The automated checks do not judge taste.

JSON-only cases skip the browser step. For either format, summarize from the same checkout that generated the prompts.

```sh
python3 -m evals.outcomes.summarize "$run" > "$parent/summary.json"
```

Check the status of **all three arms** before comparing a task. A missing or changed output is not a losing score. For JSON, compare the reasoning with the case rubric by hand. A response can contain all the right field names and still make unsupported claims. Check error text for local paths before sharing it.

## Limitations

The skill arm receives its SKILL.md inline. The runner does not execute a skill installer, call a skill's scripts or load its reference files. This deliberately isolates instruction text. It cannot answer how a complete agent workflow behaves in a live repository. The [existing audit fixture](../../skills/codebase-audit/evals/README.md) covers a broader task. Do not pool its results with this one-file audit.

Use the request, short checklist and skill arms together when interpreting changes. If the checklist produces the same verified result, the longer guidance still needs to justify its cost. If every arm passes, the task may be too easy. Use several fresh trials and blind review before recommending a skill broadly.

## Blind visual review

Blind export verifies each screenshot against the digest recorded at capture. Older browser scores still work with `summarize`, but cannot verify images. For missing digests, failed captures or changed images, rerun the browser step on a fresh copy of the reviewed responses. No new model calls are needed.

For a run with complete HTML trios, prepare a fresh review directory.

```sh
python3 -m evals.outcomes.blind "$run" "$parent/review"
```

Inspect the screenshots for revealing text first. Give the reviewer only the `review/images` directory, a task brief and the original constraints. The order is shuffled independently per task and remains consistent across widths. Keep `review/answer-key.json` private until choices are recorded. Ask which version best serves the task, why, and whether they would call a tie. Without a reviewer, leave the outcome undecided.
