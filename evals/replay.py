#!/usr/bin/env python3
"""Replay your own Antigravity transcripts offline: what the Stop hook said, what the agent did next, and how often
you had to correct the agent. It only reads; nothing here is loaded by the rules, the hook, the extension or the doctor.
(A candidate decides for itself what it does: evals/judge.py sends turns to a model API once real calls are allowed.)

  python3 evals/replay.py                   sessions active in the doctor's window (14 days)
  python3 evals/replay.py --days 0          every transcript on disk
  python3 evals/replay.py --candidate PATH  also ask another Stop hook (a changed discipline_stop.py, or evals/judge.py)
  python3 evals/replay.py --samples         also print the excerpts behind the numbers (they quote your sessions)
  python3 evals/replay.py --corrections FILE  also count your own correction phrases, one per line (a local file)

What each number is, and how far to trust it:
- Sessions, user turns and nudges are counted the way the doctor counts them (a relayed report that only quotes the
  tag is not a nudge), so these rows must match the doctor's report for the same window.
- After a nudge, in the rest of its turn: a command run (verification), a reviewer dispatched (review), a named file
  opened (second-hand); for the self-challenge, the model steps and output tokens that followed and the status labels
  in the last reply. They say what happened, not whether it was done well.
- The current hook is asked again on each transcript cut just before a recorded nudge. A nudge it would not raise
  again is listed: an older hook, a check since removed, or a turn this replay sees differently (blind spots below).
- Corrections: the user message that follows a code-edit turn is matched against a fixed list of English phrases, plus
  the phrases of a local --corrections file (for sessions in another language; keep that file out of the repository).
  The list is crude, so a rate is only comparable with a rate measured by the same list, before and after a change.
- --candidate asks both hooks at every recorded nudge and at the end of every turn of sessions up to --max-mb. At the end
  of each turn a user message answers, it sets the candidate's answer, and the nudges recorded in that turn, against
  whether that message corrects; and it prints the candidate's own summary() when the candidate has one.
It is built for Antigravity and reads only its transcripts. Blind spot: the Stop payload's cwd and workspace paths are
not in the transcript, so a turn whose workspace lives in /tmp is judged as if its edits were scratch files.
"""
import argparse, glob, importlib.machinery, importlib.util, json, os, re, statistics, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = 10  # excerpts kept per number, printed only with --samples
LABELS = (("Incomplete", re.compile(r"\bincomplete\b", re.I)),  # labels AGENTS.md and the hook's self-challenge ask for
          ("not verified", re.compile(r"not verified", re.I)),
          ("Not applicable", re.compile(r"not applicable", re.I)))
# What a user writes when the agent got it wrong. Fixed on purpose: compare rates measured with this list only. Words
# that can as well open an instruction given before any work, such as "again", are left out.
# Sessions in another language need their own phrases: --corrections reads them from a local file, never from the repo.
CORRECTION_RE = re.compile(r"\bI told you\b|\bI said\b|\byou forgot\b|\bas I said\b|\bstill (?:not|didn't|doesn't)\b", re.I)
REQUEST_RE = re.compile(r"(?s)<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>")
WRAPPER_RE = re.compile(r"(?s)<t3_code_instructions>.*?</t3_code_instructions>")  # a client's instructions, not the user's
NAMED_RE = re.compile(r"not opened yourself this session \(([^)]*)\)")


def load(name, path):
    """A module from a file of any name (a candidate is often saved with `git show REV:hooks/discipline_stop.py > old`)."""
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


hook = load("hardline_replay_hook", os.path.join(ROOT, "hooks", "discipline_stop.py"))
doctor = load("hardline_replay_doctor", os.path.join(ROOT, "hooks", "discipline_doctor.py"))
TAG = hook.NUDGE_TAG
KINDS = [name for name, _ in doctor.NUDGE_KINDS]


def kinds_in(text):
    return [name for name, marker in doctor.NUDGE_KINDS if marker in text]


def correction_pattern(path=None):
    """The fixed English list, plus the phrases of a local file at path (one per line; a line starting with # is a
    comment), and how many phrases the file added."""
    if not path:
        return CORRECTION_RE, 0
    with open(path, encoding="utf-8-sig") as f:  # a byte order mark is not part of the first phrase
        phrases = [line.strip() for line in f if line.strip() and not line.lstrip().startswith("#")]
    if not phrases:
        return CORRECTION_RE, 0
    return re.compile("|".join([CORRECTION_RE.pattern] + [re.escape(phrase) for phrase in phrases]), re.I), len(phrases)


def request(content):
    """What the user wrote: inside <USER_REQUEST> when the host wraps it, without a client's instructions."""
    match = REQUEST_RE.search(content)
    return WRAPPER_RE.sub("", match.group(1) if match else content).strip()


def calls(step):
    found = []
    for call in step.get("tool_calls") or []:
        if isinstance(call, dict):
            args = call.get("args") or call.get("arguments") or {}
            found.append((str(call.get("name", "")), args if isinstance(args, dict) else {}))
    return found


# code_lines and reviewer mirror what the hook does inline (the edit sizing in parse_current_turn and evaluate, and the
# reviewer test in parse_current_turn of hooks/discipline_stop.py): change them together.
def code_lines(turn_calls, artifact_dir):
    """Lines of code a turn changed, sized as the hook sizes them (without the workspace paths it is given)."""
    art, size = os.path.realpath(artifact_dir), {}
    for name, args in turn_calls:
        path = hook.extract_path(args) if name in hook.EDIT_TOOLS else ""
        if not path or hook.is_doc(path):
            continue
        real = os.path.realpath(path)
        if hook.under(real, art) or any(hook.under(real, root) for root in hook.TMP_ROOTS):
            continue
        whole, lines = hook.edit_size(args)
        size[real] = lines if whole else size.get(real, 0) + lines
    return sum(size.values())


def reviewer(name, args):
    """A reviewer dispatched the way the hook recognises one."""
    if name == "invoke_subagent":
        return bool(hook.REVIEWER_RE.search("%s %s" % (args.get("TypeName", ""), args.get("Role", ""))))
    return name.endswith("delegate_task") and bool(hook.REVIEWER_RE.search(str(args.get("role", ""))))


def one_line(text, limit=160):
    return " ".join(str(text).split())[:limit]


class Asker:
    """Asks hook modules about a transcript cut at a given step, through a scratch copy of that transcript."""

    def __init__(self, modules, scratch):
        self.modules, self.path = modules, os.path.join(scratch, "transcript_full.jsonl")
        for module in modules:  # the developer's own kill switch must not silence a replay
            module.OFF_FILE = os.path.join(scratch, "kill-switch-never-set")

    def ask(self, lines, cut, brain):
        with open(self.path, "w", encoding="utf-8") as f:
            f.writelines(lines[:cut])
        sid = os.path.basename(brain)
        payload = {"transcriptPath": self.path, "artifactDirectoryPath": brain, "cwd": "", "workspacePaths": [],
                   "conversationId": sid, "rootConversationId": sid, "terminationReason": "NO_TOOL_CALL",
                   "fullyIdle": True, "continuationActive": False, "hookEventName": "Stop"}
        answers = []
        for module in self.modules:
            try:
                answers.append(module.evaluate(dict(payload)))
            except Exception as error:  # a broken hook is shown as its answer, never hidden; by type only, as its
                answers.append({"error": type(error).__name__})  # message can quote the transcript
        return answers


def describe(current, other):
    if "error" in current or "error" in other:
        return "error: " + (current.get("error") or other.get("error"))
    speaks = current.get("decision") == "continue", other.get("decision") == "continue"
    if all(speaks):
        return "both nudge, different text"
    return "only the current hook nudges" if speaks[0] else "only the candidate nudges"


def replay_session(report, asker, label, path, lines, max_mb, correcting=CORRECTION_RE):
    steps = []
    for line in lines:
        try:
            step = json.loads(line)
        except ValueError:
            step = None
        steps.append(step if isinstance(step, dict) else {})
    users = [i for i, s in enumerate(steps) if s.get("type") == "USER_INPUT"]
    if not users:
        return  # a subagent's own transcript: the hook and the doctor leave it alone
    brain = os.path.dirname(os.path.dirname(os.path.dirname(path)))
    sid, row, cand = os.path.basename(brain), report["products"][label], report["candidate"]
    nudges = [i for i, s in enumerate(steps) if s.get("type") == "SYSTEM_MESSAGE" and TAG in lines[i] and doctor.is_nudge(lines[i])]
    report["sessions_read"] += 1
    row["sessions"], row["turns"], row["nudges"] = row["sessions"] + 1, row["turns"] + len(users), row["nudges"] + len(nudges)
    bounds = list(zip(users, users[1:] + [len(steps)]))

    for i in nudges:
        recorded = kinds_in(lines[i])
        row["kinds"] = [count + (name in recorded) for count, name in zip(row["kinds"], KINDS)]
        end = next((e for u, e in bounds if u < i < e), None)
        if end is None:
            continue  # recorded before any user turn: counted, as the doctor does, but it has no turn to follow
        after = steps[i + 1:end]
        followed = [c for s in after if s.get("type") == "PLANNER_RESPONSE" for c in calls(s)]
        planner = [s for s in after if s.get("type") == "PLANNER_RESPONSE"]
        replies = [str(s["content"]) for s in planner if s.get("content") and not s.get("tool_calls")]
        last, ts = (replies[-1] if replies else ""), str(steps[i].get("created_at", ""))
        named = NAMED_RE.search(str(steps[i].get("content", "")))
        names = set(named.group(1).replace(" and more", "").split(", ")) if named else set()
        acted = {"verification": any(name == "run_command" for name, _ in followed),
                 "review": any(reviewer(name, args) for name, args in followed),
                 "second-hand": any(name == "read_file" and os.path.basename(hook.extract_path(args)) in names
                                    for name, args in followed)}
        for kind in recorded:
            tally = report["after"][kind]
            tally["nudges"] += 1
            if kind == "self-challenge":
                tally["steps"].append(len(planner))
                tally["tokens"].append(sum(int(s.get("output_tokens") or 0) for s in planner))
                for name, pattern in LABELS:
                    tally["labels"][name] += bool(pattern.search(last))
            else:
                tally["acted"] += acted[kind]
            if len(tally["samples"]) < SAMPLES:
                tally["samples"].append((ts, label, sid, acted.get(kind), one_line(last)))
        answers = asker.ask(lines, i, brain)
        now = ["error " + answers[0]["error"]] if "error" in answers[0] else kinds_in(answers[0].get("reason", ""))
        fidelity = report["fidelity"]
        fidelity["points"] += 1
        if set(now) == set(recorded):
            fidelity["reproduced"] += 1
        else:
            fidelity["missed"].append((ts, label, sid, recorded, now))
        if cand is not None:
            cand["nudge_points"] += 1
            cand["nudge_same"] += answers[0] == answers[1]
            if answers[0] != answers[1]:
                cand["differences"].append((ts, label, sid, describe(*answers), "at the nudge of"))

    # Corrections: a turn runs from one user message to the next; a T3 Code delegate's report in between belongs to it.
    real = [u for u in users if not hook.HANDBACK_RE.match(str(steps[u].get("content", "")))]
    corrections = report["corrections"]
    answered = {}  # a user message that ends a turn -> (where that turn began, whether it edited code, whether it corrects)
    for k, u in enumerate(real[:-1]):
        nxt = real[k + 1]
        edited = code_lines([c for s in steps[u + 1:nxt] if s.get("type") == "PLANNER_RESPONSE" for c in calls(s)], brain) > hook.TRIVIAL_LINES
        text = request(str(steps[nxt].get("content", "")))
        match = correcting.search(text)
        corrections["messages"] += 1
        corrections["correcting"] += bool(match)
        if edited:
            corrections["code_edit_turns"] += 1
            corrections["followed_by_correction"] += bool(match)
        if match and len(corrections["samples"]) < SAMPLES:
            corrections["samples"].append((str(steps[nxt].get("created_at", "")), label, sid,
                                           one_line(text[max(0, match.start() - 40):match.end() + 40])))
        answered[nxt] = (u, edited, bool(match))

    if cand is not None:
        if os.path.getsize(path) > max_mb * 1_000_000:
            cand["sessions_over_limit"] += 1
        else:
            for u, end in bounds:
                answers = asker.ask(lines, end, brain)
                cand["turn_ends"] += 1
                cand["turn_ends_same"] += answers[0] == answers[1]
                if answers[0] != answers[1]:
                    cand["differences"].append((str(steps[u].get("created_at", "")), label, sid, describe(*answers),
                                                "at the end of the turn begun"))
                if end in answered:
                    begun, edited, corrects = answered[end]
                    score(cand["scored"], edited, corrects, any(begun < i < end for i in nudges), answers[1])


SCORE_ROW = ("turns", "corrected", "recorded", "recorded_corrected", "answered", "answered_corrected", "nudged",
             "nudged_corrected")


def score(scored, edited, corrects, recorded, answer):
    """Count one turn a user message answers: whether that message corrects, whether a nudge of the hook is recorded in
    the turn, and whether the candidate, asked at the turn's end, nudges (a candidate's error is no answer)."""
    for row in [scored["all"]] + ([scored["code-edit"]] if edited else []):
        row["turns"] += 1
        row["corrected"] += corrects
        row["recorded"] += recorded
        row["recorded_corrected"] += recorded and corrects
        if "error" in answer:
            continue
        nudged = answer.get("decision") == "continue"
        row["answered"] += 1
        row["answered_corrected"] += corrects
        row["nudged"] += nudged
        row["nudged_corrected"] += nudged and corrects


def collect(transcripts=None, days=None, candidate=None, max_mb=8, corrections=None):
    """Everything the replay counts, for the transcripts under `transcripts` (label -> brain directory glob)."""
    transcripts = doctor.TRANSCRIPTS if transcripts is None else transcripts
    days = doctor.REPORT_DAYS if days is None else days
    correcting, added = correction_pattern(corrections)
    cut = time.time() - days * 86400 if days else None
    after = {kind: {"nudges": 0, "acted": 0, "samples": []} for kind in KINDS}
    after["self-challenge"].update(steps=[], tokens=[], labels={name: 0 for name, _ in LABELS})
    report = {"days": days, "max_mb": max_mb, "sessions_read": 0, "products": {}, "after": after,
              "fidelity": {"points": 0, "reproduced": 0, "missed": []},
              "corrections": {"code_edit_turns": 0, "followed_by_correction": 0, "messages": 0, "correcting": 0, "samples": [],
                              "added_phrases": added},
              "candidate": None if not candidate else {"path": candidate, "nudge_points": 0, "nudge_same": 0, "turn_ends": 0,
                                                       "turn_ends_same": 0, "sessions_over_limit": 0, "differences": [],
                                                       "scored": {name: dict.fromkeys(SCORE_ROW, 0) for name in ("all", "code-edit")},
                                                       "summary": []}}
    with tempfile.TemporaryDirectory() as scratch:
        asker = Asker([hook] + ([load("hardline_replay_candidate", candidate)] if candidate else []), scratch)
        for label, root in transcripts.items():
            report["products"][label] = {"sessions": 0, "turns": 0, "nudges": 0, "kinds": [0] * len(KINDS)}
            for path in sorted(glob.glob(os.path.join(os.path.expanduser(root), "*", ".system_generated", "logs", "transcript_full.jsonl"))):
                try:
                    if cut and os.path.getmtime(path) < cut:
                        continue
                    with open(path, encoding="utf-8", errors="ignore") as f:
                        lines = f.readlines()
                except OSError:
                    continue
                replay_session(report, asker, label, path, lines, max_mb, correcting)
        if candidate:  # a candidate may say what it did itself (evals/judge.py: prompts built, calls made, cost)
            own = getattr(asker.modules[-1], "summary", None)
            report["candidate"]["summary"] = [str(line) for line in own()] if callable(own) else []
    return report


def render(report, samples=False):
    """The report as text; what the sessions themselves say is included only with `samples`."""
    median = lambda xs: f"{statistics.median(xs):,.0f}" if xs else "-"
    share = lambda part, whole: f"{part} of {whole}" + (f" ({100 * part / whole:.1f}%)" if whole else "")
    window = f"active in the last {report['days']} days" if report["days"] else "on disk"
    out = [f"hardline replay of the Antigravity transcripts {window} (read only)"]
    for label, row in report["products"].items():
        found = ", ".join(f"{name} {count}" for name, count in zip(KINDS, row["kinds"]))
        out.append(f"  {label:16s} sessions {row['sessions']:4d}  turns {row['turns']:5d}  nudges {row['nudges']:4d}  ({found})")
    out.append("  counted as the doctor counts, so these rows match its report for the same window")
    after = report["after"]
    out.append("After each nudge, in the rest of its turn:")
    for kind, what in (("verification", "a command was run"), ("review", "a reviewer was dispatched"),
                       ("second-hand", "a file it named was opened")):
        out.append(f"  {kind:15s} {after[kind]['nudges']:4d} nudge(s): {what} afterwards in {after[kind]['acted']}")
    challenge = after["self-challenge"]
    said = ", ".join(f"{name} {count}" for name, count in challenge["labels"].items())
    out.append(f"  {'self-challenge':15s} {challenge['nudges']:4d} nudge(s): model steps afterwards, median {median(challenge['steps'])}; "
               f"output tokens, median {median(challenge['tokens'])}; the last reply says {said}")
    fidelity = report["fidelity"]
    out.append(f"The current hook, asked again just before each recorded nudge, raises the same kinds at "
               f"{fidelity['reproduced']} of {fidelity['points']}")
    for ts, label, sid, recorded, now in fidelity["missed"]:
        out.append(f"  not again: {ts} {label} {sid[:8]}: recorded {', '.join(recorded) or 'nothing'}; now {', '.join(now) or 'nothing'}")
    corrections = report["corrections"]
    added = corrections["added_phrases"]
    listed = "a fixed English phrase list" + (f" plus {added} phrase(s) from --corrections" if added else "")
    out.append(f"User corrections ({listed}; compare only with rates measured by the same list):")
    out.append(f"  code-edit turns whose next user message corrects: {share(corrections['followed_by_correction'], corrections['code_edit_turns'])}")
    out.append(f"  user messages after a session's first that correct: {share(corrections['correcting'], corrections['messages'])}")
    cand = report["candidate"]
    if cand:
        out.append(f"Candidate {cand['path']} against the current hook:")
        out.extend(f"  {line}" for line in cand["summary"])
        out.append(f"  at {cand['nudge_points']} recorded nudges: same {cand['nudge_same']}, different {cand['nudge_points'] - cand['nudge_same']}")
        out.append(f"  at the ends of {cand['turn_ends']} turns in sessions up to {report['max_mb']:g} MB: same {cand['turn_ends_same']}, "
                   f"different {cand['turn_ends'] - cand['turn_ends_same']}; sessions over the limit, not read: {cand['sessions_over_limit']}")
        out.append("  turns a user message answers, in those sessions, and whether that message corrects (the phrase list above):")
        for name, row in cand["scored"].items():
            out.append(f"    {name + ':':10s} turns {row['turns']}, corrected {row['corrected']}; a nudge recorded in "
                       f"{row['recorded']}, {row['recorded_corrected']} of them corrected")
            out.append(f"    {'':10s} the candidate answered {row['answered']} (letting the agent stop counts, judged or not) "
                       f"and nudged at {row['nudged']}, {row['nudged_corrected']} of them corrected: it caught "
                       f"{row['nudged_corrected']} of the {row['answered_corrected']} corrected turns it answered")
        if not cand["scored"]["all"]["corrected"]:
            out.append("    no turn here is followed by a correction the phrase list knows, so these rows cannot score the "
                       "candidate (sessions in another language need --corrections FILE)")
        for ts, label, sid, what, where in cand["differences"]:
            out.append(f"  different {where} {ts}: {label} {sid[:8]}: {what}")
    if samples:
        out.append("Samples (they quote your sessions):")
        for kind in KINDS:
            for ts, label, sid, acted, last in after[kind]["samples"]:
                done = "" if acted is None else ("acted; " if acted else "did not act; ")
                out.append(f"  {kind} {ts} {label} {sid[:8]}: {done}last reply: {last}")
        for ts, label, sid, text in corrections["samples"]:
            out.append(f"  correction {ts} {label} {sid[:8]}: {text}")
    return "\n".join(out)


def main(argv):
    parser = argparse.ArgumentParser(description="Replay your own Antigravity transcripts offline (read only).")
    parser.add_argument("--days", type=int, default=doctor.REPORT_DAYS, help="sessions active in the last N days; 0 reads all")
    parser.add_argument("--candidate", help="another Stop hook to ask beside the current one (a changed discipline_stop.py, "
                                            "or evals/judge.py)")
    parser.add_argument("--max-mb", type=float, default=8, help="with --candidate: ask at turn ends only in sessions up to this size")
    parser.add_argument("--samples", action="store_true", help="also print the excerpts behind the numbers (they quote your sessions)")
    parser.add_argument("--corrections", help="a local file of your own correction phrases, one per line, counted with the "
                                              "English list (for sessions in another language; keep it out of the repo)")
    args = parser.parse_args(argv)
    if args.days < 0:
        parser.error("--days must be 0 or more")
    if args.corrections and hook.under(os.path.realpath(args.corrections), os.path.realpath(ROOT)):
        parser.error("keep the --corrections file outside the repository: it holds your own words")
    for given in (args.candidate, args.corrections):
        if given and not os.path.isfile(given):
            parser.error(f"no such file: {given}")
    report = collect(days=args.days, candidate=args.candidate, max_mb=args.max_mb, corrections=args.corrections)
    if not report["sessions_read"]:
        print("replay: no transcripts with a user turn in the window, under " + ", ".join(doctor.TRANSCRIPTS.values()))
        return 1
    print(render(report, samples=args.samples))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
