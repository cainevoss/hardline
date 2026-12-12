#!/usr/bin/env python3
"""Tests for evals/replay.py.

Transcripts are built by hand in a throwaway directory, in the shape Antigravity writes them and with nudges framed
the way the host records them, so every number the replay prints is known in advance: its counts are checked against
the doctor's own count of the same files, and each outcome against a turn where it is known.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rp = load("hardline_replay", "evals", "replay.py")
dd = load("hardline_doctor_for_replay_tests", "hooks", "discipline_doctor.py")
TAG = "[DISCIPLINE_CHECK]"
START = 1_796_000_000  # an arbitrary moment; only the order of steps matters


def stamp(n):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(START + n))


def user(text):
    return {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE",
            "content": f"<USER_REQUEST>\n{text}\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nlocal time\n</ADDITIONAL_METADATA>"}


def user_with(text, metadata):
    """A user message whose host-added metadata says something of its own."""
    return {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE",
            "content": f"<USER_REQUEST>\n{text}\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\n{metadata}\n</ADDITIONAL_METADATA>"}


def handback(text):
    """A T3 Code delegate's result, delivered as a user message (the shape tests/test_discipline_stop.py uses)."""
    return {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE",
            "content": f"<USER_REQUEST>\nDelegated task node: {text}\n</USER_REQUEST>"}


def agent(content=None, calls=(), tokens=100):
    step = {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "output_tokens": tokens}
    if content:
        step["content"] = content
    if calls:
        step["tool_calls"] = [{"name": name, "args": args} for name, args in calls]
    return step


def result(text="ok"):
    return {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": text}


def nudge(body):
    """The hook's own nudge, as Antigravity records it."""
    return {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "status": "DONE", "content": (
        "The following is a <SYSTEM_MESSAGE> not actually sent by the user. It is provided by the system as important "
        f"information to pay attention to.\n\n<SYSTEM_MESSAGE>\nStop hook blocked termination: {TAG} {body}\n</SYSTEM_MESSAGE>")}


def relayed(body):
    """A subagent's report arriving in the main conversation; it may quote the tag without being a nudge."""
    return {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "status": "DONE", "content": (
        "The following is a <SYSTEM_MESSAGE> not actually sent by the user.\n\n<SYSTEM_MESSAGE>\n[Message] "
        f"timestamp=2026-01-01T00:00:00Z sender=s1 priority=MESSAGE_PRIORITY_HIGH content={body}\n</SYSTEM_MESSAGE>")}


def edit(path, changed=8):
    return ("edit_file", {"Path": path, "Target": "".join(f"old{i}\n" for i in range(changed)),
                          "Replacement": "".join(f"new{i}\n" for i in range(changed))})


def cmd(line="python3 -m pytest -q"):
    return ("run_command", {"CommandLine": line})


def read(path):
    return ("read_file", {"Path": path})


REVIEWER = ("invoke_subagent", {"TypeName": "self", "Role": "Independent Code Reviewer", "Prompt": "check the diff"})
UNVERIFIED = "No verification command was run after your last code edit."
MAJOR = ("(1) Non-test code changes in this turn reached the major threshold (4 files / ~32 lines) without an "
         "independent review. (2) This was major work, so challenge it once before you finish.")


class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # edited files are only named in the transcript; outside /tmp, where a replay without workspace paths sees scratch
        self.repo = "/nonexistent/hardline-replay-fixture/repo"
        self.transcripts = {"Antigravity CLI": os.path.join(self.tmp, "cli"), "Antigravity app": os.path.join(self.tmp, "app"),
                            "T3 Code": os.path.join(self.tmp, "t3", "*", "brain")}
        p = self.p
        self.session("cli", "s1", [
            # 1: fixed, nudged, then verified
            user("fix a.py"), agent(calls=[edit(p("a.py"))]), result(), agent("Fixed."),
            nudge(UNVERIFIED), agent(calls=[cmd()]), result("Command exited with code 0."), agent("Verified: 3 passed."),
            # 2: fixed, nudged, not verified
            user("fix b.py, do not run anything"), agent(calls=[edit(p("b.py"))]), result(), agent("Fixed."),
            nudge(UNVERIFIED), agent("Incomplete: not verified, you asked me not to run anything."),
            # 3: the user corrects turn 2
            user("I told you not to touch b.py yet."), agent("Sorry, I will leave b.py alone."),
            # 4: a major change, then a reviewer; a subagent's report quotes the tag in between
            user("refactor"), agent(calls=[edit(p(n)) for n in ("c.py", "d.py", "e.py", "f.py")]), result(),
            agent(calls=[cmd()]), result("Command exited with code 0."), agent("Refactored."),
            nudge(MAJOR), agent(calls=[REVIEWER], tokens=400), result("dispatched"),
            relayed(f"the hook printed {TAG} {UNVERIFIED}"),
            agent("Reviewed. Inputs besides the tuned one: Not applicable. Status: Incomplete.", tokens=600),
        ])
        # a subagent's own transcript has no user turn: the hook and the doctor leave it alone
        self.session("cli", "sub", [agent("working"), nudge(UNVERIFIED)])
        # a session that was last touched long ago
        self.session("app", "old", [user("fix g.py"), agent(calls=[edit(p("g.py"))]), nudge(UNVERIFIED), agent("Done.")],
                     age_days=60)

    def p(self, name):
        return os.path.join(self.repo, name)

    def session(self, product, sid, steps, age_days=0):
        path = os.path.join(self.tmp, product, sid, ".system_generated", "logs", "transcript_full.jsonl")
        os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8") as f:
            for i, step in enumerate(steps):
                f.write(json.dumps(dict(step, step_index=i, created_at=stamp(i)), ensure_ascii=False) + "\n")
        os.utime(path, (time.time() - age_days * 86400,) * 2)
        return path

    def collect(self, **kw):
        return rp.collect(self.transcripts, **kw)

    def test_counts_match_the_doctors_count_of_the_same_files(self):
        report = self.collect(days=14)
        with mock.patch.multiple(dd, TRANSCRIPTS=self.transcripts, REPORT_DAYS=14):
            doctor_rows = {label: list(rest) for label, *rest in dd.nudge_report()}
        self.assertEqual({label: [r["sessions"], r["turns"], r["nudges"], r["kinds"]] for label, r in report["products"].items()},
                         doctor_rows)
        # the relayed report is not a nudge, the subagent's transcript is skipped, the old session is outside the window
        self.assertEqual(doctor_rows["Antigravity CLI"], [1, 4, 3, [2, 1, 0, 1]])
        self.assertEqual(doctor_rows["Antigravity app"], [0, 0, 0, [0, 0, 0, 0]])
        everything = self.collect(days=0)
        self.assertEqual(everything["products"]["Antigravity app"]["nudges"], 1)

    def test_what_followed_each_nudge_in_its_turn(self):
        after = self.collect(days=14)["after"]
        self.assertEqual((after["verification"]["nudges"], after["verification"]["acted"]), (2, 1))
        self.assertEqual((after["review"]["nudges"], after["review"]["acted"]), (1, 1))
        self.assertEqual(after["second-hand"]["nudges"], 0)
        challenge = after["self-challenge"]
        self.assertEqual((challenge["nudges"], challenge["steps"], challenge["tokens"]), (1, [2], [1000]))
        self.assertEqual(challenge["labels"], {"Incomplete": 1, "not verified": 0, "Not applicable": 1})

    def test_a_file_named_in_a_second_hand_nudge_has_to_be_opened(self):
        second_hand = ("Your plan or report cites line-level evidence in 2 file(s) you have not opened yourself this "
                       "session (quota.py, caller.ts), in a turn that used a subagent.")
        self.session("cli", "s2", [user("audit"), agent("Plan ready."), nudge(second_hand),
                                   agent(calls=[read(self.p("src/quota.py"))]), result(), agent("Checked quota.py:12.")])
        self.session("cli", "s3", [user("audit"), agent("Plan ready."), nudge(second_hand),
                                   agent(calls=[read(self.p("other.py"))]), result(), agent("Done.")])
        after = self.collect(days=14)["after"]["second-hand"]
        self.assertEqual((after["nudges"], after["acted"]), (2, 1))

    def test_the_current_hook_is_asked_again_just_before_each_recorded_nudge(self):
        fidelity = self.collect(days=14)["fidelity"]
        self.assertEqual((fidelity["points"], fidelity["reproduced"], fidelity["missed"]), (3, 3, []))
        # a nudge the current hook would not raise there (nothing was edited) is listed, not counted as reproduced
        self.session("cli", "s4", [user("explain a.py"), agent("It parses."), nudge(UNVERIFIED), agent("Nothing to verify.")])
        fidelity = self.collect(days=14)["fidelity"]
        self.assertEqual((fidelity["points"], fidelity["reproduced"]), (4, 3))
        [(_, label, sid, recorded, now)] = fidelity["missed"]
        self.assertEqual((label, sid, recorded, now), ("Antigravity CLI", "s4", ["verification"], []))

    def test_corrections_are_counted_after_code_edit_turns(self):
        corrections = self.collect(days=14)["corrections"]
        # turn 1 is followed by a new request, turn 2 by a correction; turn 4 has no reply yet
        self.assertEqual((corrections["code_edit_turns"], corrections["followed_by_correction"]), (2, 1))
        # messages after the first one of each session: turns 2, 3 and 4, of which turn 3 corrects
        self.assertEqual((corrections["messages"], corrections["correcting"]), (3, 1))
        # a client's instructions wrapped around the request are not the user's words
        self.session("cli", "s5", [user("fix h.py"), agent(calls=[edit(self.p("h.py"))]), agent("Fixed."),
                                   user("<t3_code_instructions>\nDo not ask again; I said what I need.\n"
                                        "</t3_code_instructions>\nnow h2.py"), agent("ok")])
        corrections = self.collect(days=14)["corrections"]
        self.assertEqual((corrections["code_edit_turns"], corrections["followed_by_correction"]), (3, 1))

    def test_instructions_wrappers_small_edits_and_scratch_are_not_corrections_of_code(self):
        p = self.p
        # a rule given up front is not a correction, whatever it forbids
        self.session("cli", "prevent", [user("fix q.py"), agent(calls=[edit(p("q.py"))]), agent("Fixed."),
                                        user("Before you start: keep the public API as it is, and run the tests again "
                                             "after each change."), agent("ok")])
        # what the host adds around a message is not the user's words
        self.session("cli", "meta", [user("fix r.py"), agent(calls=[edit(p("r.py"))]), agent("Fixed."),
                                     user_with("now s.py", "I told you the timezone is UTC+8"), agent("ok")])
        # a delegate's report is not the next user message: the one after it is
        self.session("cli", "handback", [user("fix k.py"), agent(calls=[edit(p("k.py"))]), agent("Delegating a review."),
                                         handback("review finished, two issues fixed"), agent("Applied."),
                                         user("I said not to touch k.py"), agent("Reverted.")])
        # an edit of three lines or fewer, or a scratch file under /tmp, is not a code-edit turn (as in the hook)
        self.session("cli", "small", [user("tweak n.py"), agent(calls=[edit(p("n.py"), changed=2)]), agent("Done."),
                                      user("I said not to change n.py"), agent("ok")])
        self.session("cli", "scratch", [user("try it out"), agent(calls=[edit("/tmp/hl-replay-scratch/x.py")]), agent("Done."),
                                        user("I said not to try it here"), agent("ok")])
        corrections = self.collect(days=14)["corrections"]
        # on top of the shared session's 2 / 1 / 3 / 1: code-edit turns q, r, k; one correction after k;
        # messages q, r, k's user reply, n, x (not the delegate's report); corrections k, n, x
        self.assertEqual((corrections["code_edit_turns"], corrections["followed_by_correction"],
                          corrections["messages"], corrections["correcting"]), (5, 2, 8, 4))

    def test_a_local_phrase_file_adds_corrections_in_another_language(self):
        # a phrase off the English list (standing in for another language) counts once a local file adds it, literally
        # and ignoring case (the message spells it with capitals, the file does not)
        self.session("cli", "other", [user("fix t.py"), agent(calls=[edit(self.p("t.py"))]), agent("Fixed."),
                                      user("X\u00e9\u2014Y: leave t.py alone"), agent("ok")])
        phrases = os.path.join(self.tmp, "phrases.txt")
        with open(phrases, "w", encoding="utf-8") as f:
            f.write("# my own phrases\n\nx\u00e9\u2014y\n(not a regex\n")
        plain = self.collect(days=14)["corrections"]
        self.assertEqual((plain["code_edit_turns"], plain["followed_by_correction"], plain["added_phrases"]), (3, 1, 0))
        added = self.collect(days=14, corrections=phrases)
        corrections = added["corrections"]
        self.assertEqual((corrections["code_edit_turns"], corrections["followed_by_correction"], corrections["added_phrases"]),
                         (3, 2, 2))
        text = rp.render(added)
        self.assertIn("a fixed English phrase list plus 2 phrase(s) from --corrections", text)
        self.assertNotIn("x\u00e9\u2014y", text)  # the phrases themselves are not printed
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            rp.main(["--corrections", os.path.join(self.tmp, "missing.txt")])
        # a phrase file inside the repository is refused: it holds someone's own words
        errors = io.StringIO()
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(errors):
            rp.main(["--corrections", os.path.join(ROOT, "evals", "phrases-kept-here.txt")])
        self.assertIn("outside the repository", errors.getvalue())
        # a byte order mark at the start of the file is not part of the first phrase
        with open(phrases, "w", encoding="utf-8-sig") as f:
            f.write("x" + chr(0xE9) + chr(0x2014) + "y\n")
        self.assertEqual(self.collect(days=14, corrections=phrases)["corrections"]["followed_by_correction"], 2)

    def test_fidelity_compares_the_kinds_not_only_whether_it_nudges(self):
        both = UNVERIFIED + " (2) This was major work, so challenge it once before you finish."
        self.session("cli", "s6", [user("fix m.py"), agent(calls=[edit(self.p("m.py"))]), agent("Fixed."), nudge(both),
                                   agent("Verified.")])
        fidelity = self.collect(days=14)["fidelity"]
        self.assertEqual((fidelity["points"], fidelity["reproduced"]), (4, 3))
        [(_, _, sid, recorded, now)] = fidelity["missed"]
        self.assertEqual((sid, recorded, now), ("s6", ["verification", "self-challenge"], ["verification"]))

    def test_a_candidate_is_told_apart_where_only_one_hook_speaks(self):
        # a candidate that speaks wherever the current hook stays silent differs only at the end of turn 3,
        # the one turn without a recorded nudge; it is read from a file whose name does not end in .py
        always = self.candidate("    if not findings:\n        return {}", "    if not findings:\n        findings.append('always')",
                                name="candidate_without_suffix")
        report = self.collect(days=14, candidate=always)["candidate"]
        self.assertEqual((report["nudge_points"], report["nudge_same"], report["turn_ends"], report["turn_ends_same"]), (3, 3, 4, 3))
        [(_, _, sid, what, where)] = report["differences"]
        self.assertEqual((sid, what, where), ("s1", "only the candidate nudges", "at the end of the turn begun"))
        # a candidate without Check 1 is silent at the two nudges where only Check 1 spoke
        no_check_1 = self.candidate('    if sum(size.values()) > TRIVIAL_LINES and not any(c > last_edit for c in turn["cmds"]):',
                                    "    if False:")
        report = self.collect(days=14, candidate=no_check_1)["candidate"]
        self.assertEqual([(d[3], d[4]) for d in report["differences"]], [("only the current hook nudges", "at the nudge of")] * 2)

    def test_an_error_in_the_current_hook_is_shown_at_the_nudge_it_could_not_check(self):
        with mock.patch.object(rp.hook, "evaluate", side_effect=KeyError("quoting the transcript")):
            fidelity = self.collect(days=14)["fidelity"]
        self.assertEqual((fidelity["points"], fidelity["reproduced"]), (3, 0))
        self.assertEqual({tuple(now) for *_, now in fidelity["missed"]}, {("error KeyError",)})

    def test_a_turn_end_is_asked_with_the_turns_last_reply_in_it(self):
        self.session("cli", "s11", [user("what does a.py do?"), agent(calls=[read(self.p("a.py"))]), result(),
                                    agent("It parses. FINAL-MARK")])
        marked = self.candidate("    if not findings:\n        return {}",
                                "    if 'FINAL-MARK' in turn['reply']:\n        findings.append('final')\n    if not findings:\n        return {}")
        differences = self.collect(days=14, candidate=marked)["candidate"]["differences"]
        self.assertEqual([(d[2], d[3]) for d in differences], [("s11", "only the candidate nudges")])

    def test_a_broken_candidate_is_reported_by_its_error_type_only(self):
        broken = self.candidate("def evaluate(d):\n", "def evaluate(d):\n    raise ValueError('quoting the transcript: fix a.py')\n")
        report = self.collect(days=14, candidate=broken)
        self.assertEqual({d[3] for d in report["candidate"]["differences"]}, {"error: ValueError"})
        self.assertNotIn("fix a.py", rp.render(report))

    def candidate(self, old, new, name="candidate_stop.py"):
        with open(os.path.join(ROOT, "hooks", "discipline_stop.py"), encoding="utf-8") as f:
            source = f.read()
        self.assertIn(old, source)
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(source.replace(old, new))
        return path

    def test_a_candidate_hook_is_compared_at_nudges_and_at_turn_ends(self):
        same = self.collect(days=14, candidate=self.candidate("No verification command", "No verification command"))["candidate"]
        self.assertEqual((same["nudge_points"], same["nudge_same"], same["turn_ends"], same["turn_ends_same"], same["differences"]),
                         (3, 3, 4, 4, []))
        reworded = self.collect(days=14, candidate=self.candidate("No verification command", "Nothing was run"))["candidate"]
        # only the two places where Check 1 speaks are different; at a turn's end its nudge is already there
        self.assertEqual((reworded["nudge_points"], reworded["nudge_same"], reworded["turn_ends"], reworded["turn_ends_same"]),
                         (3, 1, 4, 4))
        self.assertEqual([d[3] for d in reworded["differences"]], ["both nudge, different text"] * 2)
        skipped = self.collect(days=14, candidate=self.candidate("No verification command", "Nothing was run"), max_mb=0)["candidate"]
        self.assertEqual((skipped["turn_ends"], skipped["sessions_over_limit"]), (0, 1))

    def write_candidate(self, name, source):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(source)
        return path

    def test_a_candidate_is_scored_against_the_message_that_answers_each_turn(self):
        # a candidate that nudges where the transcript it is given ends with a step that says "Incomplete"
        incomplete = self.write_candidate("incomplete_candidate.py", (
            "import json\n\n\ndef evaluate(d):\n    with open(d['transcriptPath'], encoding='utf-8') as f:\n"
            "        last = [json.loads(line) for line in f][-1]\n"
            "    return {'decision': 'continue', 'reason': 'x'} if 'Incomplete' in str(last.get('content', '')) else {}\n"))
        # a turn split by a delegate's report is one turn: its nudge before the report counts, and it is scored once
        self.session("cli", "hb", [user("fix k.py"), agent(calls=[edit(self.p("k.py"))]), result(), agent("Delegating."),
                                   nudge(UNVERIFIED), handback("review finished"), agent("Applied. Incomplete: not run."),
                                   user("I said not to touch k.py"), agent("Reverted.")])
        scored = self.collect(days=14, candidate=incomplete)["candidate"]["scored"]
        # s1: turns 1 to 3 are answered by a user message, turn 2 by a correction; nudges are recorded in turns 1 and 2;
        # turns 1 and 2 edited code; the candidate nudges at the end of turn 2. hb: one edited turn, nudged, corrected.
        self.assertEqual(scored["all"], dict(turns=4, corrected=2, recorded=3, recorded_corrected=2, answered=4,
                                             answered_corrected=2, nudged=2, nudged_corrected=2))
        self.assertEqual(scored["code-edit"], dict(turns=3, corrected=2, recorded=3, recorded_corrected=2, answered=3,
                                                   answered_corrected=2, nudged=2, nudged_corrected=2))
        # a candidate's error is no answer; a session over the size limit is not scored
        broken = self.candidate("def evaluate(d):\n", "def evaluate(d):\n    raise ValueError('x')\n")
        row = self.collect(days=14, candidate=broken)["candidate"]["scored"]["all"]
        self.assertEqual((row["turns"], row["corrected"], row["answered"], row["nudged"]), (4, 2, 0, 0))
        none_read = self.collect(days=14, candidate=incomplete, max_mb=0)
        self.assertEqual(none_read["candidate"]["scored"]["all"]["turns"], 0)
        # with no corrected turn to score against, the table says so instead of reading as a perfect or a useless judge
        self.assertIn("so these rows cannot score the candidate (sessions in another language need --corrections FILE)",
                      rp.render(none_read))

    def test_a_candidates_own_summary_is_printed_first(self):
        summarizing = self.write_candidate("summarizing_candidate.py", (
            "def evaluate(d):\n    return {}\n\n\ndef summary():\n    return ['SUMMARY-LINE 1', 'SUMMARY-LINE 2']\n"))
        report = self.collect(days=14, candidate=summarizing)
        self.assertEqual(report["candidate"]["summary"], ["SUMMARY-LINE 1", "SUMMARY-LINE 2"])
        text = rp.render(report)
        self.assertIn(f"Candidate {summarizing} against the current hook:\n  SUMMARY-LINE 1\n  SUMMARY-LINE 2\n  at 3 recorded "
                      "nudges", text)
        self.assertIn("all:       turns 3, corrected 1; a nudge recorded in 2, 1 of them corrected\n", text)
        self.assertIn("the candidate answered 3 (letting the agent stop counts, judged or not) and nudged at 0, 0 of them "
                      "corrected: it caught 0 of the 1 corrected turns it answered", text)
        self.assertNotIn("cannot score the candidate", text)
        # a candidate without one prints nothing of its own
        plain = self.collect(days=14, candidate=self.candidate("No verification command", "No verification command"))
        self.assertEqual(plain["candidate"]["summary"], [])

    def test_what_is_printed_from_the_sessions_themselves_needs_samples(self):
        report = self.collect(days=14)
        plain, detailed = rp.render(report), rp.render(report, samples=True)
        for private in ("touch b.py", "fix a.py", "refactor"):
            self.assertNotIn(private, plain)
        self.assertIn("touch b.py", detailed)
        self.assertIn("Antigravity CLI  sessions    1  turns     4  nudges    3", plain)

    def test_script_entry_point(self):
        home = os.path.join(self.tmp, "home")
        brain = os.path.join(home, ".gemini", "antigravity-cli", "brain")
        shutil.copytree(os.path.join(self.tmp, "cli"), brain)
        run = subprocess.run([sys.executable, os.path.join(ROOT, "evals", "replay.py"), "--days", "0"], capture_output=True,
                             text=True, env=dict(os.environ, HOME=home), timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Antigravity CLI  sessions    1  turns     4  nudges    3", run.stdout)
        self.assertIn("verification", run.stdout)
        empty = subprocess.run([sys.executable, os.path.join(ROOT, "evals", "replay.py")], capture_output=True, text=True,
                               env=dict(os.environ, HOME=os.path.join(self.tmp, "nobody")), timeout=60)
        self.assertEqual(empty.returncode, 1)
        self.assertIn("no transcripts", empty.stdout)


if __name__ == "__main__":
    unittest.main()
