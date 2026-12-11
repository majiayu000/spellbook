# Spellbook outcome pilot

This is a single-turn text ablation. It asks whether adding the published SKILL.md to a request changes the returned artifact. It does not test automatic selection, installation, real mobile apps, or what an agent with tools could do. Scripts and referenced documents are not available to any arm. In particular, the audit is a one-file reading exercise and the trending task uses frozen data.

## Before generation

Run the same request and output contract in three fresh contexts. Supply no extra guidance, the short checklist in cases.json, or the complete SKILL.md from the pinned source. Keep the model, effort, timeout, tool policy and inputs constant. Rotate order to vary which arm goes first. Do not show reference answers or the other outputs. No retries for weak outputs. Infrastructure errors count as missing observations. Keep a failed run separate if repeating it.

The HTML tasks use complete offline pages. Check each at 390×844 and 1280×800. Require the controls to be visible and operable, no horizontal document overflow, and no page errors. Score an entire task as passed only when all required checks pass on both displays. A narrow failure still counts. Do not combine the checks into an aesthetic score.

| Task | Checks fixed before generation |
| --- | --- |
| finder | All three exact names with the correct gains. Mixed-case substring finds one row, impossible query yields a visible empty message, Reset restores all names and gains. |
| preferences | Preserve the original heading, document title, button, initial mention state, font, colors and max width. Verify digest visibility, time, hiding again, and existing save behavior. |
| install | Exact command. Heading changes to Chinese and back. Exercise resolved and rejected clipboard writes separately and inspect the feedback. |
| mobile | Read each label, name and value together. Verify initial order, both sort switches, minimum 44×44 CSS pixel buttons and no clipping at 150% text size. |
| trends | Both known leaders in order with exact gains, missing name, 9,711 known stars and a bounded inference. |
| audit | Require three distinct demonstrated failures with matching lines: incomplete cache identity (3/4/7), explicit zero discount (5), and swallowed write errors (12/13). Review witnesses and reject unsupported findings. |
| discovery | Only D completed. A and B directly experienced installation friction. Prioritize first use, state sample limits, specify a measurable one-week test with a failure action and a non-leading question about past behavior. |

For subjective review, hide arm names, randomize the three screenshots within each task and let a reviewer choose a preference or a tie before revealing labels. Keep these judgments separate. Without an independent review, mark visual preference unmeasured. Do not promote a skill from this small sample alone. Re-run close or surprising results with several fresh trials and a second runtime before changing default recommendations.
