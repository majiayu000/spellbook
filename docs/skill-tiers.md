# Choosing a Spellbook skill

[Browse all skills](https://majiayu000.github.io/spellbook/skills.html) or [read the pilot](../evals/outcomes/pilot-2026-12-12.md).

| Tier | When to use it | How it gets this label |
| --- | --- | --- |
| Recommended | Start here for a specific task with a demonstrated benefit. | Repeat comparisons on different inputs, publish the improvements and costs, and identify the supported conditions. |
| Experimental | Try it on a small task and check the result yourself. | A workflow has limited or no comparative evidence. This is also the default for new entries. |
| Reference | Look up a pattern, template or domain rule. | The material is primarily useful for consultation. This label makes no claim about execution quality. |

A skill can be Experimental even when the source is well known or widely installed. Passing installation checks or firing on the right prompt tells us nothing about how much the result improves. A tie on one small task is inconclusive. [frontend-design](../skills/frontend-design/ORIGIN.md) illustrates why the exact revision matters.

## How to change a label

Edit [the review file](../registry/skill_reviews.json). Each entry has a tier, a short explanation and optional repository-relative Markdown evidence paths. Keep source notes separate from measured outcomes. Omitted entries remain Experimental. Run `python3 scripts/validate_skills.py --write --check`. This updates the public browser and the Markdown catalog without changing installation, invocation or the machine registry.

For Recommended, link the reports and describe the task, versions, inputs and failure cases. Include the request-only and short-checklist controls, repeat on fresh inputs and account for time and token changes. If the claim is visual, include independent blind review. Record a narrower scope when a skill helps only under certain conditions. Revisit the recommendation if the skill changes materially or later runs conflict. Reviewers judge the evidence. The validator only checks the metadata and local report paths.

## First-use study

Give new visitors a task without naming the skill. Ask them to select one example, explain what was measured, install only the skill they chose and verify the first output. Record where they needed help and whether they could distinguish an example from a recommendation. A starting goal is four independent completions out of five attempts. No user study is claimed here.
