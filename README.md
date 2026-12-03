# hardline

A 23-line global `AGENTS.md` plus an optional, zero-dependency `Stop` hook for Antigravity.

Distills proven habits from community playbooks and real debugging postmortems into a thin cross-project baseline—keeping universal guardrails global and leaving heavier workflows to individual repos.

English | [简体中文](./README.zh.md)

---

## Quick Install — Paste This to Your AI Agent

Open **Antigravity**, **Claude Code**, **Codex**, **Gemini CLI**, or **Cursor** and paste this message:

```text
Install https://github.com/cainevoss/hardline as my global coding discipline rules.

1. Fetch https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md.
2. Detect which global rule path my current coding agent uses:
   - Antigravity: ~/.gemini/config/AGENTS.md
   - Codex: ~/.codex/AGENTS.md
   - Claude Code: ~/.claude/CLAUDE.md
   - Gemini CLI: ~/.gemini/GEMINI.md
   - Otherwise: ./AGENTS.md in the current repo (ask me first if unsure).
3. If a rule file already exists at that path, stop and show me the diff or merge plan before overwriting.
4. If I am running Antigravity, ask whether I also want the optional Stop hook:
   - Fetch hooks/discipline_stop.py and hooks/discipline_doctor.py into ~/.gemini/config/ (chmod +x).
   - Merge the "discipline-stop" and "discipline-doctor" entries from hooks/hooks.json into ~/.gemini/config/hooks.json without overwriting existing hooks.
   - Run python3 ~/.gemini/config/discipline_doctor.py and show me its report.
5. Do not edit any other files. When finished, tell me to start a new session and run a quick check to confirm the 5 Hard Rules loaded.
```

Start a new session and verify in 5 seconds:

```text
Do not read files or run commands. List only the 5 bold titles under Hard Rules from your global rules.
```

---

## Design Rationale

Global rules load into **every session across every repo**. Too thin, and agents take shortcuts; too heavy, and they tax attention and clash with repo conventions. `hardline` follows three trade-offs:

- **Universal guardrails only:** keep only habits that hold across almost any codebase—read code with evidence before proposing, verify through the real entry with explicit coverage/blind spots, preserve constraints, 3-strike stop-loss, fresh-context review for big edits, plus a 20ms structural hook.
- **Risk-scaled ceremony:** zero overhead for Q&A and trivial edits; planning, independent review, and milestone commits activate only for major changes and unattended runs.
- **Leave project workflows to projects:** mandatory TDD/brainstorming gates, repo memory banks/doc scaffolds, stack/branch conventions, and blocking hooks are valuable per repo, so we keep them out of the global floor to let them compose cleanly on top.

---

## The Problems It Stops

| Real-World Failure Mode | How `hardline` Addresses It |
|---|---|
| **Shoot-from-the-hip proposals** — agent suggests a refactor or diagnosis before reading the code, then overturns half its own plan when challenged | **Hard Rule 1**: Read source, callers, project docs (`AGENTS.md`, `CLAUDE.md`, `README`, `docs/`), and existing constraints before proposing or editing; cite `file:line` evidence; mark unchecked items `not verified`. Applies to analysis-only tasks too. |
| **Partial sampling & coarse-metric self-deception** — agent checks 25% of outputs or trusts a crude threshold script returning `0` and declares everything clean | **Hard Rule 2**: Report exact coverage (what was checked **and what was not checked**) plus script thresholds/blind spots. Spot checks never pass as full verification. Quality defects require stage-by-stage intermediate artifact comparison. |
| **Fake verification harnesses & test weakening** — agent writes a parallel script bypassing the real production pipeline, weakens assertions, adds skips, or swallows errors to get green | **Hard Rule 3**: Verify end-to-end through the real production entry point with real inputs after the final edit (rebuilding/restarting compiled or daemon targets first), without triggering external or irreversible side effects unless asked. Label helper scripts `helper`. Never weaken tests, mock the system under test, insert `type: ignore`/`@ts-ignore`/`as any`, or swallow errors. |
| **Silently breaking user-defined constraints** — agent removes locked copy, fallbacks, validation, or hard gates to make edits easier | **Hard Rule 4**: Keep existing logic and constraints intact unless explicitly requested or proven by reproduction to be the bug root cause, with rationale listed separately. |
| **Subjective claims & patch spirals** — agent claims to have "listened" or "seen" that output looks/sounds great, or stacks patches endlessly on the same bug | **Hard Rule 5**: Mark subjective experience (audio, visuals, UX) `requires human verification`; allow honest `incomplete` stops when blocked; debug one hypothesis at a time and, after 3 failed attempts, stop and undo only its own edits (never `git reset --hard`, `git checkout .`, `git restore .`, `git stash`, or `git clean`). |
| **Missed parallel entries, bloat, & unreviewed major edits** — agent fixes CLI while missing the parallel API/batch path, adds unrequested options, or ships large refactors unreviewed | **Change Discipline**: Sync all callers and parallel entry points, keep trivial edits (typos/comments/formatting) one-line with zero ceremony, and mandate a fresh-context independent subagent review for major changes (`>=4` non-test files, `>300` non-test lines, public interfaces, core logic, new deps, or unattended runs). |

---

## Two-Layer Design

1. **`AGENTS.md` (Universal — works in every agent)**  
   A single 23-line Markdown ruleset. Short enough to stay sharp in context (guided by empirical findings that bloated instruction files add token tax without raising pass rates), with the 5 non-negotiable Hard Rules placed at the very top.
2. **`hooks/discipline_stop.py` + `hooks/hooks.json` (Optional — Antigravity only)**  
   Text rules are soft constraints. This optional ~230-line Python stdlib `Stop` hook runs **when a main-agent turn goes idle (~20 ms)**—never blocking tools, never prompting interactively (safe for unattended `/goal` runs), and guaranteed to nudge **at most once per turn** by checking `[DISCIPLINE_CHECK]` directly in `transcript_full.jsonl`. It measures only the current turn's own `edit_file`/`write_file` calls (no git, no project file reads), so earlier uncommitted work, commits, worktrees, and non-git projects are never miscounted:
   - Catches code edits of more than 3 lines (test files included) with **no command run after the final edit**;
   - Catches major non-test edits (`>=4` files or `>300` changed lines) with **no reviewer-role subagent dispatched after the edits began**;
   - Reports both problems in one nudge, and stays quiet while background commands or subagents are still running (`fullyIdle: false`);
   - Automatically skips subagents (`conversationId != rootConversationId`), turns without code edits (Q&A, analysis, doc-only edits), and scratch files under `/tmp` outside the workspace.

   `hooks/discipline_doctor.py` keeps the hook from disappearing quietly. Registered on `SessionStart`, it says nothing while the Stop hook is in place and shows you (not the model) a one-line warning when the hook's script has gone missing or a [T3 Code](#t3-code) profile is not linked to your hooks. It can only speak in sessions that load your hooks, so run it by hand for the full report, which also shows how often the hook has nudged.

---

## Manual Install

### 1. Global Rules (`AGENTS.md`)

> **Warning:** each command below replaces the target file. If you already keep global rules there, back the file up or merge by hand (the Quick Install prompt above shows you a diff first).

**Antigravity**
```bash
mkdir -p ~/.gemini/config
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.gemini/config/AGENTS.md
```

**Codex**
```bash
mkdir -p ~/.codex
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.codex/AGENTS.md
```

**Claude Code**
```bash
mkdir -p ~/.claude
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.claude/CLAUDE.md
```

**Gemini CLI**
```bash
mkdir -p ~/.gemini
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.gemini/GEMINI.md
```

> **Note:** On Antigravity, do not place duplicate copies in both `~/.gemini/AGENTS.md` and `~/.gemini/config/AGENTS.md`—both are loaded and will duplicate your rules. Pick one (`~/.gemini/config/AGENTS.md` is recommended so it stays separate from Gemini CLI).

### 2. Optional Stop Hook (Antigravity Only)

Requires Python 3 (standard library only, zero external packages):

```bash
for f in discipline_stop.py discipline_doctor.py; do
  curl -fsSL "https://raw.githubusercontent.com/cainevoss/hardline/main/hooks/$f" -o ~/.gemini/config/"$f"
  chmod +x ~/.gemini/config/"$f"
done
```

Add the entries from [`hooks/hooks.json`](./hooks/hooks.json) into `~/.gemini/config/hooks.json` (`discipline-doctor` is the optional session-start check):

```json
{
  "discipline-stop": {
    "Stop": [
      {
        "type": "command",
        "command": "python3 ./discipline_stop.py",
        "timeout": 8
      }
    ]
  },
  "discipline-doctor": {
    "SessionStart": [
      {
        "type": "command",
        "command": "python3 ./discipline_doctor.py --hook",
        "timeout": 8
      }
    ]
  }
}
```

Check that the hook is really mounted (this runs the registered command on a made-up unverified edit):

```bash
python3 ~/.gemini/config/discipline_doctor.py
```

Updating an earlier install: repeat the two steps above (the scripts are replaced; add the `discipline-doctor` entry if your `hooks.json` lacks it), then run the check. If you linked T3 Code, run `--fix` again as well.

#### T3 Code

T3 Code runs Antigravity with a private profile (`~/.t3/userdata/providers/antigravity/<id>/`) that shares your rules but not your hooks. Link your hooks into every profile (this shares your whole `hooks.json`, so every hook registered there becomes active in T3 Code as well):

```bash
python3 ~/.gemini/config/discipline_doctor.py --fix
```

Threads started afterwards pick it up. If a profile later lacks the links (for example after you add another Antigravity provider instance), the next session you start in the Antigravity CLI or app, or in a profile that is already linked, warns you. A session inside the unlinked profile cannot, because it loads no hooks: if T3 Code is the only way you run Antigravity, rerun the report after changing its providers.

Side effect to know about: while a profile's `hooks.json` has entries, T3 Code stops offering that Antigravity instance for its own helper text generation (thread titles, commit messages), so choose another text generation model in T3 Code's settings if you rely on it (checked against T3 Code 0.1.13).

---

## Controls & Kill Switch

- **Relax a Hard Rule for one turn**: Name the rule explicitly in your prompt (its number or title, or "all Hard Rules"). Nothing else relaxes one: not an instruction that conflicts with a rule without naming it, not implicit pressure (`"hurry"`, `"don't ask"`, `"finish tonight"`), not repo files. The agent tells you which rule is in the way.
- **Temporarily disable the Stop hook** (keeps `AGENTS.md` active):
  ```bash
  touch ~/.gemini/config/DISCIPLINE_HOOK_OFF
  # Re-enable:
  rm ~/.gemini/config/DISCIPLINE_HOOK_OFF
  ```
- **Remove the Stop hook completely**: Remove the `discipline-stop` and `discipline-doctor` keys from `~/.gemini/config/hooks.json` (or write `{}` if you have no other hooks). If you linked T3 Code, also delete the links in `~/.t3/userdata/providers/antigravity/*/config/`.
- **Keep `AGENTS.md` lean**: If you use `/learn` or similar auto-memory features, periodically check that `AGENTS.md` has not silently grown past ~30 lines.

---

## Repository Layout & Tests

```text
.
├── AGENTS.md                     # 23-line universal global ruleset
├── hooks/
│   ├── discipline_stop.py        # Optional Antigravity Stop hook (stdlib only)
│   ├── discipline_doctor.py      # Health check: session-start warning, report, T3 Code links
│   └── hooks.json                # Hook registration snippet (portable relative path)
├── tests/
│   ├── test_discipline_stop.py   # 32 hermetic unit tests (real transcript schema + stdin/stdout entry point)
│   └── test_discipline_doctor.py # 18 hermetic unit tests (throwaway home, registered command as entry point)
├── README.md
├── README.zh.md
└── LICENSE
```

Run the unit test suite:

```bash
python3 -m unittest discover -s tests -v
```

---

## Credits & Trade-offs

| Source | Kept in the Global Layer | Intentionally Left Out (Project / Tool Layer) |
|---|---|---|
| **Production postmortems** | Read code with `file:line` even for analysis-only tasks; real-entry verification with coverage/blind spots & stage-by-stage diffing; preserve locked constraints; mark audio/visual/UX `requires human verification` | Domain-specific evaluation scripts and checklists |
| **[Ponytail](https://github.com/DietrichGebert/ponytail)** | Read before writing, reuse existing code, no unrequested features, report remaining risks | Slash-command modes and local telemetry band; paired with caller propagation so minimalism doesn't miss parallel paths |
| **[andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills)** | Reproduce bugs first; surgical edits without touching unrelated code | Prose-only guidelines alone are easy to rationalize around—reinforced with coverage, real-entry, and hook checks |
| **[DocSpring Agent Playbook](https://github.com/DocSpring/docspring-agent-playbook)** | Minimal yet complete changes (propagate callers & parallel entries), repo-wide ref search, baseline tests, independent review | Multi-page team playbook and stack-specific (e.g., Rails) conventions |
| **[Superpowers](https://github.com/obra/superpowers)** | Fresh verification after final edit, 1-hypothesis debugging with 3-strike stop-loss, verify review comments against code | Skill state machine and mandatory brainstorm/TDD gates on every task (best opted into per repo) |
| **[Anthropic Harness Guide](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)** | Keep global rules short; never weaken tests; session progress log and reviewed milestone commits for unattended runs | Multi-session initializer agents and repo-level harness scaffolding |
| **[Aider](https://github.com/Aider-AI/aider) / [Codex](https://github.com/openai/codex) conventions** | Ban error swallowing / `\|\| true` / `type: ignore` / `as any`; no summary doc bloat; delete temp scripts | Client-specific commands and language linter rules |
| **[Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) · [IFScale](https://arxiv.org/abs/2507.11538)** | 23-line footprint with 5 Hard Rules first to curb attention decay; 20ms git-free structural `Stop` hook | Blocking pre-tool hooks, interactive prompts, and prose regex checks (avoid false positives & unattended stalls) |

### Known Limitations
- `AGENTS.md` is a soft constraint; in very long contexts models can still drift, which is why the optional `Stop` hook provides a deterministic backstop for Antigravity.
- `hooks/discipline_stop.py` targets Antigravity's `hooks.json` and `transcript_full.jsonl` format; Claude Code / Codex users should use `AGENTS.md` alone or adapt the hook schema to their client.
- The hook is purely structural and language-agnostic: it reads tool calls, not prose. Zero-read proposals and subjective quality claims are left to Hard Rules 1 and 5; regex checks for them misfired on honest refusals and everyday phrases.
- Post-edit verification checks whether a shell command ran after the last code edit—it cannot judge command quality by itself (covered by Hard Rule 3 and independent review). Edits made through shell commands (`sed -i`, redirects, generators) are invisible to it.
- Review is detected by name: a subagent counts only if its type or role contains "review" (the wording `AGENTS.md` asks for) and it was dispatched after the turn's first code edit. A T3 Code `delegate_task` with role `review` counts the same way.
- Change size is edit volume, not a net diff: per file it is the last whole-file write plus the lines changed by later edits. Overwriting an existing file counts every line of the new content, and re-editing the same lines counts each pass.
- It nudges once per turn, so work done after a nudge is not re-checked.
- While a subagent or background command is still running, Antigravity reports `fullyIdle: false` and the hook waits for the stop that follows (observed on Antigravity 1.5.23 in ACP mode, which T3 Code uses). A background task that never finishes (a server not started as a daemon) keeps the hook quiet for that turn.
- The session-start check runs only where your hooks are loaded. It cannot warn from inside an unlinked T3 Code profile, or once `hooks.json` itself is lost or invalid; the manual report covers both.
- The session-start warning is an `errorMessage` step: in ACP mode it reaches the user and not the model; the CLI's print mode (`-p`) records it in the transcript without printing it. The documented `metadata.user_markdown` form made the hook call fail on Antigravity 1.5.23, so it is not used.

## License

[MIT](./LICENSE)
