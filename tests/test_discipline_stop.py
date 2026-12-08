#!/usr/bin/env python3
"""Unit tests for hooks/discipline_stop.py.

Transcripts and payloads use the shapes Antigravity really writes: tool calls carry
`args`, edits are `edit_file` {Path, Target, Replacement} / {Path, Edits} or
`write_file` {Path, Content}, and a nudge comes back as a SYSTEM_MESSAGE step.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

MOD_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "hooks",
    "discipline_stop.py",
)
spec = importlib.util.spec_from_file_location("discipline_stop", MOD_PATH)
ds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ds)


def user(text):
    return {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE",
            "content": f"<USER_REQUEST>\n{text}\n</USER_REQUEST>"}


def agent(content=None, calls=()):
    step = {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE"}
    if content:
        step["content"] = content
    if calls:
        step["tool_calls"] = [{"name": n, "args": a} for n, a in calls]
    return step


def tool_result():
    return {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": "ok"}


def nudge():
    return {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "status": "DONE", "content": (
        "The following is a <SYSTEM_MESSAGE> not actually sent by the user.\n\n<SYSTEM_MESSAGE>\n"
        "Stop hook blocked termination: [DISCIPLINE_CHECK] No verification command was run...\n</SYSTEM_MESSAGE>")}


def body(n, tag="x"):
    return "".join(f"{tag}{i} = {i}\n" for i in range(n))


def edit(path, changed=8, context=0):
    """edit_file replacing `changed` lines, wrapped in `context` identical lines on each side."""
    ctx = body(context, "ctx")
    return ("edit_file", {"Path": path, "Target": ctx + body(changed, "old") + ctx,
                          "Replacement": ctx + body(changed, "new") + ctx})


def write(path, n):
    return ("write_file", {"Path": path, "Content": body(n), "Overwrite": True})


def cmd(line="python3 -m pytest -q"):
    return ("run_command", {"CommandLine": line, "WaitMsBeforeAsync": 5000, "toolSummary": "run"})


def subagent(role, type_name="self"):
    return ("invoke_subagent", {"Prompt": "inspect the diff", "Role": role, "TypeName": type_name})


def read(path):
    return ("read_file", {"Path": path})


def report(text):
    """A subagent's report arriving in the main conversation, in the relayed shape the hook tells apart from its nudge."""
    return {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "status": "DONE", "content": (
        "The following is a <SYSTEM_MESSAGE> not actually sent by the user.\n\n<SYSTEM_MESSAGE>\n"
        "[Message] timestamp=2026-01-01T00:00:00Z sender=00000000-0000-4000-8000-000000000001 "
        f"priority=MESSAGE_PRIORITY_HIGH content={text}\n</SYSTEM_MESSAGE>")}


def output(text):
    return {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": text}


CHALLENGE = "challenge it once before you finish"


class DisciplineStopTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        self.art = os.path.join(self.tmp, "brain", "c1")
        os.makedirs(self.repo)
        os.makedirs(self.art)
        # Never read the developer's real kill switch.
        self.addCleanup(setattr, ds, "OFF_FILE", ds.OFF_FILE)
        ds.OFF_FILE = os.path.join(self.tmp, "DISCIPLINE_HOOK_OFF")

    def p(self, name):
        return os.path.join(self.repo, name)

    def payload(self, steps, **kw):
        tp = os.path.join(self.tmp, f"transcript_{len(os.listdir(self.tmp))}.jsonl")
        with open(tp, "w") as f:
            for i, s in enumerate(steps):
                f.write(json.dumps(dict(s, step_index=i), ensure_ascii=False) + "\n")
        d = {  # same keys as a Stop payload captured from the Antigravity CLI
            "artifactDirectoryPath": self.art, "continuationActive": False, "conversationId": "c1",
            "cwd": self.repo, "error": "", "executionNum": 0, "fullyIdle": True, "hookEventName": "Stop",
            "lastUserInput": "x", "modelName": "m", "rootConversationId": "c1",
            "terminationReason": "NO_TOOL_CALL", "transcriptPath": tp, "workspacePaths": [self.repo],
        }
        d.update(kw)
        return d

    def run_hook(self, steps, **kw):
        return ds.evaluate(self.payload(steps, **kw))

    def assertNudged(self, result, *needles):
        self.assertEqual(result.get("decision"), "continue", result)
        self.assertIn("[DISCIPLINE_CHECK]", result["reason"])
        for n in needles:
            self.assertIn(n, result["reason"])

    def assertOnlyChallenged(self, result):
        """Major work that passed every check still gets the self-challenge, and nothing else."""
        self.assertNudged(result, CHALLENGE)
        for other in ("No verification command", "major threshold", "not opened yourself", "(1)"):
            self.assertNotIn(other, result["reason"])

    # ---- verification after the last edit ----

    def test_unverified_edit_is_nudged(self):
        r = self.run_hook([user("update a.py"), agent(calls=[edit(self.p("a.py"))]), tool_result(), agent("Updated a.py.")])
        self.assertNudged(r, "No verification command")
        self.assertNotIn("major threshold", r["reason"])

    def test_verified_edit_passes(self):
        steps = [user("update a.py"), agent(calls=[edit(self.p("a.py"))]), agent(calls=[cmd()]), agent("Updated and verified.")]
        self.assertEqual(self.run_hook(steps), {})

    def test_edit_after_the_last_command_is_nudged(self):
        steps = [user("fix"), agent(calls=[edit(self.p("a.py"))]), agent(calls=[cmd()]),
                 agent(calls=[edit(self.p("a.py"))]), agent("Fixed.")]
        self.assertNudged(self.run_hook(steps), "No verification command")

    def test_order_inside_one_step_matters(self):
        after = [user("fix"), agent(calls=[edit(self.p("a.py")), cmd()]), agent("Done.")]
        before = [user("fix"), agent(calls=[cmd(), edit(self.p("a.py"))]), agent("Done.")]
        self.assertEqual(self.run_hook(after), {})
        self.assertNudged(self.run_hook(before), "No verification command")

    def test_trivial_edit_passes_without_ceremony(self):
        steps = [user("typo"), agent(calls=[edit(self.p("a.py"), changed=3)]), agent("Fixed the typo.")]
        self.assertEqual(self.run_hook(steps), {})
        steps = [user("small"), agent(calls=[edit(self.p("a.py"), changed=4)]), agent("Changed.")]
        self.assertNudged(self.run_hook(steps), "No verification command")

    def test_edited_tests_must_be_run_too(self):
        steps = [user("make tests pass"), agent(calls=[edit(self.p("tests/test_a.py"))]), agent("All tests pass now.")]
        self.assertNudged(self.run_hook(steps), "No verification command")

    def test_dependency_manifest_is_code_not_a_doc(self):
        for name in ("requirements.txt", "requirements/dev.txt", "dev-requirements.txt", "CMakeLists.txt"):
            steps = [user("add deps"), agent(calls=[edit(self.p(name))]), agent("Added.")]
            self.assertNudged(self.run_hook(steps), "No verification command")
        steps = [user("notes"), agent(calls=[edit(self.p("notes.txt"))]), agent("Noted.")]
        self.assertEqual(self.run_hook(steps), {})

    # ---- major change without independent review ----

    def test_major_edit_without_review_is_nudged(self):
        four = [edit(self.p(n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        r = self.run_hook([user("refactor"), agent(calls=four), agent(calls=[cmd()]), agent("Done.")])
        self.assertNudged(r, "major threshold (4 files / ~32 lines)")
        self.assertNotIn("No verification command", r["reason"])
        self.assertEqual(self.run_hook([user("refactor"), agent(calls=four[:3]), agent(calls=[cmd()]), agent("Done.")]), {})

    def test_size_is_net_per_file_within_the_turn(self):
        def turn(*calls):
            return [user("work"), agent(calls=list(calls)), agent(calls=[cmd()]), agent("Done.")]
        # rewriting the same file replaces its earlier count instead of adding to it
        self.assertEqual(self.run_hook(turn(write(self.p("a.py"), 120), write(self.p("a.py"), 120), write(self.p("a.py"), 120))), {})
        self.assertNudged(self.run_hook(turn(write(self.p("a.py"), 299), edit(self.p("a.py"), changed=2))), "(1 files / ~301 lines)")
        # two changed lines far apart inside one big replaced block are two lines, not the block
        block = body(350).splitlines()
        target = "\n".join(block)
        block[0], block[349] = "first = 1", "last = 1"
        far_apart = ("edit_file", {"Path": self.p("a.py"), "Target": target, "Replacement": "\n".join(block)})
        self.assertEqual(self.run_hook(turn(far_apart)), {})
        # an appending write adds to what the turn already wrote instead of replacing it
        append = ("write_file", {"Path": self.p("a.py"), "Content": body(2), "Append": True})
        self.assertNudged(self.run_hook(turn(write(self.p("a.py"), 299), append)), "(1 files / ~301 lines)")
        # empty files are not a change of any size
        self.assertEqual(self.run_hook(turn(*[write(self.p(f"pkg{i}/__init__.py"), 0) for i in range(4)])), {})

    def test_size_counts_changed_lines_not_file_or_context_size(self):
        small = [user("fix"), agent(calls=[edit(self.p("big.py"), changed=1, context=300)]), agent(calls=[cmd()]), agent("Fixed.")]
        self.assertEqual(self.run_hook(small), {})
        new_file = [user("add"), agent(calls=[write(self.p("new.py"), 301)]), agent(calls=[cmd()]), agent("Added.")]
        self.assertNudged(self.run_hook(new_file), "major threshold (1 files / ~301 lines)")
        at_limit = [user("add"), agent(calls=[write(self.p("new.py"), 300)]), agent(calls=[cmd()]), agent("Added.")]
        self.assertEqual(self.run_hook(at_limit), {})

    def test_multi_edit_call_sums_its_chunks(self):
        chunks = [{"Target": body(200, "old"), "Replacement": body(200, "new")},
                  {"Target": body(101, "o"), "Replacement": body(101, "n")}]
        steps = [user("rewrite"), agent(calls=[("edit_file", {"Path": self.p("a.py"), "Edits": chunks})]),
                 agent(calls=[cmd()]), agent("Rewrote.")]
        self.assertNudged(self.run_hook(steps), "major threshold (1 files / ~301 lines)")

    def test_reviewer_dispatched_after_edits_satisfies_review(self):
        four = [edit(self.p(n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        steps = [user("refactor"), agent(calls=four), agent(calls=[cmd()]),
                 agent(calls=[subagent("Independent Code Reviewer", "research")]), agent("Done.")]
        self.assertOnlyChallenged(self.run_hook(steps))

    def test_only_a_reviewer_after_the_edits_counts(self):
        four = [edit(self.p(n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        other_role = [user("refactor"), agent(calls=four), agent(calls=[subagent("Art Plate 01 CRT Console", "image-generator")]),
                      agent(calls=[cmd()]), agent("Done.")]
        too_early = [user("refactor"), agent(calls=[subagent("Independent Code Reviewer")]), agent(calls=four),
                     agent(calls=[cmd()]), agent("Done.")]
        self.assertNudged(self.run_hook(other_role), "major threshold")
        self.assertNudged(self.run_hook(too_early), "major threshold")
        # review counts once the edits have begun; fixing its findings afterwards does not void it
        mid = [user("refactor"), agent(calls=four[:1]), agent(calls=[subagent("Independent Code Reviewer")]),
               agent(calls=four[1:]), agent(calls=[cmd()]), agent("Done.")]
        self.assertOnlyChallenged(self.run_hook(mid))

    def test_reviewer_is_recognised_by_type_or_role_name(self):
        four = [edit(self.p(n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        def reviewed_by(role, type_name):
            return self.run_hook([user("refactor"), agent(calls=four), agent(calls=[cmd()]),
                                  agent(calls=[subagent(role, type_name)]), agent("Done.")])
        self.assertOnlyChallenged(reviewed_by("Checks the diff", "independent-reviewer"))
        self.assertOnlyChallenged(reviewed_by("Code Review", "self"))
        self.assertOnlyChallenged(reviewed_by("Peer Reviewer", "self"))
        self.assertNudged(reviewed_by("UI Preview Builder", "previewer"), "major threshold")

    def test_t3_code_review_delegation_counts_as_review(self):
        four = [edit(self.p(n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        def delegated(role, title):
            call = ("mcp_t3-code_delegate_task", {"role": role, "title": title, "task": "inspect the diff", "mode": "async",
                                                 "target": {"driverKind": "antigravity"}, "toolSummary": "delegate"})
            return self.run_hook([user("refactor"), agent(calls=four), agent(calls=[cmd()]), agent(calls=[call]), agent("Done.")])
        self.assertOnlyChallenged(delegated("review", "Independent review of the refactor"))
        # the role decides, not the title: implementing review feedback is not a review
        self.assertNudged(delegated("implementation", "Apply code review feedback"), "major threshold")
        self.assertNudged(delegated("research", "Survey call sites"), "major threshold")

    def test_test_files_do_not_count_toward_major(self):
        tests = [edit(self.p(f"tests/test_{n}.py")) for n in "abcd"]
        self.assertEqual(self.run_hook([user("tests"), agent(calls=tests), agent(calls=[cmd()]), agent("Done.")]), {})
        # ...but a source file whose name merely contains "test_" is not a test
        steps = [user("update"), agent(calls=[write(self.p("latest_results.py"), 301)]), agent(calls=[cmd()]), agent("Done.")]
        self.assertNudged(self.run_hook(steps), "major threshold")
        # ...and neither is block.json, although package-lock.json stays out of the size
        blocks = [write(self.p(f"blocks/b{i}/block.json"), 100) for i in range(4)]
        self.assertNudged(self.run_hook([user("blocks"), agent(calls=blocks), agent(calls=[cmd()]), agent("Done.")]), "major threshold (4 files")
        lock = [write(self.p("package-lock.json"), 5000)]
        self.assertEqual(self.run_hook([user("deps"), agent(calls=lock), agent(calls=[cmd()]), agent("Done.")]), {})

    def test_test_paths_are_judged_relative_to_the_workspace(self):
        ws = os.path.join(self.tmp, "tests", "proj")  # the workspace merely lives under a directory called tests/
        os.makedirs(ws)
        four = [edit(os.path.join(ws, n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        steps = [user("refactor"), agent(calls=four), agent(calls=[cmd()]), agent("Done.")]
        self.assertNudged(self.run_hook(steps, cwd=ws, workspacePaths=[ws]), "major threshold (4 files")

    def test_all_findings_are_reported_in_one_nudge(self):
        four = [edit(self.p(n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        r = self.run_hook([user("refactor"), agent(calls=four), agent("Refactored.")])
        self.assertNudged(r, "(1) No verification command", "(2) Non-test code changes", "major threshold",
                          "(3) This was major work, so " + CHALLENGE)

    # ---- evidence taken from a subagent's report without opening the file ----

    def audit(self, *middle, plan="Item 2: `quota.py:12` already caps retries; pass the cap at `src/caller.py:10`.",
              final="The plan is ready for your review.", lead=None):
        """A plan-only turn: research subagent dispatched, its report received, a plan written as an artifact."""
        steps = [lead or user("audit the orders code, change nothing"),
                 agent(calls=[subagent("Orders Auditor", "research")]), tool_result(),
                 report("`src/orders/quota.py:12` sets retries to 5."),
                 agent(calls=[read(self.p("src/caller.py"))]), tool_result(),
                 *middle,
                 agent(calls=[("write_file", {"Path": os.path.join(self.art, "plan.md"), "Content": plan})]), tool_result(),
                 agent(final)]
        return self.run_hook(steps)

    def test_citing_lines_only_a_subagent_read_is_nudged(self):
        r = self.audit()
        self.assertNudged(r, "1 file(s) you have not opened yourself this session (quota.py)", "subagent's report",
                          "mark it `not verified`")
        for absent in ("caller.py,", "No verification command", "major threshold"):
            self.assertNotIn(absent, r["reason"])
        # the same citation in the chat reply rather than in a written plan
        self.assertNudged(self.audit(plan="See the reply.", final="Fix `quota.py:12`."), "(quota.py)")

    def test_first_hand_contact_with_the_file_satisfies_it(self):
        target = self.p("src/orders/quota.py")
        self.assertEqual(self.audit(agent(calls=[read(target)]), tool_result()), {})
        self.assertEqual(self.audit(agent(calls=[edit(target)]), tool_result(), agent(calls=[cmd()]), tool_result()), {})
        self.assertEqual(self.audit(agent(calls=[cmd("sed -n 1,60p src/orders/quota.py")]), tool_result()), {})
        grep_hit = [agent(calls=[cmd("rg -n retries src")]), output("src/orders/quota.py:12:    \"retries\": 5,")]
        self.assertEqual(self.audit(*grep_hit), {})
        traceback = [agent(calls=[cmd("python3 run.py")]), output('  File "/repo/src/orders/quota.py", line 12, in allow')]
        self.assertEqual(self.audit(*traceback), {})
        # a bare listing of the name is not a look at its lines, and neither is another tool's result
        listing = [agent(calls=[cmd("git status --short")]), output(" M src/orders/quota.py\n M src/caller.py")]
        self.assertNudged(self.audit(*listing), "(quota.py)")
        other_tool = [agent(calls=[read(self.p("docs/handover.md"))]), output("see src/orders/quota.py:12")]
        self.assertNudged(self.audit(*other_tool), "(quota.py)")
        # results are matched to their calls in order, so only the command's own output is first-hand
        two = agent(calls=[read(self.p("docs/handover.md")), cmd("rg -n retries src")])
        self.assertEqual(self.audit(two, output("nothing here"), output("src/orders/quota.py:12: retries = 5")), {})
        self.assertNudged(self.audit(two, output("see src/orders/quota.py:12"), output("no matches")), "(quota.py)")

    def test_a_look_up_is_first_hand_but_not_a_verification(self):
        search = ("grep_search", {"Query": "retries", "SearchPath": "src"})
        # after an edit, searching runs nothing
        steps = [user("fix"), agent(calls=[edit(self.p("a.py"))]), tool_result(), agent(calls=[search]), output("a.py:1: x"), agent("Fixed.")]
        self.assertNudged(self.run_hook(steps), "No verification command")
        self.assertEqual(self.run_hook(steps[:-1] + [agent(calls=[cmd()]), tool_result(), agent("Fixed.")]), {})
        # ...but what it showed is first-hand, and so is a file it was pointed at
        self.assertEqual(self.audit(agent(calls=[search]), output("src/orders/quota.py:12: retries = 5")), {})
        self.assertNudged(self.audit(agent(calls=[search]), output("src/other.py:3: retries = 1")), "(quota.py)")
        pointed = ("grep_search", {"Query": "x", "SearchPath": "src/orders/quota.py"})
        self.assertEqual(self.audit(agent(calls=[pointed]), output("no matches")), {})

    def test_first_hand_contact_in_an_earlier_turn_counts(self):
        def session(*earlier):
            return self.run_hook([*earlier, user("audit"), agent(calls=[subagent("Auditor", "research")]), tool_result(),
                                  report("quota.py:12 caps it"), agent("Item 2: `quota.py:12` caps it.")])
        self.assertNudged(session(user("hello"), agent("Hi.")), "(quota.py)")
        self.assertEqual(session(user("start with src/orders/quota.py"), agent("OK.")), {})
        self.assertEqual(session(user("look"), agent(calls=[cmd("sed -n 1,40p src/orders/quota.py")]), tool_result(), agent("Seen.")), {})
        self.assertEqual(session(user("look"), agent(calls=[cmd("rg -n retries src")]), output("src/orders/quota.py:12: retries = 5"),
                                 agent("Seen.")), {})

    def test_plans_written_through_edits_are_scanned_too(self):
        path = os.path.join(self.art, "plan.md")
        single = ("edit_file", {"Path": path, "Target": "Item 2: TBD", "Replacement": "Item 2: `quota.py:12` caps it."})
        chunks = ("edit_file", {"Path": path, "Edits": [{"Target": "Item 1: TBD", "Replacement": "Item 1: nothing."},
                                                       {"Target": "Item 2: TBD", "Replacement": "Item 2: `quota.py:12` caps it."}]})
        for call in (single, chunks):
            self.assertNudged(self.audit(agent(calls=[call]), tool_result(), plan="See the items."), "(quota.py)")

    def test_marked_unverified_or_named_by_the_user_is_not_second_hand(self):
        self.assertEqual(self.audit(plan="Item 2 (not verified): `quota.py:12` caps retries."), {})
        self.assertEqual(self.audit(plan="Item 2. Not verified: `quota.py:12` caps retries."), {})
        self.assertEqual(self.audit(plan="Item 2 (NOT VERIFIED): `quota.py:12` caps retries."), {})
        self.assertNudged(self.audit(plan="Item 2: `quota.py:12` caps it.\nItem 3 (not verified): unrelated."), "(quota.py)")
        self.assertEqual(self.audit(lead=user("audit src/orders/quota.py and change nothing")), {})

    def test_citation_forms_and_file_kinds(self):
        for cite in ("[quota](file:///repo/src/orders/quota.py#L1-L55)", "/repo/src/orders/quota.py:12",
                     "src/orders/quota.py:12-18", "`quota.py:12`"):
            self.assertNudged(self.audit(plan=f"Item 2: {cite} caps it."), "(quota.py)")
        for no_line in ("quota.py", "src/orders/quota.py is involved", "docs/design.md:12", "v1.2:12"):
            self.assertEqual(self.audit(plan=f"Item 2: {no_line}"), {}, no_line)
        many = " ".join(f"`m{i}.py:1`" for i in range(8))
        self.assertNudged(self.audit(plan=many), "8 file(s)", "(m0.py, m1.py, m2.py, m3.py, m4.py, m5.py and more)")

    def test_second_hand_needs_a_delegate_in_the_turn(self):
        alone = [user("explain"), agent("`quota.py:12` caps it.")]
        self.assertEqual(self.run_hook(alone), {})
        # a report from an earlier turn is still second-hand when a later delegating turn cites it
        later = [user("audit"), agent(calls=[subagent("Auditor", "research")]), tool_result(), report("quota.py:12 caps it"),
                 agent("Waiting for your go-ahead."),
                 user("redo it"), agent(calls=[subagent("Second Auditor", "research")]), tool_result(),
                 agent("Item 2: `quota.py:12` caps it.")]
        self.assertNudged(self.run_hook(later), "(quota.py)")
        # ...but a turn that used no subagent itself is left alone, even after one that did
        quiet = later[:5] + [user("summarise"), agent("Item 2: `quota.py:12` caps it.")]
        self.assertEqual(self.run_hook(quiet), {})
        # reading it in an earlier turn counts for the whole session
        earlier_read = [user("look"), agent(calls=[read(self.p("src/orders/quota.py"))]), tool_result(), agent("Seen.")] + later[5:]
        self.assertEqual(self.run_hook(earlier_read), {})

    def test_t3_code_delegate_hand_back_is_second_hand_too(self):
        hand_back = {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE",
                     "content": "<USER_REQUEST>\nDelegated task node:delegated-task:command%3A1 finished: changed focus.py:10-20\n</USER_REQUEST>"}
        steps = [user("delegate it"), agent(calls=[("mcp_t3-code_delegate_task", {"role": "implementation", "title": "Do it", "task": "x"})]),
                 tool_result(), agent("Delegated."), hand_back, agent("Done: see `focus.py:10-20`.")]
        self.assertNudged(self.run_hook(steps), "(focus.py)")
        steps[-1] = agent("The delegate reports it is done.")
        self.assertEqual(self.run_hook(steps), {})
        # the user quoting or imitating a hand-back is still the user, and has named the file
        for text in ("The log says 'Delegated task node:delegated-task:command%3A1 finished' for focus.py, why?",
                     "Delegated task 7 is about focus.py, explain it"):
            self.assertEqual(self.run_hook([user(text), agent("See `focus.py:10`.")]), {}, text)

    def test_second_hand_finding_joins_the_others_in_one_nudge(self):
        steps = [user("fix it"), agent(calls=[subagent("Auditor", "research")]), tool_result(), report("quota.py:12"),
                 agent(calls=[edit(self.p("a.py"))]), tool_result(), agent("Fixed per `quota.py:12`.")]
        r = self.run_hook(steps)
        self.assertNudged(r, "(1) No verification command", "(2) Your plan or report cites line-level evidence in 1 file(s)")
        self.assertEqual(self.run_hook(steps, fullyIdle=False), {})
        self.assertEqual(self.run_hook(steps + [nudge(), agent("Noted.")]), {})

    # ---- the self-challenge that closes major work ----

    def plan_turn(self, plan, where=None, final="The plan is ready for your review.", extra=()):
        """A turn that changes no code and writes a document."""
        path = where or os.path.join(self.art, "plan.md")
        return [user("plan the refactor, change nothing"), agent(calls=[read(self.p("a.py"))]), tool_result(), *extra,
                agent(calls=[("write_file", {"Path": path, "Content": plan})]), tool_result(), agent(final)]

    def test_major_change_is_challenged_even_when_verified_and_reviewed(self):
        four = [edit(self.p(n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        tail = [agent(calls=[cmd()]), agent(calls=[subagent("Independent Code Reviewer")]), agent("Done.")]
        r = self.run_hook([user("refactor"), agent(calls=four), *tail])
        self.assertOnlyChallenged(r)
        self.assertNudged(r, "what existing behavior could each change", "not verify first-hand",
                          "failing or unexplained results", "besides the one it was tuned on",
                          "did each fail on a known-bad output", "Answer from the code and tool output",
                          "stands in what you delivered", "unmet or unverified, report `Incomplete`, not `Completed`.")
        # below the major threshold nothing is asked
        self.assertEqual(self.run_hook([user("refactor"), agent(calls=four[:3]), *tail]), {})
        # asked once: not again after the nudge, and not while background work is still running
        self.assertEqual(self.run_hook([user("refactor"), agent(calls=four), *tail, nudge(), agent("Answered.")]), {})
        self.assertEqual(self.run_hook([user("refactor"), agent(calls=four), *tail], fullyIdle=False), {})

    def test_plan_citing_as_many_files_as_a_major_change_is_challenged(self):
        cites = ["`a.py:10`", "[b](file:///repo/src/b.ts#L5-L9)", "src/c.go:7", "`d.yaml:3`"]
        plan = "\n".join(f"Step {i}: change {c}." for i, c in enumerate(cites, 1))
        self.assertOnlyChallenged(self.run_hook(self.plan_turn(plan)))
        # a report written into the repository or elsewhere is a written plan just the same
        self.assertOnlyChallenged(self.run_hook(self.plan_turn(plan, where=self.p("docs/audit.md"))))
        # a careful plan that marks what it did not check is still a plan (seen in a live session)
        marked = "\n".join(line + " (external callers not verified)" for line in plan.splitlines())
        self.assertOnlyChallenged(self.run_hook(self.plan_turn(marked)))
        # one file fewer, the same file cited four times, or no line numbers: not major
        self.assertEqual(self.run_hook(self.plan_turn("\n".join(plan.splitlines()[:3]))), {})
        self.assertEqual(self.run_hook(self.plan_turn("See `a.py:1`, `a.py:20`, `a.py:300` and `a.py:4000`.")), {})
        self.assertEqual(self.run_hook(self.plan_turn("Touch a.py, b.ts, c.go, d.yaml and e.py.")), {})
        # an answer in the chat is not a written plan, however many files it cites
        self.assertEqual(self.run_hook(self.plan_turn("See the reply.", final=plan)), {})
        # a routine, verified code change in the same turn does not excuse the plan
        routine = [agent(calls=[edit(self.p("a.py"))]), agent(calls=[cmd()]), tool_result()]
        self.assertOnlyChallenged(self.run_hook(self.plan_turn(plan, extra=routine)))

    def test_a_plan_is_asked_what_it_rests_on_and_about_fixes_only_where_made(self):
        plan = "\n".join(f"Step {i}: change `{n}:{i}`." for i, n in enumerate(("a.py", "b.py", "c.py", "d.py"), 1))
        r = self.run_hook(self.plan_turn(plan))
        self.assertOnlyChallenged(r)
        self.assertNudged(r, "This was major work, so " + CHALLENGE, "which reading of the request and which assumptions",
                          "what existing behavior could each change", "not verify first-hand", "failing or unexplained results",
                          "which checks did you write or change yourself, for a fix or for a finding",
                          "for fixes made or reported as done", "`Not applicable` where a question has nothing to apply to",
                          "keep `not verified` for what applies but was not checked",
                          "unmet or unverified, report `Incomplete`, not `Completed`.")
        self.assertNotIn("which inputs was each fix confirmed on", r["reason"])
        # a routine change made beside the plan does not make it major: the plan is still asked what it rests on
        routine = [agent(calls=[edit(self.p("a.py"))]), agent(calls=[cmd()]), tool_result()]
        self.assertIn("which reading of the request", self.run_hook(self.plan_turn(plan, extra=routine))["reason"])
        # a major change made alongside the plan keeps every question about its fixes, and only those
        four = [edit(self.p(n)) for n in ("a.py", "b.py", "c.py", "d.py")]
        done = [agent(calls=four), agent(calls=[cmd()]), agent(calls=[subagent("Independent Code Reviewer")])]
        major = self.run_hook(self.plan_turn(plan, extra=done))
        self.assertOnlyChallenged(major)
        self.assertIn("which inputs was each fix confirmed on besides the one it was tuned on", major["reason"])
        for asked_of_a_plan in ("which reading of the request", "for a fix or for a finding", "Not applicable"):
            self.assertNotIn(asked_of_a_plan, major["reason"])

    def test_one_very_long_line_does_not_slow_the_hook_down(self):
        blob = "%2F" * 30000 + " " + "ab/" * 30000  # 180 KB on one line, as in an encoded URL or a minified file
        started = time.time()
        self.assertEqual(self.run_hook(self.plan_turn(blob + " see `quota.py:12`")), {})
        self.assertLess(time.time() - started, 1.5)

    def test_challenge_joins_a_second_hand_finding(self):
        plan = "Change `quota.py:12`, `a.py:1`, `b.py:2` and `c.py:3`."
        r = self.audit(agent(calls=[read(self.p(n)) for n in ("a.py", "b.py", "c.py")]), tool_result(), plan=plan)
        self.assertNudged(r, "(1) Your plan or report cites line-level evidence in 1 file(s)", "(quota.py)",
                          "(2) This was major work, so " + CHALLENGE)

    # ---- when the hook stays silent ----

    def test_never_fires_twice_in_a_turn_even_if_continuation_false(self):
        steps = [user("update"), agent(calls=[edit(self.p("a.py"))]), agent("Updated."), nudge(), agent("Still not verified.")]
        self.assertEqual(self.run_hook(steps, continuationActive=False), {})

    def test_only_a_real_nudge_step_counts_as_already_nudged(self):
        quoted = "The hook prints [DISCIPLINE_CHECK] when it fires."
        steps = [user("update the hook"), agent(calls=[edit(self.p("a.py"))]),
                 dict(tool_result(), content=quoted), agent(quoted)]
        self.assertNudged(self.run_hook(steps), "No verification command")
        # nor is a subagent's report or a background task's result that quotes the tag (seen in a live session)
        relayed = steps[:2] + [report("Around `[DISCIPLINE_CHECK]` Stop nudges the cache-read share held."), agent("Updated.")]
        self.assertNudged(self.run_hook(relayed), "No verification command")
        # a relayed message carrying the hook's own words still counts, so a nudge is never repeated
        echoed = steps[:2] + [report("Stop hook blocked termination: [DISCIPLINE_CHECK] No verification command..."),
                              agent("Updated.")]
        self.assertEqual(self.run_hook(echoed), {})

    def test_a_new_user_turn_is_judged_on_its_own(self):
        steps = [user("update"), agent(calls=[edit(self.p("a.py"))]), agent("Updated."), nudge(), agent("Noted."),
                 user("now b.py"), agent(calls=[edit(self.p("b.py"))]), agent("Updated b.py.")]
        self.assertNudged(self.run_hook(steps), "No verification command")
        # work verified in an earlier turn is not re-counted against a later one
        steps = [user("big"), agent(calls=[write(self.p("a.py"), 299)]), agent(calls=[cmd()]), agent("Done."),
                 user("tweak"), agent(calls=[edit(self.p("a.py"), changed=2)]), agent(calls=[cmd()]), agent("Tweaked.")]
        self.assertEqual(self.run_hook(steps), {})

    def test_waits_while_background_work_is_running(self):
        steps = [user("update"), agent(calls=[edit(self.p("a.py"))]), agent("Building, back shortly.")]
        self.assertEqual(self.run_hook(steps, fullyIdle=False), {})
        self.assertNudged(self.run_hook(steps, fullyIdle=True))
        payload = self.payload(steps)
        del payload["fullyIdle"]  # field absent: behave as before
        self.assertNudged(ds.evaluate(payload))

    def test_skips_subagents_continuations_and_abnormal_stops(self):
        steps = [user("update"), agent(calls=[edit(self.p("a.py"))]), agent("Updated.")]
        self.assertEqual(self.run_hook(steps, conversationId="sub", rootConversationId="root"), {})
        self.assertEqual(self.run_hook(steps, continuationActive=True), {})
        self.assertEqual(self.run_hook(steps, terminationReason="USER_CANCELED"), {})

    def test_plain_turns_without_code_edits_are_ignored(self):
        qa = [user("plan?"), agent("1. Remove the intro in render.py.\n2. Drop the cache gate in pipeline.py. Sounds great.")]
        docs = [user("fix typo"), agent(calls=[edit(self.p("README.md"))]), agent("Fixed.")]
        plan = [user("plan it"), agent(calls=[write(os.path.join(self.art, "plan.py"), 50)]), agent("Planned.")]
        for steps in (qa, docs, plan):
            self.assertEqual(self.run_hook(steps), {})

    @unittest.skipUnless(os.path.isdir("/tmp"), "needs a /tmp directory")
    def test_tmp_scratch_is_ignored_unless_the_workspace_lives_there(self):
        scratch = tempfile.mkdtemp(dir="/tmp")
        self.addCleanup(shutil.rmtree, scratch, ignore_errors=True)
        helper = os.path.join(scratch, "probe.py")
        steps = [user("debug"), agent(calls=[write(helper, 40)]), agent("Wrote a helper.")]
        self.assertEqual(self.run_hook(steps), {})
        self.assertNudged(self.run_hook(steps, cwd=scratch, workspacePaths=[scratch]), "No verification command")
        self.assertNudged(self.run_hook(steps, workspacePaths=[self.repo, scratch]), "No verification command")

    def test_relative_paths_resolve_against_the_agent_cwd(self):
        art = os.path.join(self.repo, "art")
        steps = [user("plan"), agent(calls=[write("art/plan.py", 40)]), agent("Planned.")]
        self.assertEqual(self.run_hook(steps, artifactDirectoryPath=art), {})
        steps = [user("code"), agent(calls=[write("src/a.py", 40)]), agent("Coded.")]
        self.assertNudged(self.run_hook(steps, artifactDirectoryPath=art), "No verification command")

    def test_kill_switch(self):
        steps = [user("update"), agent(calls=[edit(self.p("a.py"))]), agent("Updated.")]
        open(ds.OFF_FILE, "w").close()
        self.assertEqual(self.run_hook(steps), {})

    def test_missing_or_damaged_transcript_fails_open(self):
        payload = self.payload([user("x")])
        self.assertEqual(ds.evaluate(dict(payload, transcriptPath=os.path.join(self.tmp, "nope.jsonl"))), {})
        with open(payload["transcriptPath"], "a") as f:
            f.write("not json\n[1, 2]\n" + json.dumps(agent(calls=[edit(self.p("a.py"))])) + "\n" + json.dumps(agent("Updated.")) + "\n")
        self.assertNudged(ds.evaluate(payload), "No verification command")

    def test_legacy_arguments_key_still_parses(self):
        step = {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "arguments": edit(self.p("a.py"))[1]}]}
        self.assertNudged(self.run_hook([user("update"), step, agent("Updated.")]), "No verification command")

    def test_older_edit_tool_family_is_measured_too(self):
        # Never seen in CLI/app transcripts; kept as a best-effort fallback for the older tool names.
        calls = [
            ("write_to_file", {"TargetFile": self.p("a.py"), "CodeContent": body(40)}),
            ("replace_file_content", {"TargetFile": self.p("a.py"), "TargetContent": body(40, "old"), "ReplacementContent": body(40, "new")}),
            ("multi_replace_file_content", {"TargetFile": self.p("a.py"), "ReplacementChunks": [
                {"TargetContent": body(40, "old"), "ReplacementContent": body(40, "new")}]}),
        ]
        for call in calls:
            self.assertNudged(self.run_hook([user("update"), agent(calls=[call]), agent("Updated.")]), "No verification command")

    # ---- the real entry point: JSON on stdin, JSON on stdout ----

    def run_script(self, stdin_text, **extra_env):
        env = dict(os.environ, HOME=self.tmp, USERPROFILE=self.tmp, **extra_env)  # keep the real kill switch out of it
        r = subprocess.run([sys.executable, MOD_PATH], input=stdin_text.encode("utf-8"), capture_output=True,
                           cwd=self.art, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.decode("utf-8")), r.stderr.decode("utf-8", "replace")

    def test_script_entry_point(self):
        steps = [user("update"), agent(calls=[edit(self.p("a.py"))]), agent("Updated.")]
        result, _ = self.run_script(json.dumps(self.payload(steps)))
        self.assertNudged(result, "No verification command")
        plan = self.plan_turn("Change `a.py:1`, `b.py:2`, `c.py:3` and `d.py:4`.")
        self.assertOnlyChallenged(self.run_script(json.dumps(self.payload(plan)))[0])
        second_hand = [user("audit"), agent(calls=[subagent("Auditor", "research")]), tool_result(), agent("See `quota.py:12`.")]
        self.assertNudged(self.run_script(json.dumps(self.payload(second_hand)))[0], "(quota.py)")
        self.assertEqual(self.run_script("not json"), ({}, ""))
        self.assertEqual(self.run_script("[]"), ({}, ""))
        self.assertEqual(self.run_script(json.dumps(self.payload(steps, transcriptPath=True))), ({}, ""))
        result, stderr = self.run_script(json.dumps(self.payload(steps, cwd=123)))  # malformed payload: fail open, leave a trace
        self.assertEqual(result, {})
        self.assertIn("discipline_stop:", stderr)

    def test_script_reads_utf8_whatever_the_locale(self):
        posix = dict(LC_ALL="C", LANG="C", PYTHONUTF8="0")
        call = ("edit_file", {"Path": self.p("caf\u00e9.py"), "Target": body(8, "old"), "Replacement": 'label = "na\u00efve \u2014 r\u00e9sum\u00e9"\n' * 8})
        steps = [user("Update caf\u00e9 pricing"), agent(calls=[call]), agent("Updated caf\u00e9 pricing.")]
        payload = json.dumps(self.payload(steps, lastUserInput="Update caf\u00e9 pricing"), ensure_ascii=False)
        result, stderr = self.run_script(payload, **posix)
        self.assertNudged(result, "No verification command")
        self.assertEqual(stderr, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
