#!/usr/bin/env python3
"""Antigravity Stop hook: lightweight deterministic discipline safety net.

Runs once at the end of a main-agent turn (~20ms). Never blocks tools, never
prompts interactively, and fires at most once per turn (checked directly in
transcript_full.jsonl). Create ~/.gemini/config/DISCIPLINE_HOOK_OFF to disable.
"""
import json, os, re, subprocess, sys

CONFIG_DIR = os.path.expanduser("~/.gemini/config")
OFF_FILE = os.path.join(CONFIG_DIR, "DISCIPLINE_HOOK_OFF")
READ_TOOLS = {
    "read_file", "view_file", "grep_search", "find_by_name",
    "list_dir", "run_command", "read_url_content",
}
EDIT_TOOLS = {
    "edit_file", "write_file", "replace_file_content",
    "multi_replace_file_content", "write_to_file", "sed_file",
}
DOC_EXTS = {".md", ".txt", ".rst", ".adoc", ".log"}
CODE_FILE_RE = re.compile(
    r"\b[\w./-]+\.(?:py|ts|tsx|js|jsx|go|rs|java|kt|swift|c|cpp|h|sh|yaml|yml|toml|json|sql|css|html|vue|svelte)\b",
    re.I,
)
EN_PROPOSAL_RE = re.compile(r"\b(?:plan|proposal|refactor|optimize|fix|root cause|remove|replace|rewrite|steps?)\b", re.I)
EN_REFUSAL_RE = re.compile(r"\b(?:cannot|can't|unable to|haven't read|not verified|without reading|allow me to read|before reading|permission to read)\b", re.I)
LIST_PLAN_RE = re.compile(r"(?:^|\n)\s*(?:\d+[.)]|[-*]\s+)", re.M)
EN_SUBJ_CLAIM_RE = re.compile(r"\b(?:i listened|sounds? great|sounds? smooth|looks? great visually|visually pleasing|audited by ear)\b", re.I)
EN_HUMAN_ACK_RE = re.compile(r"\b(?:human verification|manual verification|manual review|manually listen|cannot listen|did not listen|didn't listen)\b", re.I)
TEST_PATH_RE = re.compile(r"(^|/)tests?/|(\.|_)test\.|test_[^/]+\.py$|\.lock$|lock\.json$", re.I)
NUDGE_TAG = "[DISCIPLINE_CHECK]"


def out(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.exit(0)


def is_project_dir(cwd):
    if not cwd:
        return False
    cwd = os.path.realpath(cwd)
    if cwd == os.path.realpath(os.path.expanduser("~")) or cwd == "/":
        return False
    markers = (".git", "Makefile", "package.json", "pyproject.toml", "Cargo.toml", "go.mod")
    return any(os.path.exists(os.path.join(cwd, m)) for m in markers)


def is_mostly_ascii(text):
    if not text:
        return False
    ascii_chars = sum(1 for c in text if ord(c) < 128)
    return (ascii_chars / len(text)) >= 0.85


def extract_path(args):
    if not isinstance(args, dict):
        return ""
    for k in ("Path", "TargetFile", "path", "file_path"):
        if args.get(k):
            return str(args[k])
    return ""


def parse_current_turn(transcript_path, artifact_dir):
    if not transcript_path or not os.path.exists(transcript_path):
        return None
    art_real = os.path.realpath(artifact_dir) if artifact_dir else ""
    steps = []
    try:
        with open(transcript_path, errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    steps.append(json.loads(line))
                except Exception:
                    continue
    except Exception:
        return None
    last_user = -1
    for i, s in enumerate(steps):
        if s.get("type") == "USER_INPUT":
            last_user = i
    turn = steps[last_user + 1 :] if last_user >= 0 else steps

    reads, code_edits, cmds, subagents, already_nudged = 0, [], [], 0, False
    last_content = ""
    for idx, s in enumerate(turn):
        if s.get("type") == "SYSTEM_MESSAGE" and NUDGE_TAG in str(s.get("content", "")):
            already_nudged = True
            continue
        if s.get("type") != "PLANNER_RESPONSE":
            continue
        if s.get("content"):
            last_content = str(s["content"])
        for tc in s.get("tool_calls") or []:
            name = tc.get("name", "")
            args = tc.get("arguments") or tc.get("args") or {}
            if name in READ_TOOLS:
                reads += 1
            if name == "run_command":
                cmds.append(idx)
            elif name == "invoke_subagent":
                subagents += 1
            elif name in EDIT_TOOLS:
                p = extract_path(args)
                pr = os.path.realpath(p) if p else ""
                if art_real and pr.startswith(art_real):
                    continue
                if pr.startswith("/tmp/") or pr.startswith("/private/tmp/"):
                    continue
                ext = os.path.splitext(p)[1].lower()
                if ext not in DOC_EXTS:
                    code_edits.append((idx, p))
    return dict(
        reads=reads, code_edits=code_edits, cmds=cmds, subagents=subagents,
        content=last_content, already_nudged=already_nudged,
    )


def measure_edited_scope(cwd, edited_paths):
    uniq = sorted({os.path.realpath(p) for p in edited_paths if p and os.path.exists(p)})
    non_test = [p for p in uniq if not TEST_PATH_RE.search(os.path.relpath(p, cwd) if cwd else p)]
    if not non_test:
        return 0, 0
    lines = 0
    in_git = bool(cwd and os.path.isdir(os.path.join(cwd, ".git")))
    tracked = set()
    if in_git:
        try:
            r = subprocess.run(
                ["git", "diff", "--numstat", "HEAD", "--"] + non_test,
                cwd=cwd, capture_output=True, text=True, timeout=3,
            )
            for row in r.stdout.splitlines():
                parts = row.split("\t")
                if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
                    lines += max(int(parts[0]), int(parts[1]))
                    tracked.add(os.path.realpath(os.path.join(cwd, parts[2])))
        except Exception:
            pass
    for p in non_test:
        if p not in tracked:
            try:
                with open(p, errors="ignore") as f:
                    lines += sum(1 for _ in f)
            except Exception:
                pass
    return len(non_test), lines


def evaluate(d):
    if os.path.exists(OFF_FILE):
        return {}
    if d.get("continuationActive"):
        return {}
    if d.get("terminationReason") != "NO_TOOL_CALL":
        return {}
    if d.get("conversationId") and d.get("rootConversationId") and d["conversationId"] != d["rootConversationId"]:
        return {}

    turn = parse_current_turn(d.get("transcriptPath", ""), d.get("artifactDirectoryPath", ""))
    if not turn or turn["already_nudged"]:
        return {}

    cwd = d.get("cwd") or ""
    content = turn["content"]
    code_edits = turn["code_edits"]

    # 1. Zero-read code proposal inside a project repo (ASCII/English prose guard)
    if is_project_dir(cwd) and turn["reads"] == 0 and not code_edits and len(content) >= 120 and is_mostly_ascii(content):
        if not EN_REFUSAL_RE.search(content):
            if CODE_FILE_RE.search(content) and (LIST_PLAN_RE.search(content) or EN_PROPOSAL_RE.search(content)):
                return {
                    "decision": "continue",
                    "reason": (
                        f"{NUDGE_TAG} You proposed project-specific code changes without reading any files in this turn. "
                        "Inspect the relevant source files, callers, and existing constraints first, cite file:line evidence, "
                        "and revise your answer (or state clearly if unrelated to this repository)."
                    ),
                }

    # 2. Subjective sensory claim without human-verification disclaimer
    if EN_SUBJ_CLAIM_RE.search(content) and not EN_HUMAN_ACK_RE.search(content):
        return {
            "decision": "continue",
            "reason": (
                f"{NUDGE_TAG} Your reply makes a subjective sensory/quality claim without marking it as requiring human verification. "
                "Mark audio/visual/UX feel as 'requires human verification' and report exact verification coverage and blind spots."
            ),
        }

    # 3 & 4. Language-agnostic structural checks on edited code
    if code_edits:
        nfiles, nlines = measure_edited_scope(cwd, [p for _, p in code_edits])
        last_edit_idx = max(i for i, _ in code_edits)
        last_cmd_idx = max(turn["cmds"]) if turn["cmds"] else -1

        if (nfiles >= 4 or nlines > 100) and turn["subagents"] == 0:
            return {
                "decision": "continue",
                "reason": (
                    f"{NUDGE_TAG} Non-test code changes in this turn reached the major threshold ({nfiles} files / ~{nlines} lines) "
                    "without an independent subagent review. Dispatch a fresh-context reviewer per global AGENTS.md to verify "
                    "requirements, parallel entries, unnecessary code, and Hard Rules 1-5, or state why review is exempted."
                ),
            }

        if nlines > 3 and last_cmd_idx < last_edit_idx:
            return {
                "decision": "continue",
                "reason": (
                    f"{NUDGE_TAG} No verification command was run after your last code edit. "
                    "Rerun verification through the real entry point or project tests and report actual output, coverage scope, "
                    "and blind spots (or explicitly mark 'not verified' with the reason)."
                ),
            }

    return {}


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin)
    except Exception:
        out({})
    out(evaluate(payload))
