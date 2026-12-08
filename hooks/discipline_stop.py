#!/usr/bin/env python3
"""Antigravity Stop hook: lightweight deterministic discipline safety net. (pi/hardline/index.js feeds it pi sessions.)

Runs when a main-agent turn goes idle (~20ms). Never blocks tools, never prompts
interactively, and nudges at most once per turn (checked directly in
transcript_full.jsonl). Create ~/.gemini/config/DISCIPLINE_HOOK_OFF to disable.

Everything is measured from the transcript (tool calls, their arguments and output,
and what the agent wrote), so it needs no git and never reads project files. Change
size is therefore edit volume: per file, the last whole-file write plus the lines
changed by later edits.

Three checks: nothing run after the last code edit; a major change with no reviewer;
and a plan or report citing line-level evidence in files that only a subagent read.
Major work (a major change, or a written plan or report that cites as many files as
one) also gets one self-challenge: the "what could this break?" a user would otherwise ask.
"""
import json, os, re, sys

CONFIG_DIR = os.path.expanduser("~/.gemini/config")
OFF_FILE = os.path.join(CONFIG_DIR, "DISCIPLINE_HOOK_OFF")
EDIT_TOOLS = {
    "edit_file", "write_file", "replace_file_content",
    "multi_replace_file_content", "write_to_file", "sed_file",
}
DOC_EXTS = {".md", ".txt", ".rst", ".adoc", ".log"}
# .txt files that are dependency/build manifests rather than prose
CODE_TXT_RE = re.compile(
    r"(^|/)(requirements/[^/]+|[\w.-]*(requirements|constraints)[\w.-]*|CMakeLists)\.txt$", re.I,
)
TEST_PATH_RE = re.compile(r"(^|/)tests?/|(\.|_)test\.|(^|/)test_[^/]+\.py$|\.lock$|[.-]lock\.json$", re.I)
REVIEWER_RE = re.compile(r"(?<![A-Za-z])review", re.I)  # "reviewer", not "preview"
# A look-up: what it prints is first-hand like a command's output, but it runs nothing, so it verifies nothing.
# The search tool of the older tool family; the pi extension maps search and script tools to it.
LOOKUP_TOOL = "grep_search"
# A code or config file cited with a line number: src/x.py:34, x.py#L10, also inside markdown links.
# A match can only start where a path starts, which keeps one very long line linear to scan.
CITE_RE = re.compile(
    r"(?<![\w.%/-])/*(?:[\w.%-]+/+)*([\w.-]+\.(?:py|ts|tsx|js|jsx|mjs|cjs|go|rs|java|kt|swift|c|cc|cpp|h|hpp|rb|php|cs|sh|sql"
    r"|vue|svelte|yaml|yml|toml|json))(?::\d|#L\d)"
)
UNVERIFIED_MARK = "not verified"  # the label AGENTS.md prescribes for anything unchecked, in any letter case
HANDBACK_RE = re.compile(r"\s*(?:<USER_REQUEST>\s*)?Delegated task node:")  # how T3 Code opens a delegate's result
# Argument names of edit_file/write_file, then of the older replace_file_content/write_to_file family
OLD_KEYS, NEW_KEYS = ("Target", "TargetContent"), ("Replacement", "ReplacementContent")
CHUNK_KEYS, WRITE_KEYS = ("Edits", "ReplacementChunks"), ("Content", "CodeContent")
TMP_ROOTS = ("/tmp", "/private/tmp")
MAJOR_FILES, MAJOR_LINES, TRIVIAL_LINES = 4, 300, 3
NUDGE_TAG = "[DISCIPLINE_CHECK]"
NUDGE_FRAME = "Stop hook blocked termination: " + NUDGE_TAG  # how Antigravity shows this hook's own nudge
RELAYED_RE = re.compile(r"<SYSTEM_MESSAGE>\s*\[Message\] ")  # a subagent's report or a background task's result


def out(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.exit(0)


def under(path, root):
    return bool(root) and (path == root or path.startswith(root.rstrip(os.sep) + os.sep))


def extract_path(args):
    for k in ("Path", "TargetFile", "path", "file_path"):
        if args.get(k):
            return str(args[k])
    return ""


def is_doc(path):
    return os.path.splitext(path)[1].lower() in DOC_EXTS and not CODE_TXT_RE.search(path)


def is_test(path, cwd):
    try:
        rel = os.path.relpath(path, cwd) if cwd else path
    except ValueError:
        rel = path
    return bool(TEST_PATH_RE.search(rel))


def first(d, keys, default=""):
    for k in keys:
        if k in d:
            return d[k]
    return default


def changed_lines(old, new):
    """Lines that differ between old and new; unchanged context lines are not counted."""
    a, b = old.splitlines(), new.splitlines()
    i = 0
    while i < len(a) and i < len(b) and a[i] == b[i]:
        i += 1
    j = 0
    while j < len(a) - i and j < len(b) - i and a[-1 - j] == b[-1 - j]:
        j += 1
    a, b = a[i : len(a) - j], b[i : len(b) - j]
    if not a or not b or len(a) * len(b) > 250000:  # pure insert/delete, or too large to diff cheaply
        return max(len(a), len(b))
    import difflib  # only needed when an edit has context in the middle
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in ops if tag != "equal")


def edit_size(args):
    """(is_whole_file_write, changed_lines) of one edit call, from its own arguments."""
    chunks = first(args, CHUNK_KEYS, None)
    if isinstance(chunks, list):
        return False, sum(
            changed_lines(str(first(e, OLD_KEYS)), str(first(e, NEW_KEYS))) for e in chunks if isinstance(e, dict)
        )
    content = first(args, WRITE_KEYS, None)
    if content is not None:
        return not args.get("Append"), len(str(content).splitlines())
    return False, changed_lines(str(first(args, OLD_KEYS)), str(first(args, NEW_KEYS)))


def written_text(args):
    """The text an edit call put into a file."""
    chunks = first(args, CHUNK_KEYS, None)
    if isinstance(chunks, list):
        return "\n".join(str(first(e, NEW_KEYS)) for e in chunks if isinstance(e, dict))
    return str(first(args, WRITE_KEYS + NEW_KEYS))


def parse_current_turn(transcript_path, artifact_dir, cwd, workspaces):
    if not isinstance(transcript_path, str) or not transcript_path or not os.path.exists(transcript_path):
        return None
    steps = []
    try:
        with open(transcript_path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    step = json.loads(line)
                except Exception:
                    continue
                if isinstance(step, dict):
                    steps.append(step)
    except Exception:
        return None
    last_user = -1
    for i, s in enumerate(steps):
        if s.get("type") == "USER_INPUT":
            last_user = i

    art_real = os.path.realpath(artifact_dir) if artifact_dir else ""
    cwd_real = os.path.realpath(cwd) if cwd else ""
    roots = [os.path.realpath(w) for w in [cwd] + list(workspaces or []) if w]
    # The current turn: seq numbers every tool call in order, so ordering holds inside one step too
    seq, edits, cmds, reviewers, already_nudged = 0, [], [], [], False
    delegated, written, reply = False, [], ""
    # The whole session: what the main agent has seen of each file with its own tools
    opened, commands, outputs, user_text, pending = set(), [], [], [], []
    for i, s in enumerate(steps):
        kind, in_turn = s.get("type"), i > last_user
        if kind == "USER_INPUT":
            text = str(s.get("content", ""))
            handed_back = bool(HANDBACK_RE.match(text))  # a T3 Code delegate reporting back, not the user
            if i == last_user:
                delegated = handed_back
            if not handed_back:
                user_text.append(text)
        elif kind == "SYSTEM_MESSAGE":
            # A relayed report that quotes the tag without the hook's own framing is not this hook speaking. Every
            # other shape counts, so a change in the host's wording silences the hook rather than repeating a nudge;
            # only a nudge relayed as `[Message]` and stripped of its framing could repeat (no real nudge has been).
            text = str(s.get("content", ""))
            if in_turn and NUDGE_TAG in text and (NUDGE_FRAME in text or not RELAYED_RE.search(text)):
                already_nudged = True
        elif kind == "GENERIC":  # tool results follow their calls in order
            if pending and pending.pop(0) in ("run_command", LOOKUP_TOOL):
                outputs.append(str(s.get("content", "")))
        elif kind == "PLANNER_RESPONSE":
            calls = [tc for tc in s.get("tool_calls") or [] if isinstance(tc, dict)]
            pending = [tc.get("name") for tc in calls]
            if in_turn and not calls and s.get("content"):
                reply = str(s["content"])
            for tc in calls:
                seq += in_turn
                name = tc.get("name", "")
                args = tc.get("args") or tc.get("arguments") or {}
                if not isinstance(args, dict):
                    args = {}
                if name == "run_command":
                    commands.append(str(args.get("CommandLine", "")))
                    if in_turn:
                        cmds.append(seq)
                elif name == LOOKUP_TOOL:  # what it was asked for counts as named, like the text of a command
                    commands.append(" ".join(str(v) for v in args.values()))
                elif name == "read_file":
                    opened.add(os.path.basename(extract_path(args)))
                elif name == "invoke_subagent" or (isinstance(name, str) and name.endswith("delegate_task")):
                    if in_turn:  # T3 Code delegates through mcp_t3-code_delegate_task with a lowercase role
                        delegated = True
                        role = str(args.get("role", "")) if name != "invoke_subagent" else "%s %s" % (
                            args.get("TypeName", ""), args.get("Role", ""))
                        if REVIEWER_RE.search(role):
                            reviewers.append(seq)
                elif name in EDIT_TOOLS:
                    p = extract_path(args)
                    if not p:
                        continue
                    opened.add(os.path.basename(p))
                    if not in_turn:
                        continue
                    pr = os.path.realpath(p if os.path.isabs(p) else os.path.join(cwd_real, p))
                    if is_doc(p):
                        written.append(written_text(args))
                        continue
                    if under(pr, art_real):
                        continue
                    # scratch files in the system temp dir are helpers, unless the workspace itself lives there
                    if any(under(pr, t) for t in TMP_ROOTS) and not any(under(pr, r) for r in roots):
                        continue
                    whole, lines = edit_size(args)
                    edits.append(dict(seq=seq, path=pr, lines=lines, whole=whole, test=is_test(pr, cwd_real)))
    return dict(edits=edits, cmds=cmds, reviewers=reviewers, already_nudged=already_nudged, delegated=delegated,
                docs="\n".join(written), reply=reply, opened=opened, commands=commands, outputs=outputs,
                user_text=user_text)


def cited(text, marked=False):
    """Code files a text cites with a line number; lines already marked `not verified` count only if `marked`."""
    return {m.group(1) for line in text.splitlines() if marked or UNVERIFIED_MARK not in line.lower()
            for m in CITE_RE.finditer(line)}


def secondhand_citations(turn):
    """Files cited with a line number, in a turn that used a subagent, that the main agent has not seen first-hand.

    It never read or edited them, never named them in a command, never saw a line of them in its own
    command output, and the user did not name them.
    """
    if not turn["delegated"]:
        return []
    names = cited(turn["docs"] + "\n" + turn["reply"]) - turn["opened"]
    if not names:
        return []
    named = "\n".join(turn["commands"] + turn["user_text"])
    names = sorted(name for name in names if name not in named)
    if not names:
        return []
    seen = "\n".join(turn["outputs"])  # grep hits and tracebacks are first-hand too
    return [name for name in names if not re.search(re.escape(name) + r'(?::\d|", line \d)', seen)]


def evaluate(d):
    if os.path.exists(OFF_FILE):
        return {}
    if d.get("continuationActive"):
        return {}
    if d.get("terminationReason") != "NO_TOOL_CALL":
        return {}
    # Background commands or subagents are still running: this stop is a wait, not the answer.
    if d.get("fullyIdle") is False:
        return {}
    if d.get("conversationId") and d.get("rootConversationId") and d["conversationId"] != d["rootConversationId"]:
        return {}

    turn = parse_current_turn(
        d.get("transcriptPath", ""), d.get("artifactDirectoryPath", ""), d.get("cwd") or "", d.get("workspacePaths"),
    )
    if not turn or turn["already_nudged"]:
        return {}

    edits = turn["edits"]
    first_edit, last_edit = (edits[0]["seq"], edits[-1]["seq"]) if edits else (0, 0)
    size = {}  # per file: a whole-file write replaces whatever this turn did to it before
    for e in edits:
        size[e["path"]] = e["lines"] if e["whole"] else size.get(e["path"], 0) + e["lines"]
    tests = {e["path"] for e in edits if e["test"]}
    non_test = [n for p, n in size.items() if p not in tests and n > 0]
    nfiles, nlines = len(non_test), sum(non_test)
    major = nfiles >= MAJOR_FILES or nlines > MAJOR_LINES
    findings = []

    # 1. Nothing was run after the last code edit (test files included: an edited test must be run too)
    if sum(size.values()) > TRIVIAL_LINES and not any(c > last_edit for c in turn["cmds"]):
        findings.append(
            "No verification command was run after your last code edit. "
            "Rerun verification through the real entry point or project tests and report actual output, coverage scope, "
            "and blind spots; if it cannot run, report `incomplete` with the blocker."
        )

    # 2. Major non-test change with no reviewer dispatched once the edits had begun
    if major and not any(r > first_edit for r in turn["reviewers"]):
        findings.append(
            f"Non-test code changes in this turn reached the major threshold ({nfiles} files / ~{nlines} lines) "
            "without an independent review. Dispatch a fresh-context reviewer subagent (role name containing "
            "\"reviewer\") per global AGENTS.md: hand it your verification commands with their raw output and every "
            "deliverable, and have it check requirements, parallel entries, unnecessary code, your completion claim "
            "against that output, and Hard Rules 1-5 before finishing."
        )

    # 3. Line-level evidence taken from a subagent's report without opening the file (edits or not)
    unopened = secondhand_citations(turn)
    if unopened:
        findings.append(
            f"Your plan or report cites line-level evidence in {len(unopened)} file(s) you have not opened yourself "
            f"this session ({', '.join(unopened[:6])}{' and more' if len(unopened) > 6 else ''}), in a turn that "
            "used a subagent. A subagent's report is a lead, not evidence: open that code, comments on its design "
            "intent included, then confirm, correct, or retract each finding, or mark it `not verified`."
        )

    # 4. Major work is challenged once, whatever the checks above found: agents retract a wrong finding or
    # admit an unreported failure when asked, so ask. A written plan or report is major when it cites as
    # many files as a major change touches, marked `not verified` or not (a careful plan marks a lot).
    if major:
        findings.append(
            "This was major work, so challenge it once before you finish and put the answers in your report: what "
            "existing behavior could each change, made or proposed, break; which findings did you not verify "
            "first-hand; which failing or unexplained results did your tools print, and what was left unchecked; "
            "which inputs was each fix confirmed on besides the one it was tuned on; which checks did you write or "
            "change yourself, and did each fail on a known-bad output. Answer from the code and tool output, then "
            "correct or retract whatever does not hold; if a failing result stands in what you delivered, or an "
            "acceptance criterion is unmet or unverified, report `Incomplete`, not `Completed`."
        )
    elif len(cited(turn["docs"], marked=True)) >= MAJOR_FILES:
        # A plan or report without a major change is asked what it rests on, and about other inputs only for fixes
        # made or reported: in live plan-only turns that question drew "nothing implemented yet". Checks the agent
        # wrote are asked about for findings as well, since a report often rests on the agent's own scripts.
        findings.append(
            "This was major work, so challenge it once before you finish and put the answers in your report: which "
            "reading of the request and which assumptions does your plan or report rest on, and which did the user's "
            "words or the code settle; what existing behavior could each change, made or proposed, break; which "
            "findings did you not verify first-hand; which failing or unexplained results did your tools print, and "
            "what was left unchecked; which checks did you write or change yourself, for a fix or for a finding, and "
            "did each fail on a known-bad output; and, for fixes made or reported as done, which inputs was each "
            "confirmed on besides the one it was tuned on. Write `Not applicable` where a question has nothing to "
            "apply to, and keep `not verified` for what applies but was not checked. Answer from the code and tool "
            "output, then correct or retract whatever does not hold; if a failing result stands in what you "
            "delivered, or an acceptance criterion is unmet or unverified, report `Incomplete`, not `Completed`."
        )

    if not findings:
        return {}
    if len(findings) > 1:
        findings = [f"({i}) {m}" for i, m in enumerate(findings, 1)]
    return {"decision": "continue", "reason": f"{NUDGE_TAG} " + " ".join(findings)}


if __name__ == "__main__":
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except Exception:
        out({})
    if not isinstance(payload, dict):
        out({})
    try:
        result = evaluate(payload)
    except Exception as e:  # a hook bug must never block the agent; leave a trace instead
        sys.stderr.write(f"discipline_stop: {type(e).__name__}: {e}\n")
        result = {}
    out(result)
