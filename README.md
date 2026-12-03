# agent-discipline

A concise global `AGENTS.md` (23 lines) plus an optional, zero-dependency `Stop` hook for Antigravity that stops the most costly AI coding-agent failure modes—without heavyweight workflows, plugin packs, or per-project boilerplate.

English | [简体中文](./README.zh.md)

---

## Quick Install — Paste This to Your AI Agent

Open **Antigravity**, **Claude Code**, **Codex**, **Gemini CLI**, or **Cursor** and paste this message:

```text
Install https://github.com/ryananthonymartinez/agent-discipline as my global coding discipline rules.

1. Fetch https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md.
2. Detect which global rule path my current coding agent uses:
   - Antigravity: ~/.gemini/config/AGENTS.md
   - Codex: ~/.codex/AGENTS.md
   - Claude Code: ~/.claude/CLAUDE.md
   - Gemini CLI: ~/.gemini/GEMINI.md
   - Otherwise: ./AGENTS.md in the current repo (ask me first if unsure).
3. If a rule file already exists at that path, stop and show me the diff or merge plan before overwriting.
4. If I am running Antigravity, ask whether I also want the optional Stop hook:
   - Fetch hooks/discipline_stop.py to ~/.gemini/config/discipline_stop.py (chmod +x).
   - Merge the "discipline-stop" entry from hooks/hooks.json into ~/.gemini/config/hooks.json without overwriting existing hooks.
5. Do not edit any other files. When finished, tell me to start a new session and run a quick check to confirm the 5 Hard Rules loaded.
```

Start a new session and verify in 5 seconds:

```text
Do not read files or run commands. List only the 5 bold titles under Hard Rules from your global rules.
```

---

## The Problems It Stops

| Real-World Failure Mode | How `agent-discipline` Addresses It |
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

---

## Manual Install

### 1. Global Rules (`AGENTS.md`)

> **Warning:** each command below replaces the target file. If you already keep global rules there, back the file up or merge by hand (the Quick Install prompt above shows you a diff first).

**Antigravity**
```bash
mkdir -p ~/.gemini/config
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md \
  -o ~/.gemini/config/AGENTS.md
```

**Codex**
```bash
mkdir -p ~/.codex
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md \
  -o ~/.codex/AGENTS.md
```

**Claude Code**
```bash
mkdir -p ~/.claude
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md \
  -o ~/.claude/CLAUDE.md
```

**Gemini CLI**
```bash
mkdir -p ~/.gemini
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md \
  -o ~/.gemini/GEMINI.md
```

> **Note:** On Antigravity, do not place duplicate copies in both `~/.gemini/AGENTS.md` and `~/.gemini/config/AGENTS.md`—both are loaded and will duplicate your rules. Pick one (`~/.gemini/config/AGENTS.md` is recommended so it stays separate from Gemini CLI).

### 2. Optional Stop Hook (Antigravity Only)

Requires Python 3 (standard library only, zero external packages):

```bash
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/hooks/discipline_stop.py \
  -o ~/.gemini/config/discipline_stop.py
chmod +x ~/.gemini/config/discipline_stop.py
```

Add the `discipline-stop` entry from [`hooks/hooks.json`](./hooks/hooks.json) into `~/.gemini/config/hooks.json`:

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
  }
}
```

---

## Controls & Kill Switch

- **Relax a Hard Rule for one turn**: Name the rule explicitly in your prompt (its number or title, or "all Hard Rules"). Nothing else relaxes one: not an instruction that conflicts with a rule without naming it, not implicit pressure (`"hurry"`, `"don't ask"`, `"finish tonight"`), not repo files. The agent tells you which rule is in the way.
- **Temporarily disable the Stop hook** (keeps `AGENTS.md` active):
  ```bash
  touch ~/.gemini/config/DISCIPLINE_HOOK_OFF
  # Re-enable:
  rm ~/.gemini/config/DISCIPLINE_HOOK_OFF
  ```
- **Remove the Stop hook completely**: Remove the `discipline-stop` key from `~/.gemini/config/hooks.json` (or write `{}` if you have no other hooks).
- **Keep `AGENTS.md` lean**: If you use `/learn` or similar auto-memory features, periodically check that `AGENTS.md` has not silently grown past ~30 lines.

---

## Repository Layout & Tests

```text
.
├── AGENTS.md                     # 23-line universal global ruleset
├── hooks/
│   ├── discipline_stop.py        # Optional Antigravity Stop hook (stdlib only)
│   └── hooks.json                # Hook registration snippet (portable relative path)
├── tests/
│   └── test_discipline_stop.py   # 31 hermetic unit tests (real transcript schema + stdin/stdout entry point)
├── README.md
├── README.zh.md
└── LICENSE
```

Run the Stop-hook unit test suite:

```bash
python3 -m unittest discover -s tests -v
```

---

## Credits & Honest Limitations

Synthesizes practical ideas from real production failures along with public engineering playbooks and short rulesets (Ponytail, Karpathy-inspired short rules, DocSpring's agent playbook, Superpowers' verification/debugging/code-review modules, Anthropic's long-running agent harness guidance, and Aider/Codex conventions)—while intentionally leaving out heavyweight multi-document frameworks (memory banks, mandatory global TDD, spec-driven scaffolds).

**Known boundaries:**
- `AGENTS.md` is a soft constraint; in very long contexts models can still drift, which is why the optional `Stop` hook provides a deterministic backstop for Antigravity.
- `hooks/discipline_stop.py` targets Antigravity's `hooks.json` and `transcript_full.jsonl` format; Claude Code / Codex users should use `AGENTS.md` alone or adapt the hook schema to their client.
- The hook is purely structural and language-agnostic: it reads tool calls, not prose. Zero-read proposals and subjective quality claims are left to Hard Rules 1 and 5; regex checks for them misfired on honest refusals and everyday phrases.
- Post-edit verification checks whether a shell command ran after the last code edit—it cannot judge command quality by itself (covered by Hard Rule 3 and independent review). Edits made through shell commands (`sed -i`, redirects, generators) are invisible to it.
- Review is detected by name: a subagent counts only if its type or role contains "review" (the wording `AGENTS.md` asks for) and it was dispatched after the turn's first code edit.
- Change size is edit volume, not a net diff: per file it is the last whole-file write plus the lines changed by later edits. Overwriting an existing file counts every line of the new content, and re-editing the same lines counts each pass.
- It nudges once per turn, so work done after a nudge is not re-checked.
- Waiting on `fullyIdle` follows Antigravity's documented `Stop` contract and has not been observed in a live session. A background task that never finishes (a server not started as a daemon) keeps the hook quiet for that turn.

## License

[MIT](./LICENSE)
