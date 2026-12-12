# Can the model choose and verify tools?

[First 24 runs](report-2026-12-12.md) · [Protocol and scoring rules](protocol.md) · [Cases](tasks.py) · [Earlier precomputed comparison](../workflows/report-2026-12-12.md)

A local MCP server exposes five read-only tools to Codex CLI. The question names the business task and the reporting rules. It contains no answer, export rows or script output. The model chooses the calls and their arguments. The same tools are available with the request alone, a short checklist or inline skill text.

| Operation | What actually runs |
| --- | --- |
| inventory | Return the three revision IDs for this case. |
| read_export | Return the selected frozen rows and revision. |
| prioritize | Run the repository's RICE CLI on a temporary CSV with the requested capacity. Return ranks and selections, or propagate its rejected confidence field. |
| parse_chart | Reconstruct compact HTML and run the shipped GitHub Trending parser. Missing gains are null, even if the legacy field reads zero. |
| cross_check | Compare a proposed report to a separate decimal calculation or label-based tally for one export. Return only whether it matches. This check cannot certify the chosen revision. |

Inputs come from the [planning](../workflows/planning.json) and [chart](../workflows/trending.json) fixtures. Revisions, mirrors, missing labels and invalid confidence values are simulated. The real prioritizer and parser execute on those inputs. No GitHub requests, customer files or production writes are involved.

## Replay without model calls

From the repository root, use Python 3.11 and install the [parser dependencies](../../skills/github-trending/requirements.txt) in an isolated environment. Inspect the checked-out scripts first. Replay invokes them locally and needs no MCP package, model account or API key.

```sh
python3 -m pytest -q tests/test_agent_tools.py
python3 -m evals.agent_tools.score "$TRACE"
```

Extract [the trace archive](trace-2026-12-12.zip) and set `TRACE` to its trace.jsonl file. The scorer checks the matching prompt and answer digests, compares the tool names and completion statuses recorded by the client with the server journal, and recomputes every operation. It rejects duplicates and partial trios. The hashes are consistency checks, not signatures. A new version of a skill or script may require checking out the revision containing the experiment.

Inspect missing observations before comparing counts. A non-OK status is not evidence of a wrong answer. For valid runs, `answer` measures the exact report and `checked` requires a matching positive cross-check after seeing the source. `verified_delivery` also requires the source path, including revision evidence for recovery and blocking. `end_to_end` adds the stricter requirement of the appropriate script on the primary and any accepted fallback. A model can reasonably achieve verified delivery without taking that exact route. `first_script` is false if no computation tool was used.

## Optional collection

Fresh collection consumes account quota. It requires an authenticated Codex CLI supporting the flags in [collect.py](collect.py). The server uses the Python MCP SDK. The pinned version below matches this experiment. The CLI starts a separate stdio server per run. It cannot pass a filename or command to a lab tool. The runner disables shell tools, delegation, plugins, hooks, memory and host skill discovery. It does not measure native skill activation.

```sh
python3 -m pip install 'mcp==1.24.0'
run_dir=$(mktemp -d)
python3 -m evals.agent_tools.collect --case plan-b --model "$MODEL" --out "$run_dir/trace.jsonl"
python3 -m evals.agent_tools.score "$run_dir/trace.jsonl"
```

Choose a permitted model by setting `MODEL`. One case uses three fresh sessions. Omitting `--case` runs 24. Avoid overwriting completed journals. Share only reviewed records. The journal stores tool inputs, outputs, final reports and reported usage, not intermediate assistant messages. Infrastructure errors stay separate from task failures.
