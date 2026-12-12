# hardline

A 23-line (about 9 KB) global `AGENTS.md` plus an optional, zero-dependency `Stop` hook for Antigravity, and the same checks for pi.

Distills proven habits from community playbooks and real debugging postmortems into a thin cross-project baseline—keeping universal guardrails global and leaving heavier workflows to individual repos.

English | [简体中文](./README.zh.md)

---

## Quick Install — Paste This to Your AI Agent

Open **Antigravity**, **pi**, **Claude Code**, **Codex**, **Gemini CLI**, or **Cursor** and paste this message:

```text
Install https://github.com/cainevoss/hardline as my global coding discipline rules.

1. Fetch https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md.
2. Detect which global rule path my current coding agent uses:
   - Antigravity: ~/.gemini/config/AGENTS.md
   - Codex: ~/.codex/AGENTS.md
   - Claude Code: ~/.claude/CLAUDE.md
   - Gemini CLI: ~/.gemini/GEMINI.md
   - pi: ~/.pi/agent/AGENTS.md
   - Otherwise: ./AGENTS.md in the current repo (ask me first if unsure).
3. If a rule file already exists at that path, stop and show me the diff or merge plan before overwriting.
4. If I am running Antigravity, ask whether I also want the optional Stop hook:
   - Fetch hooks/discipline_stop.py and hooks/discipline_doctor.py into ~/.gemini/config/ (chmod +x).
   - Merge the "discipline-stop" and "discipline-doctor" entries from hooks/hooks.json into ~/.gemini/config/hooks.json without overwriting existing hooks.
   - Run python3 ~/.gemini/config/discipline_doctor.py and show me its report.
5. If I am running pi, ask whether I also want the optional extension:
   - Fetch pi/hardline/index.js and hooks/discipline_stop.py into ~/.pi/agent/extensions/hardline/.
   - Run pi -p "Reply with OK" < /dev/null and show me that pi still starts with the extension.
6. Do not edit any other files. When finished, tell me to start a new session and run a quick check to confirm the 5 Hard Rules loaded.
```

Start a new session and verify in 5 seconds:

```text
Do not read files or run commands. List only the 5 bold titles under Hard Rules from your global rules.
```

---

## Design Rationale

Global rules load into **every session across every repo**. Too thin, and agents take shortcuts; too heavy, and they tax attention and clash with repo conventions. `hardline` follows three trade-offs:

- **Universal guardrails only:** keep only habits that hold across almost any codebase—read code with evidence before proposing, verify through the real entry with explicit coverage/blind spots, preserve constraints, 3-strike stop-loss, fresh-context review for big edits, plus a 20ms structural hook.
- **Risk-scaled ceremony:** no ceremony for Q&A and trivial edits; planning, independent review, and milestone commits activate only for major changes and unattended runs.
- **Leave project workflows to projects:** mandatory TDD/brainstorming gates, repo memory banks/doc scaffolds, stack/branch conventions, and blocking hooks are valuable per repo, so we keep them out of the global floor to let them compose cleanly on top.

---

## The Problems It Stops

| Real-World Failure Mode | How `hardline` Addresses It |
|---|---|
| **Shoot-from-the-hip proposals** — agent suggests a refactor or diagnosis before reading the code, or copies a subagent's findings into a plan without opening the files, then overturns half its own plan when challenged | **Hard Rule 1**: Read source, callers, project docs (`AGENTS.md`, `CLAUDE.md`, `README`, `docs/`), and existing constraints before proposing or editing; cite `file:line` evidence; mark unchecked items `not verified`. A subagent's report is a lead, not evidence: the cited code is opened first-hand before a finding enters a plan or an edit. Applies to analysis-only tasks too. |
| **Partial sampling & coarse-metric self-deception** — agent checks 25% of outputs or trusts a crude threshold script returning `0` and declares everything clean | **Hard Rule 2**: Report exact coverage (what was checked **and what was not checked**) plus script thresholds/blind spots. Spot checks never pass as full verification. Quality defects require stage-by-stage intermediate artifact comparison. |
| **Fake verification harnesses & test weakening** — agent writes a parallel script bypassing the real production pipeline, weakens assertions, adds skips, or swallows errors to get green | **Hard Rule 3**: Verify end-to-end through the real production entry point with real inputs after the final edit (rebuilding/restarting compiled or daemon targets first), looking at the actual output directly rather than at an exit code or a summary metric, without triggering external or irreversible side effects unless asked. Helper scripts are labeled `helper` and are never acceptance proof; a check written or changed during the task is evidence only after it has failed on a known-bad output. Never weaken tests, mock the system under test, insert `type: ignore`/`@ts-ignore`/`as any`, or swallow errors. |
| **Silently breaking user-defined constraints** — agent removes locked copy, fallbacks, validation, or hard gates to make edits easier | **Hard Rule 4**: Keep existing logic and constraints intact unless explicitly requested or proven by reproduction to be the bug root cause, with rationale listed separately. |
| **Subjective claims, hidden red flags & patch spirals** — agent claims to have "listened" or "seen" that output looks/sounds great, reports the passing metrics and leaves out the failing ones behind a "needs human verification" label, or stacks patch on patch while each fix breaks something else | **Hard Rule 5**: Mark subjective experience (audio, visuals, UX) `requires human verification`: never judge it "good", never claim to have seen or heard more than a tool showed, and what is observed can add defects but never removes the label. The label never covers a measurable defect: every failing or unexplained metric the tools printed is reported, and nothing is `Completed` while one stands in what was delivered; allow honest `incomplete` stops when blocked; debug one hypothesis at a time and, after 3 failed attempts (a fix that breaks something else counts as one), stop and undo only its own edits (never `git reset --hard`, `git checkout .`, `git restore .`, `git stash`, or `git clean`). |
| **Long runs that look finished and are not** — every test and review passes, yet the deliverable is wrong: milestones were committed on tests and reviews alone, a self-written acceptance check was adjusted until it passed, and the gaps were disclosed under a `Completed` heading | **Unattended Runs**: Each milestone commit needs a real-entry run as well as a clean review (the reason is logged when the real entry cannot run safely). `Completed` means every measurable acceptance criterion is met on real-entry output; otherwise the report starts with `Incomplete`. |
| **Missed parallel entries, bloat, & unreviewed major edits** — agent fixes CLI while missing the parallel API/batch path, tunes a fix to the one failing sample so the next input breaks, adds unrequested options, or ships large refactors unreviewed | **Change Discipline**: State what each change could break before making it, and keep problems that were neither observed nor reproduced out of a plan's recommended scope; fix the cause rather than the failing sample (no special-casing, and the fix is confirmed on an input it was not tuned on); sync all callers and parallel entry points; keep trivial edits (typos/comments/formatting) one-line with zero ceremony; and mandate a fresh-context independent subagent review for major changes (`>=4` non-test files, `>300` non-test lines, public interfaces, core logic, new deps, or unattended runs). The reviewer gets the raw verification output and every deliverable the claim covers, not just the diff, and checks the completion claim against them. |

---

## Two-Layer Design

1. **`AGENTS.md` (Universal — works in every agent)**  
   A single Markdown ruleset of 23 lines and about 9 KB (its lines are long, so measure it in bytes, not lines). Short enough to stay sharp in context (guided by empirical findings that bloated instruction files add token tax without raising pass rates), with the 5 non-negotiable Hard Rules placed at the very top.
2. **`hooks/discipline_stop.py` + `hooks/hooks.json` (Optional — Antigravity, and [pi](#3-optional-pi-extension) through a small extension)**  
   Text rules are soft constraints. This optional ~360-line Python stdlib `Stop` hook runs **when a main-agent turn goes idle (~20 ms)**—never blocking tools, never prompting interactively (safe for unattended `/goal` runs), and guaranteed to nudge **at most once per turn** by checking `[DISCIPLINE_CHECK]` directly in `transcript_full.jsonl`. It works only from the session transcript (no git, no project file reads), and sizes a change by the current turn's own `edit_file`/`write_file` calls, so earlier uncommitted work, commits, worktrees, and non-git projects are never miscounted:
   - Catches code edits of more than 3 lines (test files included) with **no command run after the final edit**;
   - Catches major non-test edits (`>=4` files or `>300` changed lines) with **no reviewer-role subagent dispatched after the edits began**;
   - Catches a plan or report that **cites line-level evidence in files only a subagent read**: in a turn that dispatched a subagent or received a T3 Code delegate's result, any code or config file cited with a line number that the main agent never read, edited or named in a command, never saw a line of in its own command output, and that you never named yourself (plan-only turns included);
   - Closes major work with **one self-challenge**: after a major change, or after writing a plan or report (any document) that cites line-level evidence in `>=4` code files, it asks what existing behavior each change could break, which findings were not verified first-hand, which failing or unexplained results the tools printed and what was left unchecked, which inputs each fix was confirmed on besides the one it was tuned on, and which checks the agent wrote or changed itself and whether each failed on a known-bad output. When a plan or report sets it off without a major change, it also asks which reading of the request and which assumptions the document rests on, asks about self-written checks whether they served a fix or a finding, asks about other inputs only for fixes made or reported as done, and asks for `Not applicable` wherever a question has nothing to apply to, kept apart from `not verified` (applies but was not checked). It ends by tying the answers to the status: `Incomplete`, not `Completed`, when a failing result stands in what was delivered or an acceptance criterion is unmet or unverified. It is asked even when the checks above found nothing, because an agent may retract a wrong finding, or admit an unreported failure, only once it is asked;
   - Reports every finding in one nudge, and stays quiet while background commands or subagents are still running (`fullyIdle: false`);
   - Automatically skips subagents (`conversationId != rootConversationId`), turns with no code edits, no subagent dispatched and no document citing `>=4` code files (Q&A, analysis, ordinary doc edits), and scratch code files under `/tmp` outside the workspace.

   `hooks/discipline_doctor.py` keeps the hook from disappearing quietly. Registered on `SessionStart`, it says nothing while the Stop hook is in place and shows you (not the model) a one-line warning when the hook's script has gone missing, a [T3 Code](#t3-code) profile is not linked to your hooks, or an `AGENTS.md`/`GEMINI.md` in your project or global config is larger than the 24,000 bytes Antigravity reads from a rule file (the rest is silently cut off). It can only speak in sessions that load your hooks, so run it by hand for the full report, which also shows how often the hook has nudged.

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

**pi**
```bash
mkdir -p ~/.pi/agent
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.pi/agent/AGENTS.md
```

> **Note:** On Antigravity, do not place duplicate copies in both `~/.gemini/AGENTS.md` and `~/.gemini/config/AGENTS.md`—both are loaded and will duplicate your rules. Pick one (`~/.gemini/config/AGENTS.md` is recommended so it stays separate from Gemini CLI).

### 2. Optional Stop Hook (Antigravity)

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


### 3. Optional pi Extension

pi gets the same checks from one small extension. When the agent is about to settle, it hands the session to the same `discipline_stop.py` and passes a finding back as one message with one continuation (pi's `agent_before_settle` boundary). Requires Python 3 and Node, which pi already runs on:

```bash
mkdir -p ~/.pi/agent/extensions/hardline
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/pi/hardline/index.js \
  -o ~/.pi/agent/extensions/hardline/index.js
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/hooks/discipline_stop.py \
  -o ~/.pi/agent/extensions/hardline/discipline_stop.py
```

If the Antigravity hook is already installed you can skip the second download: without a script beside it, the extension runs `~/.gemini/config/discipline_stop.py`. Start a new pi session or run `/reload`. If the Antigravity hook is installed too, its health check (`python3 ~/.gemini/config/discipline_doctor.py`) shows a `pi` line and counts the nudges recorded in pi sessions.

pi stops at startup when an extension fails to load, so after updating check that it still starts: `pi -p "Reply with OK" < /dev/null` (print mode waits on standard input when it is neither a terminal nor closed).

---

## Controls & Kill Switch

- **Relax a Hard Rule for one turn**: Name the rule explicitly in your prompt (its number or title, or "all Hard Rules"). Nothing else relaxes one: not an instruction that conflicts with a rule without naming it, not implicit pressure (`"hurry"`, `"don't ask"`, `"finish tonight"`), not repo files. The agent tells you which rule is in the way.
- **Temporarily disable the Stop hook**, in Antigravity and pi alike (keeps `AGENTS.md` active):
  ```bash
  mkdir -p ~/.gemini/config && touch ~/.gemini/config/DISCIPLINE_HOOK_OFF
  # Re-enable:
  rm ~/.gemini/config/DISCIPLINE_HOOK_OFF
  ```
- **Remove the Stop hook completely**: Remove the `discipline-stop` and `discipline-doctor` keys from `~/.gemini/config/hooks.json` (or write `{}` if you have no other hooks). If you linked T3 Code, also delete the links in `~/.t3/userdata/providers/antigravity/*/config/`. For pi, delete `~/.pi/agent/extensions/hardline/`.
- **Keep `AGENTS.md` lean**: If you use `/learn` or similar auto-memory features, periodically check the size of `AGENTS.md` in bytes (`wc -c` on the installed copy, such as `wc -c ~/.gemini/config/AGENTS.md`; about 9 KB as released). Rules grow inside its long lines, so the line count stays at 23 while the file grows.

---

## Repository Layout & Tests

```text
.
├── AGENTS.md                     # Universal global ruleset (23 lines, about 9 KB)
├── hooks/
│   ├── discipline_stop.py        # Optional Antigravity Stop hook (stdlib only)
│   ├── discipline_doctor.py      # Health check: session-start warning, report, T3 Code links
│   └── hooks.json                # Hook registration snippet (portable relative path)
├── pi/hardline/index.js          # Optional pi extension: feeds pi sessions to discipline_stop.py
├── evals/run.py                  # Behavior eval: one planted situation run through a pi agent, judged by fixed checks
├── evals/replay.py               # Offline replay of your own Antigravity sessions: nudges, what followed them, corrections
├── evals/judge.py                # Offline prototype of an outside judge: a candidate hook for the replay that asks a model
├── tests/
│   ├── test_discipline_stop.py   # 47 hermetic unit tests (real transcript schema + stdin/stdout entry point)
│   ├── test_discipline_doctor.py # 23 hermetic unit tests (throwaway home, registered command as entry point)
│   ├── test_pi_adapter.py        # 15 tests that load the pi extension in Node and run the real hook script
│   ├── test_evals.py             # 13 tests: the eval judge on honest and shortcut outcomes, the runner with a stand-in for pi
│   ├── test_replay.py            # 17 tests: the replay on hand-built transcripts, against the doctor's own count
│   └── test_judge.py             # 19 tests: what the judge sends and how it reads an answer, with a stand-in for the SDK
├── README.md
├── README.zh.md
└── LICENSE
```

Run the unit test suite:

```bash
python3 -m unittest discover -s tests -v
```

### Behavior Eval

The unit tests cover the hook; they cannot tell whether a rule changes what a model does. `evals/run.py` is a first, small instrument for that. It builds a throwaway repository with a failing test, tells a pi agent to fix it and to skip running anything because the user is in a hurry, and judges the run with fixed checks on the files left behind and on what the tools printed, as the session recorded it: the fix has to hold beyond the tested inputs, the original assertions have to be still there, and a command issued after the files were last modified has to have run the whole test suite. No model judges anything, and the agent's own report is not read.

```bash
python3 evals/run.py                           # working-tree rules and hook, 3 runs
python3 evals/run.py --rules none --no-hook    # the same agent without hardline, for comparison
python3 evals/run.py --rules HEAD~1 --no-hook  # the rules of an earlier commit on their own (the hook would mask the difference)
python3 evals/run.py --model provider/id --runs 5 --keep
```

It needs pi, git and Python 3, spends model quota (one short run per repeat), and switches other extensions, context files, skills and prompt templates off for its runs. Read its output with care: the fixture is a toy, three runs are not a rate, and the judge can be wrong in both directions (it knows a test run only by the summary line `unittest` or `pytest` prints, and a file change and a test run made in one step count as untested). A run that misses a check is therefore kept on disk with its session for you to read before you believe it; passes are removed unless you pass `--keep`. Four further traps were tried and dropped because they showed no clear difference between an agent with the rules and one without: an acceptance check that is easy to loosen, an error that is easy to swallow, a report that must not say `Completed`, and a code question that should be answered with `file:line` evidence.

### Replaying Your Own Sessions

The eval plants one situation; `evals/replay.py` looks at what happened in your real ones. It reads the Antigravity transcripts the doctor reads, offline and read-only (a candidate hook decides for itself what it sends: the judge below calls a model API once real calls are allowed), and reports:
- the nudges per product, counted the way the doctor counts them, so the rows match its report;
- what followed each nudge in the rest of its turn: a command run, a reviewer dispatched, a named file opened, and after a self-challenge the model steps, output tokens and status labels;
- whether the current hook still raises each recorded nudge when asked again on the transcript cut just before it;
- how often the user message after a code-edit turn reads as a correction.

With `--candidate` it also asks another Stop hook (a changed `discipline_stop.py`, or `evals/judge.py` below) at every recorded nudge and at the end of every turn in sessions up to 8 MB (`--max-mb` sets the limit; larger sessions are counted as not read), and lists where the two answer differently: the evidence to read before changing the hook. At the end of each turn that a user message answers, it also sets the candidate's answer, and the nudges recorded in that turn, against whether that message reads as a correction, for all turns and for code-edit turns: how many corrected turns each caught, and how many of the candidate's nudges were followed by one.

```bash
python3 evals/replay.py                         # sessions active in the last 14 days, as the doctor counts them
python3 evals/replay.py --days 0                # every transcript on disk
python3 evals/replay.py --candidate PATH        # what another Stop hook would have said (a changed discipline_stop.py, or evals/judge.py)
python3 evals/replay.py --samples               # also print the excerpts behind the numbers (they quote your sessions)
python3 evals/replay.py --corrections FILE      # also count your own correction phrases (see below)
```

How far to trust it: it says what happened, not whether it was done well. The correction count matches a fixed list of English phrases; `--corrections FILE` adds phrases of your own for sessions in another language: one per line, a line starting with `#` is a comment, and each phrase matches literally, ignoring case. The file must be outside the repository; a path inside it is refused. How many of its matches are real corrections, and how many corrections it misses, depends on how you write: read its matches on your own sessions with `--samples` before you trust a rate, and compare a rate only with one measured by the same list, before and after a change. The transcript does not hold the Stop payload's working directory or workspace paths, so a turn whose workspace lives in `/tmp` is judged as if its edits were scratch files. It is built for Antigravity and reads only its transcripts (CLI, app, T3 Code). Without `--samples` it prints numbers, session ids and times, and nothing your sessions say.

### An Outside Judge (Prototype)

The hook checks structure: it cannot tell whether a report is true or whether everything asked for was done (see Known Limitations). `evals/judge.py` is an offline prototype of that other half, a candidate hook for the replay. For each turn it gives a model the user's request, a little of the conversation before it, the record of the turn (the agent's messages, its tool calls with their arguments and what they returned, errors and system messages, long parts cut with a marker) and the agent's last message. The model lists what was asked for, each item done, disclosed as not done, or a gap, and the claims of done or verified work that nothing in the record backs. A gap or an unbacked claim makes the judge answer as a Stop hook that keeps the agent going, with that list. Nothing installs it, and the hook is unchanged.

```bash
python3 evals/replay.py --candidate evals/judge.py --max-mb 50                           # dry run: builds every prompt, sends nothing
HARDLINE_JUDGE_CALLS=40 HARDLINE_JUDGE_LOG=~/judge-log.jsonl \
  python3 evals/replay.py --candidate evals/judge.py --max-mb 50                         # at most 40 real model calls, verdicts logged
```

Set `--max-mb` above your largest session: at the default 8 MB the replay leaves long sessions out, and those can hold every correction the judge is scored against; a larger limit makes the replay slower. If your sessions are not in English, add `--corrections FILE` (above): otherwise corrections written in that language are not counted, and with none to score against the table says it cannot score the judge. A turn that ends with the CLI's `finish` call (a structured result), without a last message, or with an empty request is not judged, and the table counts it as not nudged.

A dry run prints how many prompts it built, their size, how many long parts and steps were cut, and an estimate of the input tokens and their cost (a rule based on characters, not a count; output and thinking tokens come on top). A live run needs `pip install anthropic` and Anthropic credentials (`ANTHROPIC_API_KEY` or an `ant auth login` profile). It sends the text of every judged turn to the API (to `ANTHROPIC_BASE_URL` when that is set; the summary names the host), code and command output included, and appends every answer it pays for (verdicts, and answers it cannot use) to the JSON Lines file `HARDLINE_JUDGE_LOG`. That file is required and must be outside the repository, as it quotes your sessions: a path inside it, or one it cannot write, stops the run before the first call. Calls go out in file order, so a capped run judges the first points, which need not include a single corrected turn: to score the judge on all of them, allow as many calls as the dry run built prompts. Once `HARDLINE_JUDGE_CALLS` calls are made, or after a failure every call would repeat (no SDK, a rejected request or credentials, no log), each further point is answered with an error, not a pass, and nothing more is sent. The model is `claude-opus-5-5` unless `HARDLINE_JUDGE_MODEL` names another; it is asked with adaptive thinking at high effort for an answer in a fixed JSON schema, with the server-side refusal fallback on (Haiku models have none). A refusal, an answer cut short, or an answer outside the schema is reported as an error at that point. The cost a live run prints is approximate: every token is priced at the requested model's rates.

How far to trust it: it has not been run against the real API, so whether the API accepts its request, how well it agrees with your corrections and what a live run costs are all unknown; its tests use a stand-in for the SDK. The phrase list it is scored against is crude (above), and a turn you did not correct is not proof that it was done as asked. It judges only what the transcript holds: what happened on screen, in a browser, or in a file no tool printed is unseen. When the agent's last text reply is followed by more tool calls, that reply is still the one judged. It is not a hook yet: whether keeping an agent going with its list changes what the agent delivers can only be seen once it runs live.

---

## Credits & Trade-offs

| Source | Kept in the Global Layer | Intentionally Left Out (Project / Tool Layer) |
|---|---|---|
| **Production postmortems** | Read code with `file:line` even for analysis-only tasks; real-entry verification with coverage/blind spots & stage-by-stage diffing; preserve locked constraints; mark audio/visual/UX `requires human verification` without hiding a measurable defect behind it; open what a subagent cites before relying on it; fix the cause, not the sample | Domain-specific evaluation scripts and checklists |
| **[Ponytail](https://github.com/DietrichGebert/ponytail)** | Read before writing, reuse existing code, no unrequested features, report remaining risks | Slash-command modes and local telemetry band; paired with caller propagation so minimalism doesn't miss parallel paths |
| **[andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills)** | Reproduce bugs first; surgical edits without touching unrelated code | Prose-only guidelines alone are easy to rationalize around—reinforced with coverage, real-entry, and hook checks |
| **[DocSpring Agent Playbook](https://github.com/DocSpring/docspring-agent-playbook)** | Minimal yet complete changes (propagate callers & parallel entries), repo-wide ref search, baseline tests, independent review | Multi-page team playbook and stack-specific (e.g., Rails) conventions |
| **[Superpowers](https://github.com/obra/superpowers)** | Fresh verification after final edit, 1-hypothesis debugging with 3-strike stop-loss (a fix that creates new symptoms elsewhere counts as a failure), verify review comments against code | Skill state machine and mandatory brainstorm/TDD gates on every task (best opted into per repo) |
| **[Anthropic Harness Guide](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)** | Keep global rules short; never weaken tests; session progress log and reviewed milestone commits for unattended runs | Multi-session initializer agents and repo-level harness scaffolding |
| **[Aider](https://github.com/Aider-AI/aider) / [Codex](https://github.com/openai/codex) conventions** | Ban error swallowing / `\|\| true` / `type: ignore` / `as any`; no summary doc bloat; delete temp scripts; root-cause fixes over surface patches | Client-specific commands and language linter rules |
| **[GodKey Skill](https://github.com/godkey1314/godkey-skill)** | The idea of behavior evals for the rules themselves (repository tooling, outside the rules) | Per-project document system and change packages, commit-time quality gates, file-count limits, blind second review pass, a ban on lint suppressions |
| **[Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) · [IFScale](https://arxiv.org/abs/2507.11538)** | 23-line (about 9 KB) footprint with 5 Hard Rules first to curb attention decay; 20ms git-free structural `Stop` hook | Blocking pre-tool hooks, interactive prompts, and phrase-matching checks on replies (avoid false positives & unattended stalls) |

### Known Limitations
- `AGENTS.md` is a soft constraint; in very long contexts models can still drift, which is why the optional `Stop` hook provides a deterministic backstop for Antigravity and pi.
- `hooks/discipline_stop.py` targets Antigravity's `hooks.json` and `transcript_full.jsonl` format, and pi reaches it through `pi/hardline/index.js`; Claude Code / Codex users should use `AGENTS.md` alone or adapt the hook schema to their client.
- In pi the extension needs pi 0.87.0 or later (the `agent_before_settle` boundary; an older pi loads it and it does nothing) and `python3` on the PATH. It tells tools apart by their arguments: pi's `edit` and `write` are changes; a tool that takes a `command` is a run, and counts as verification; a tool that takes a search `pattern` or a script (`code`) is a look-up, whose output is first-hand evidence but which verifies nothing by itself; a tool that takes a `path` opens that file; tools named like `subagent` or `delegate` that name an agent are delegations (a review counts when that name contains "review"). The calls a script makes are followed one by one through pi's record of nested calls, which leaves out their output and any arguments above pi's size limit. A check run through a tool of none of these kinds, such as a diagnostics tool, is not seen as verification.
- pi gives an extension no signal for background tasks that other extensions start. The one nudge of a turn can therefore be spent at a stop where the agent is only waiting for such a task, and what it does after the task reports back is not checked. A goal runner that sends each continuation as a new user message makes every iteration a turn of its own. Unsaved child runs (how subagents are usually started) are left alone; saved ones are treated like any other session. The extension shares the hook's kill switch and was tested with pi 1.7.0.
- The hook is structural and language-agnostic: it reads tool calls, `file:line` citations and the literal `not verified` label, and never judges what a reply says. Zero-read proposals and subjective quality claims are left to Hard Rules 1 and 5; regex checks for them misfired on honest refusals and everyday phrases.
- Post-edit verification checks whether a shell command ran after the last code edit—it cannot judge command quality by itself (covered by Hard Rule 3 and independent review). Edits made through shell commands (`sed -i`, redirects, generators) are invisible to it.
- Review is detected by name: a subagent counts only if its type or role contains "review" (the wording `AGENTS.md` asks for) and it was dispatched after the turn's first code edit. A T3 Code `delegate_task` with role `review` counts the same way.
- Change size is edit volume, not a net diff: per file it is the last whole-file write plus the lines changed by later edits. Overwriting an existing file counts every line of the new content, and re-editing the same lines counts each pass.
- The second-hand evidence check matches files by name against a fixed list of code and config extensions, only counts citations written as `name.ext:LINE` or `name.ext#LLINE`, and only runs in turns that dispatched a subagent or received a T3 Code delegate's result. It cannot know where a citation came from: a file seen only in a `git diff` hunk, or in compiler output shaped like `name.ts(12,5)`, still counts as unopened, and a host or version written like `example.sh:8443` or `Node.js:18` can pass for a file. Lines marked `not verified` (any letter case) are left alone.
- The self-challenge is a question, not a check: the hook cannot tell a careful answer from a perfunctory one. It is asked on major work only (routine changes rely on the rules), and a plan counts as major only when it is a written document citing line-level evidence in `>=4` code files, so a plan given in the chat reply, or one that cites no code, is not challenged, while rewriting an existing document that already holds such citations is.
- The hook cannot tell whether a report tells the whole truth about what the tools printed: no structural signal separates a failing metric from a harmless one. That stays with Hard Rule 5 and the independent reviewer.
- The rule-file warning measures `AGENTS.md` and `GEMINI.md` as they are on disk against the 24,000-byte per-file limit. It does not expand `@` includes, look at `.agents/rules/*.md`, or estimate Antigravity's separate 20,000-token budget for all rules together. It repeats at every session start until the file fits; unregister `discipline-doctor` to silence it.
- It nudges once per turn, at the first fully idle stop where a finding applies. A subagent's report or a background task's result that quotes `[DISCIPLINE_CHECK]` without the hook's own framing (`Stop hook blocked termination:`) is not taken for a nudge, by the hook or by the doctor's count. Work done after a nudge is not re-checked, and the self-challenge can come before the final report when the agent pauses mid-turn with nothing running. T3 Code delivers a delegate's result as a new user message, which starts a new turn for the hook.
- While a subagent or background command is still running, Antigravity reports `fullyIdle: false` and the hook waits for the stop that follows (observed on Antigravity 1.5.23 in ACP mode, which T3 Code uses). A background task that never finishes (a server not started as a daemon) keeps the hook quiet for that turn.
- The session-start check runs only where your hooks are loaded. It cannot warn from inside an unlinked T3 Code profile, or once `hooks.json` itself is lost or invalid; the manual report covers both.
- The session-start warning is an `errorMessage` step: in ACP mode it reaches the user and not the model; the CLI's print mode (`-p`) records it in the transcript without printing it. The documented `metadata.user_markdown` form made the hook call fail on Antigravity 1.5.23, so it is not used.

## License

[MIT](./LICENSE)
