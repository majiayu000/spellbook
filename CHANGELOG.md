# Changelog

All notable changes to Spellbook are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/):
latest changes first, ISO dates, and grouped change types. Numbered releases
use `MAJOR.MINOR.PATCH` headings. Each numbered release is a `vMAJOR.MINOR.PATCH`
git tag with a GitHub release; `./install.sh --version vX.Y.Z` installs it, and
the default install path still follows `main`.



History before this file was reconstructed from `git log`; it is intentionally
curated for user-facing impact instead of being a raw commit dump.

## [Unreleased]

Use this section for notable changes after the latest numbered release.

### Added

- Installer `--version` option (or `SPELLBOOK_VERSION`): install a release tag
  such as `v0.2.0`, or `latest` for the newest release. The default is still
  `main`; running the installer again moves an existing checkout to the
  requested tag or back to `main`. The README install commands pin `v0.2.0`.
- Release workflow: pushing a `vX.Y.Z` tag validates the registry, runs the
  tests, checks the changelog section and pinned install commands, and
  publishes a GitHub release with that section followed by GitHub's generated
  notes. A release that already exists is left as it is.

### Fixed

- `skill-creator`: focuses the newly added eval query, blocks eval exports with
  conflicting labels, and keeps benchmark assertions aligned with loaded runs.
- `repo-film`: keeps side lanes when the selected branch is idle and rejects
  unreadable explicit maps before project setup.
- `build-product-demo`: includes decimal FPS and duration tolerance endpoints.
- `threads`: counts truth levels recorded only on the queue gate.

## [0.2.0] - 2026-12-14

Second numbered release, covering everything merged after v0.1.0.

### Added

- `motion-stack`: code-made motion films; pick the fewest libraries, write a scene as a pure function of time, render headless to MP4 with a purity check, sound rendered before frames (a broken audio() stops in seconds), two-pass loudness to -14 LUFS, and a reproducibility manifest.
- `repo-film`: one command from a repo and a time window to a short film; real git lanes (forks, parallel branches, merges) grow into a flowchart, optionally collapse into the repo's you-are-here map, then an editable end card. Built on motion-stack.
- `code-built-3d`: build 3D scenes from code-made parts and take them apart (technical-illustration render, isometric camera, shell removal, exploded views with parts list, endless chunks), with a vendored three.js, an endless-tower demo and a headless check script.
- `form-motion`: ten UI micro-interactions defined by prompts, sharing one retargetable damped spring, with an offline reference catalog and a real pointer/keyboard acceptance script (155 checks).
- `hud-interface`: game-HUD style page shell with a liquid-marble shader backdrop and optional HTML-in-Canvas glass panels, with a demo and a headless check script.
- `loop-close`: work-loop method that fixes the decision, metric and quit condition before starting and ends every study or feature with adopt / reject / needs-evidence.
- `code-film`: make story-driven animated short films from code; a single three.js HTML file renders picture and sound from time `t` to MP4, with story and craft guides, reusable characters, and render, stills and check scripts.
- `ascii-backdrop`: animated ASCII-character backdrop for UI pages; any subject (presets, text, image, video or a custom canvas draw function), printed as brightness, edge or shape-matched glyphs, braille, ordered dither or colour tiles, with cursor glow, a CRT finish, text decode and image-dissolve helpers, from a dependency-free engine, demo page and screenshot check script.
- `avoidance-coach`: guided self-help conversation for someone stuck in an avoidance loop (low mood, emptiness, stress or loneliness escaped through games or scrolling), with layered questions, tools and a safety reference; not for diagnosis or crisis care.
- `agent-qa-testing`: validate agent-qa YAML, run a selected regression test, and triage failed or healed runs with memidex evidence.
- `skill-checkup`: entry point for the standalone skill-checkup tool (pinned to v0.2.1), a read-only check of installed Claude Code and Codex skills for broken links, drifted copies and competing descriptions; split from `skill-usage-stats`.
- `model-inference-optimize`: one experiment loop for speeding up real model inference (correctness alignment, profiling, memory, backends, kernels, FP8/compile, caching, quality regression and GPU cost), with anonymised cases.
- `ip-check`: VPNDetection as a reputation source and InternetData as a geo source.
- Outcome evals under `evals/`: matched outcome checks for five skills,
  script context on planning and trending tasks, and agent tool choice,
  error recovery and independent report checks.

### Changed

- The installer checks for Python 3 and PyYAML before cloning or linking
  anything, and reads runtime compatibility through the validator's own parser.
- The installer only replaces or removes links it created: it skips skill
  targets it does not own and keeps user files left next to a managed link.
- Installable skill count updated from 109 to 121.
- The public Pages site generates skill totals from the registry, matches the
  installation guidance, and shows task evidence, review tiers and
  `frontend-design` provenance in the catalog.
- `skill-ecosystem-doctor` keeps a skill's declared primary source when
  cleaning retired or quarantined glob projections.
- `typescript-project` gained gotchas on verifying behaviour, typecheck,
  lockfiles and pending LLM checks; `codebase-audit` and `typescript-project`
  evals now check outcomes.
- `repo-film` refuses foreign output directories, keeps local dependencies and
  backs up edited templates; `form-motion` documents which samples carry the
  verifier hooks.
- `ip-check` documents where it sends geolocation queries.
- README explains Claude Code shared skill discovery and links the Keep layer
  to fibo; `model-inference-optimize` links the now-public peerscope repo.
- Removed personal traces from specs, comments and test fixtures.

### Fixed

- `motion-stack`: stops the render when ffmpeg cannot encode, skips loudnorm
  when the sound cannot be measured, keeps the home path out of the manifest,
  and points the missing-Playwright hint at `kit/`.
- `repo-film`: reads branches, remotes, tags and HEAD instead of `--all`,
  keeps the graph growing for linear windows and early forks, and keeps the
  newest commits across interleaved branches.
- `hud-interface`: glass panel clicks land on the right rows at
  devicePixelRatio 2.
- `sol-luna-router`: keeps definitive failure codes, keeps the timeout ledger
  for UTF-8 output, and delimits resume positional arguments.
- `product-manager-toolkit`: the RICE prioritizer rejects non-finite inputs,
  ambiguous CSV rows and computed scores, compares fractional effort and
  percentages exactly, ranks before rounding, and keeps multiline names and
  pipes in one report cell; interview analysis respects smart apostrophes and
  leaves labeled interviewer turns out of customer findings.
- `skill-creator`: benchmark aggregation keeps token units, unknown
  measurements and observed sample sizes; optimization reports render with
  the holdout disabled; repeated review runs keep case metadata.
- `review-agent-harness`: rejects backdated ledger updates and keeps zero and
  false in Markdown reports.
- `build-product-demo`: tells attached cover art from video tracks, ignores
  proven AAC decoder padding in silence checks, and keeps events inside the
  declared playback duration.
- `skill-usage-stats`: keeps JSONL evidence from ripgrep and honours runtime
  selection in Markdown sources.
- `ui-design-system`: keeps tints and shades ordered around brand-500.
- `github-trending`: parses period counts without treating "week" as a
  multiplier.
- Four single-file skills are now visible to the `skills` CLI.
- Outcome eval harness: keeps recording after a failed collection arm,
  verifies screenshot bytes before blind review, reads tool traces by physical
  JSONL records, validates every audit finding line, keeps exact answer bytes
  and line endings on replay, requires primary evidence before a mirror, and
  matches each finder repository to its weekly gain.
- `codebase-audit`: the eval fixture keeps its planted secret literal.
- README links to the four single-file skills; the public Pages site has
  complete metadata, a social preview card and discovery links.

## [0.1.0] - 2026-09-27

First numbered GitHub release. It snapshots `main` at this tag. Installation
still follows `main`; this tag is the version you can check out and cite.

### Changed

- Expanded `clash-doctor` and `clash-routes` with local-hub ownership,
  request-level Mihomo endpoint fallback, and read-only multi-machine checks
  without publishing personal network inventory.
- Tightened the `threads` skill so GitHub queue and merge-capable runs default
  to durable local JSONL evidence, report active skill source, require
  connector/review-thread completion before merge, and prefer writable
  contributor PRs over replacement PRs.

## [2026-06-19]

### Added

- Added the `skill-audit` skill based on Anthropic's Claude Code skills
  lessons, covering skill taxonomy, trigger descriptions, progressive
  disclosure, setup, memory, scripts, hooks, distribution, and measurement.
- Added the `gemma4-local-deploy` skill for local Gemma 4 12B deployment with
  `llama.cpp`, GGUF quantization, Apple Metal, tmux background service
  management, OpenAI-compatible API verification, and resource reporting.
- Added the `architecture-foundation` skill for designing runtime boundaries,
  state ownership, adapter contracts, source-of-truth maps, and convergence
  specs before implementation.
- Added English and Chinese release status sections covering pre-1.0 status,
  current limitations, and support paths.

### Changed

- Corrected current installable skill count references to match the validator
  output of 85 skills.
- Updated the installable skill count from 81 to 82.
- Updated the installable skill count from 80 to 81.
- Tightened the `threads` skill merge gate so GitHub queue work must check
  thread-aware review state, comment closure, delayed auto-review feedback, and
  touched/historical unresolved review threads before reporting completion.
- Expanded `gemma4-local-deploy` with an Ollama-specific route covering
  official `gemma4:12b` pull checks, manual GGUF import, Homebrew sidecar binary
  workarounds, and verification commands.
- Documented 12B long-context operation in `gemma4-local-deploy`, including
  64K/128K context selection, restart commands, `n_ctx` verification, and
  memory/speed caveats.
- Upgraded the `Validate` workflow to Node 24-compatible GitHub Action majors:
  `actions/checkout@v6` and `actions/setup-python@v6`.
- Replaced disabled Discussions links with issue-template support paths.
- Added Gemma 4 QAT profile selection to `gemma4-local-deploy`, covering
  `QAT Q4_0 @ 256K` and side-by-side `32K` versus `256K` comparison runs.

## [2026-06-03]

### Added

- Added the `threads` skill for Codex-native parallel thread workflows,
  including lane maps, disjoint file ownership, independent review lanes, merge
  gates, and cleanup reporting.
- Added this changelog and linked it from the English and Chinese READMEs.

### Changed

- Updated the installable skill count from 79 to 80.

### Fixed

- Fixed pytest root collection behavior through PR #23.

## [2026-06-02]

### Fixed

- Configured pytest root collection so validation does not collect unintended
  test trees.

## [2026-06-01]

### Changed

- Added a simple user mode to `vscode-doctor`.
- Clarified browser-mode exclusions for `vscode-doctor`.
- Salvaged and documented useful progressive skill guidance.

### Fixed

- Fixed broken links in the HarmonyOS extended reference.

## [2026-05-31]

### Added

- Added two personal pain point skills plus Codex adapters.

### Changed

- Hardened personal lifecycle and netfeel guardian skills.
- Merged the personal skill hardening branch through PR #18.

### Fixed

- Replaced hardcoded personal paths in skills with `$HOME` or placeholders.
- Removed hardcoded diagnostic assumptions from `vscode-doctor`.

## [2026-05-30]

### Added

- Added the `vscode-doctor` skill.
- Added migration SEO assets for the Spellbook rename.
- Added VS Code extension guidance.

### Changed

- Rebranded the project from Claude Arsenal to Spellbook and documented runtime
  targets for Claude Code and Codex.
- Hardened the `github-trending` skill.
- Clarified that `vscode-doctor` asks before disabling extensions.

### Fixed

- Removed workspace path hardcoding from `vscode-doctor`.

## [2026-05-29]

### Fixed

- Required explicit Xiaohongshu image environment configuration.
- Rejected symlinks when packaging `skill-creator`.
- Hardened `cliproxy-newapi-stack` maintenance scripts.
- Addressed Xiaohongshu configuration review feedback.

## [2026-05-28]

### Added

- Added the `codex-fluent` skill.
- Added the `codex-retrospective` skill.

### Changed

- Regenerated the skill registry and updated the count to 76 after adding the
  two Codex skills.

## [2026-05-25]

### Changed

- Refreshed `disk-cleaner` with parallel scan support and a numbered menu.

### Fixed

- Resolved dynamic scan root handling in `disk-cleaner`.

## [2026-05-24]

### Added

- Added the proxy-safe network optimizer skill.

### Changed

- Split oversized skill references for progressive disclosure.
- Merged skill governance and progressive disclosure updates through PR #4 and
  PR #6.

## [2026-05-16]

### Added

- Added registry tag-based search, language detection, and offline CLI support
  through PR #3.

## [2026-05-07]

### Added

- Added Codex-facing skill registry validation through PR #2.

## [2026-04-29]

### Fixed

- Handled skill upgrade validation issues.

## [2026-04-28]

### Added

- Added skill registry validation.

## [2026-04-27]

### Added

- Added `cliproxy-deploy` and `cliproxy-newapi-stack` skills.

### Changed

- Added Cliproxy skills to the README catalog.

## [2026-04-09]

### Added

- Added `multi-ai-research` and `ask-opencli` skills.

### Fixed

- Sanitized personal data in the `multi-ai-research` skill.

## [2026-04-04]

### Changed

- Extended `clash-doctor setup-ai` with interactive residential proxy
  configuration support.

## [2026-04-01]

### Added

- Added the `vibeguard` skill.
- Added audit and workflow skills.

### Changed

- Upgraded `clash-doctor` from pure diagnostics into a broader configuration
  management workflow.
- Refreshed the skill catalog in the README.

## [2026-03-20]

### Added

- Added community files for repository health.
- Added the security policy.

## [2026-03-07]

### Added

- Added eight skills: `contributor`, `css-debug`, `gpu-use`, `humanizer`,
  `skill-creator`, `slides`, `strategic-compact`, and `vibeguard`.

### Removed

- Removed the `vibeguard` placeholder because VibeGuard is maintained
  separately.

## [2026-02-25]

### Added

- Added eight new skills, bringing the catalog to 56 skills.

## [2026-02-16]

### Added

- Added the `openclaw-deploy` skill for remote server deployment.

### Fixed

- Documented cookie persistence pitfalls and server login limitations in
  `openclaw-deploy`.

## [2026-02-12]

### Added

- Added the `auto-optimize` skill with dimension rotation scanning.

## [2026-02-06]

### Added

- Added six skills, bringing the catalog to 46 skills.

## [2026-01-23]

### Added

- Added the `figma-to-react` skill.
- Majorly updated `figma-to-code` with comprehensive rules.

### Changed

- Updated the README with `figma-to-react`, bringing the catalog to 40 skills.

## [2026-01-22]

### Added

- Added four skills.
- Revamped the README and added a one-click installer for GitHub Trending.

### Removed

- Removed `mcp-server-development`.
- Removed the One-Command Install row and comparison section from the README.

## [2026-01-15]

### Added

- Added seven skills and commands.

## [2025-12-24]

### Added

- Added the `github-trending` skill for exploring GitHub trends.

## [2025-12-19]

### Added

- Added the `harmonyos-app` skill for HarmonyOS development.
- Added the `app-ui-design` skill for mobile UI design.
- Added framework selection guides.

### Changed

- Migrated the `rust-project` skill guidance to SeaORM.

## [2025-12-18]

### Added

- Added `product-ux-expert`.
- Added six product lifecycle skills for end-to-end product coverage.
- Added hard rules to six product lifecycle skills.

### Changed

- Updated the README with the correct installation guide and all skills.

## [2025-12-17]

### Added

- Added TypeScript, Go, Rust, Python, and Zig project architecture skills.
- Added API, auth, database, and MCP development skills.
- Added a skill testing guide.
- Added a comprehensive skill design document for the new architecture skills.

### Changed

- Updated `typescript-project` with a no-backwards-compatibility principle,
  latest-version strategy, and LiteLLM as the default LLM API gateway.

## [2025-12-16]

### Added

- Added the structured logging skill.
- Added the `structured-logging-lite` variant with TypeScript implementation
  guidance.

## [2025-12-15]

### Added

- Added the `contribution-architect` skill for strategic open-source
  contributions.

## [2025-12-10]

### Added

- Added the `comprehensive-testing` skill.
- Added the `opensource-contributor` agent.
- Added the Issue-to-PR workflow specification.

### Changed

- Moved workflow documentation into the dedicated `workflows/` directory.
- Made AI signatures optional in commits and PRs.

### Fixed

- Corrected skills installation to use subdirectory structure.
- Added YAML frontmatter to the `opensource-contributor` agent.

## [2025-12-09]

### Added

- Initialized the Claude Arsenal repository with the Rust development plugin.
- Added high-priority skills for TDD, debugging, brainstorming, git commits,
  Playwright, and project health auditing.
- Added high-priority agents for tech lead orchestration, code archaeology,
  TypeScript architecture, senior review, Kubernetes, and security auditing.
- Added the `elegant-architecture` skill.
- Added comprehensive skills and agents analysis reports.
