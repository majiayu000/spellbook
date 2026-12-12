# Does running the bundled script change the answer?

Freeze these inputs and criteria before collection. This follow-up to [#242](https://github.com/majiayu000/spellbook/issues/242) isolates text from computation. It does not measure automatic tool choice or end-to-end agent behavior.

Use two inputs per task and two fresh rounds per input. Rotate four conditions across positions. Each condition gets the same source, question, output contract, model, effort, tool restrictions and 180-second CLI limit. Use the first pilot's collector. No retries for poor answers. Preserve errors as incomplete observations.

1. Request alone.
2. Request with a short task-specific checklist.
3. Request with the complete published SKILL.md.
4. Same as 3 plus output precomputed by the bundled script.

All model invocations are tool-free. The fourth condition changes the context, not the available tools. It budgets script time and tokens separately. Add a deterministic check of the script itself and report the setup cost. Do not generalize a gain over unaided text to an advantage over a user with an ordinary calculator, a coding agent that can run Python, or a different product workflow.

## Exact-match criteria

- **RICE**. Rank every synthetic CSV row by its unrounded score, render each score to two decimal places, and select the items that fit a greedy capacity scan. Require the complete ranking, scores and selected names in order. Compute the reference with decimal arithmetic independent of the script. No scores are halfway rounding cases. These backlogs exclude the regression case from #249.
- **Trending**. Use the first ten entries captured from each linked GitHub page, with just the repository, total stars, forks and gain label retained. Reconstruct compact HTML so no remote I/O or volatile page layout is needed. Require the top three gainers in order, the sum of all ten gains and the sum of the top three. Derive targets from the original numeric labels independently of the scraper. The parser supplies the rows, not their sorted order or sums.

No partial credit in the primary endpoint. Report error types separately. For a scoped recommendation require correct script results on both inputs, correct assisted responses in both rounds, and an advantage over both shorter controls on each input. Check against the text-only skill arm to isolate any contribution of the script. Record where script-only use would suffice. A recommendation can cover only the measured operation, never the whole toolkit by association.
