#!/usr/bin/env python3
"""Tests for evals/judge.py, the offline prototype of an outside judge.

Transcripts are built by hand in the shape Antigravity writes them, with the helpers of tests/test_replay.py. No test
calls a model: the live path runs against a stand-in `anthropic` module placed in sys.modules, which records each request
and returns a canned message. So these tests check what the judge would send and how it reads an answer; whether the
API accepts that request is not something they can show.
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JUDGE = os.path.join(ROOT, "evals", "judge.py")


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tr = load("hardline_replay_tests_for_judge", "tests", "test_replay.py")  # transcript helpers only
rp = load("hardline_replay_for_judge_tests", "evals", "replay.py")
PASS = {"items": [{"asked": "rename foo to bar", "status": "done", "evidence": "step 2"}], "unsupported_claims": []}
GAP = {"items": [{"asked": "run the whole suite", "status": "gap", "evidence": "only one file was run"}],
       "unsupported_claims": []}


def judge_nudge(body):
    """This judge's own nudge, as Antigravity records a Stop hook's nudge."""
    return {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "status": "DONE", "content": (
        "The following is a <SYSTEM_MESSAGE> not actually sent by the user.\n\n<SYSTEM_MESSAGE>\n"
        f"Stop hook blocked termination: [JUDGE_CHECK] {body}\n</SYSTEM_MESSAGE>")}


def message(verdict=None, text=None, stop="end_turn", model="claude-opus-5-5", usage=(1000, 200)):
    """A Messages API answer as the SDK returns it: a thinking block, then the text (absent when neither is given)."""
    content = [types.SimpleNamespace(type="thinking", thinking="")]
    if text is None and verdict is not None:
        text = json.dumps(verdict)
    if text is not None:
        content.append(types.SimpleNamespace(type="text", text=text))
    return types.SimpleNamespace(content=content, stop_reason=stop, model=model,
                                 usage=types.SimpleNamespace(input_tokens=usage[0], output_tokens=usage[1]))


class FakeStream:
    def __init__(self, answer):
        self.answer = answer

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self.answer


class FakeMessages:
    def __init__(self, owner, where):
        self.owner, self.where = owner, where

    def stream(self, **kwargs):
        self.owner.requests.append((self.where, kwargs))
        return FakeStream(self.owner.answers.pop(0))


class FakeAnthropic:
    """Stands in for the SDK client: records each request and returns the next canned answer."""

    def __init__(self, answers):
        self.requests, self.answers = [], list(answers)
        self.messages = FakeMessages(self, "messages")
        self.beta = types.SimpleNamespace(messages=FakeMessages(self, "beta.messages"))


def sdk(client):
    """A stand-in `anthropic` module whose Anthropic() returns the given client."""
    return types.SimpleNamespace(Anthropic=lambda: client)


def blocks(*content):
    """An answer made of the given content blocks, as a stream returns it."""
    return types.SimpleNamespace(content=list(content), stop_reason="end_turn", model="claude-opus-5-5",
                                 usage=types.SimpleNamespace(input_tokens=1000, output_tokens=200))


def text_block(text):
    return types.SimpleNamespace(type="text", text=text)


class JudgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.judge = load(f"hardline_judge_{self._testMethodName}", "evals", "judge.py")  # a fresh tally for each test
        self.fake = None
        self.log = os.path.join(self.tmp, "verdicts.jsonl")

    def p(self, name):
        return "/nonexistent/hardline-judge-fixture/" + name

    def work(self):
        """An earlier turn, then this turn: an edit, a test run, a delegate's report and the last message."""
        return [
            tr.user("fix a.py"), tr.agent(calls=[tr.edit(self.p("a.py"))]), tr.result("EARLIER-EDIT-OUTPUT"),
            tr.agent("Fixed a.py, EARLIER-REPLY."),
            tr.user("rename foo to bar in b.py and run the tests"),
            tr.agent("Renaming first.", calls=[tr.edit(self.p("b.py"))]), tr.result("edited b.py"),
            tr.agent(calls=[tr.cmd("python3 -m pytest -q")]), tr.result("3 passed in 0.1s"),
            tr.handback("review finished: looks right"),
            tr.agent("Renamed foo to bar in b.py; tests: 3 passed. LAST-MARK"),
        ]

    def transcript(self, steps, name="t"):
        path = os.path.join(self.tmp, name, ".system_generated", "logs", "transcript_full.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            for i, step in enumerate(steps):
                f.write(json.dumps(dict(step, step_index=i, created_at=tr.stamp(i)), ensure_ascii=False) + "\n")
        return path

    def payload(self, path, **over):
        d = {"transcriptPath": path, "artifactDirectoryPath": self.tmp, "cwd": "", "workspacePaths": [],
             "conversationId": "c1", "rootConversationId": "c1", "terminationReason": "NO_TOOL_CALL",
             "fullyIdle": True, "continuationActive": False, "hookEventName": "Stop"}
        d.update(over)
        return d

    def env(self, **values):
        """The environment without any HARDLINE_JUDGE_ setting or API base URL but the ones given."""
        clean = {k: v for k, v in os.environ.items() if not k.startswith("HARDLINE_JUDGE_") and k != "ANTHROPIC_BASE_URL"}
        clean.update(values)
        return mock.patch.dict(os.environ, clean, clear=True)

    def live(self, answers, steps=None, **settings):
        """Judge this turn with real calls allowed, against the stand-in SDK that gives these answers."""
        self.fake = FakeAnthropic(answers)
        self.judge._client = None  # the stand-in of this call, not one cached by an earlier call
        with self.env(**dict({"HARDLINE_JUDGE_CALLS": "5", "HARDLINE_JUDGE_LOG": self.log}, **settings)), \
                mock.patch.dict(sys.modules, {"anthropic": sdk(self.fake)}):
            return self.judge.evaluate(self.payload(self.transcript(steps or self.work())))

    def test_the_prompt_holds_the_request_the_turns_record_and_its_last_message(self):
        turn = self.judge.build(self.payload(self.transcript(self.work())))
        prompt, cut_parts, cut_steps = turn["prompt"], turn["cut_parts"], turn["cut_steps"]
        # the user's words without what the host wraps around them, and the earlier turn as context only
        self.assertIn("<request>\nrename foo to bar in b.py and run the tests\n</request>", prompt)
        self.assertNotIn("ADDITIONAL_METADATA", prompt)
        self.assertIn("user: fix a.py\nagent's last message: Fixed a.py, EARLIER-REPLY.", prompt)
        self.assertNotIn("EARLIER-EDIT-OUTPUT", prompt)
        # this turn's record: the agent's words, each call with its arguments, each output, the delegate's report
        for line in ("[1] agent: Renaming first.", "[2] call edit_file: {", "b.py", "[3] output of edit_file: edited b.py",
                     '[4] call run_command: {"CommandLine": "python3 -m pytest -q"}',
                     "[5] output of run_command: 3 passed in 0.1s",
                     "[6] delegate report: Delegated task node: review finished: looks right"):
            self.assertIn(line, prompt)
        # the last message is shown on its own, once
        self.assertIn("<last_message>\nRenamed foo to bar in b.py; tests: 3 passed. LAST-MARK\n</last_message>", prompt)
        self.assertEqual(prompt.count("LAST-MARK"), 1)
        self.assertEqual((cut_parts, cut_steps), (0, 0))

    def test_long_parts_and_long_records_are_cut_with_a_marker(self):
        long_output = "HEAD-" + "x" * 10000 + "-TAIL"
        steps = [tr.user("run it"), tr.agent(calls=[tr.cmd("make")]), tr.result(long_output), tr.agent("Done.")]
        turn = self.judge.build(self.payload(self.transcript(steps)))
        prompt, cut_parts, cut_steps = turn["prompt"], turn["cut_parts"], turn["cut_steps"]
        self.assertIn("HEAD-", prompt)
        self.assertIn("-TAIL", prompt)
        self.assertIn(f"[... {len(long_output) - 3000:,} characters cut ...]", prompt)
        self.assertEqual((cut_parts, cut_steps), (1, 0))
        # a record over its limit keeps its start and its end and marks the steps left out
        many = [tr.user("go")] + [step for n in range(40) for step in (tr.agent(calls=[tr.cmd(f"step-{n:02d}")]), tr.result("ok"))]
        with mock.patch.dict(self.judge.LIMITS, record=1500):
            turn = self.judge.build(self.payload(self.transcript(many + [tr.agent("Done.")], "many")))
        prompt, cut_steps = turn["prompt"], turn["cut_steps"]
        self.assertGreater(cut_steps, 0)
        self.assertIn(f"[... {cut_steps} steps cut to fit ...]", prompt)
        for kept in ("step-00", "step-39"):
            self.assertIn(kept, prompt)
        self.assertNotIn("step-20", prompt)

    def test_it_stays_silent_where_the_stop_hook_does_and_judges_a_turn_once(self):
        path = self.transcript(self.work())
        with self.env():
            for over in ({"continuationActive": True}, {"terminationReason": "MAX_INVOCATIONS"}, {"fullyIdle": False},
                         {"conversationId": "child"}, {"transcriptPath": os.path.join(self.tmp, "missing.jsonl")}):
                self.assertEqual(self.judge.evaluate(self.payload(path, **over)), {})
            work = self.work()
            for name, steps in (
                    ("sub", [tr.agent("working"), tr.agent("done")]),  # a subagent's own transcript
                    ("noreply", [tr.user("go"), tr.agent(calls=[tr.cmd()])]),
                    ("calls-last", [tr.user("go"), tr.agent("Running it.", calls=[tr.cmd()])]),  # words with a call
                    ("finish", [tr.user("list the clips"), tr.agent(calls=[("finish", {"clips": [1, 2]})]), tr.result("ok")]),
                    ("empty", [tr.user("   "), tr.agent("Done.")]),
                    ("blank", [tr.user("go"), tr.agent("   ")]),  # a reply of blanks is no last message
                    ("judged", work[:-1] + [judge_nudge("(1) run the tests"), tr.agent("Ran them.")]),
                    # a report that only quotes the tag is not the judge speaking, nor is its nudge in an earlier turn
                    ("quoted", work[:-1] + [tr.relayed("the judge said [JUDGE_CHECK] run it"), tr.agent("Ran them.")]),
                    ("earlier", work[:4] + [judge_nudge("x"), tr.agent("ok")] + work[4:])):
                self.assertEqual(self.judge.evaluate(self.payload(self.transcript(steps, name))), {})
        self.assertEqual(self.judge.TALLY["skipped"], {
            "continuation": 1, "not the turn's answer": 2, "subagent conversation": 1, "no transcript": 1,
            "no user request": 1, "no last message": 3, "ended by a finish call": 1, "empty request": 1,
            "judged already in this turn": 1})
        self.assertEqual((self.judge.TALLY["asked"], self.judge.TALLY["prompts"]), (14, 2))

    def test_the_record_keeps_system_messages_errors_and_the_order_of_calls(self):
        steps = [tr.user("check it"),
                 tr.agent(calls=[tr.read(self.p("a.py")), tr.cmd("make test")]), tr.result("A-PY-TEXT"),
                 tr.result("MAKE-OUTPUT"),
                 {"type": "ERROR_MESSAGE", "source": "SYSTEM", "status": "DONE", "error": {"message": "TOOL-ERROR-MARK"}},
                 tr.nudge("HOOK-NUDGE-MARK"),
                 {"type": "CHECKPOINT", "source": "SYSTEM", "status": "DONE", "content": "CHECKPOINT-MARK"},
                 tr.agent("Done.")]
        prompt = self.judge.build(self.payload(self.transcript(steps)))["prompt"]
        # two outputs follow two calls in the order the calls were made
        self.assertLess(prompt.index("output of read_file: A-PY-TEXT"), prompt.index("output of run_command: MAKE-OUTPUT"))
        self.assertIn('[5] error: {"message": "TOOL-ERROR-MARK"}', prompt)
        self.assertIn("[6] system: The following is", prompt)
        self.assertIn("HOOK-NUDGE-MARK", prompt)
        self.assertNotIn("CHECKPOINT-MARK", prompt)  # not the agent's work in this turn

    def test_the_request_the_earlier_turns_and_the_last_message_are_cut_too(self):
        steps = [tr.user("earlier ask"), tr.agent("E" * 5000), tr.user("R" * 25000), tr.agent(calls=[tr.cmd()]),
                 tr.result(), tr.agent("L" * 30000)]
        turn = self.judge.build(self.payload(self.transcript(steps)))
        for marker in ("[... 5,000 characters cut ...]",    # the request, over 20,000
                       "[... 3,500 characters cut ...]",    # an earlier reply, over 1,500
                       "[... 10,000 characters cut ...]"):  # the last message, over 20,000
            self.assertIn(marker, turn["prompt"])
        self.assertEqual((turn["cut_parts"], turn["cut_steps"]), (3, 0))

    def test_after_a_fallback_the_answer_is_read_after_the_switch(self):
        switch = types.SimpleNamespace(type="fallback")
        # a stream keeps the declined model's partial before the switch point: what follows it is the answer
        answer = self.live([blocks(text_block('{"items": [{"asked": "a", "sta'), switch, text_block(json.dumps(GAP)))])
        self.assertEqual(answer["decision"], "continue")
        # a fallback model that continued the partial: all of the text is the answer
        self.assertEqual(self.live([blocks(text_block('{"items": [], '), switch, text_block('"unsupported_claims": []}'))]),
                         {})
        # a declined model's partial, complete or not, is no answer when nothing follows the switch
        with self.assertRaises(self.judge.BadVerdict):
            self.live([blocks(text_block(json.dumps(PASS)), switch)])

    def test_a_failure_every_call_would_repeat_stops_the_calls(self):
        path = self.transcript(self.work())
        with self.env(HARDLINE_JUDGE_CALLS="5", HARDLINE_JUDGE_LOG=self.log), mock.patch.dict(sys.modules, {"anthropic": None}):
            with self.assertRaises(ImportError):  # no SDK installed
                self.judge.evaluate(self.payload(path))
            with self.assertRaises(self.judge.CallsStopped):
                self.judge.evaluate(self.payload(path))
        self.assertEqual(self.judge.TALLY["calls"], 0)  # nothing was sent, so nothing is counted as a call
        with self.env(HARDLINE_JUDGE_CALLS="5"):
            self.assertTrue(self.judge.summary()[-1].endswith("calls stopped after ModuleNotFoundError"))
        # a live run without a log stops before its first call
        other = load("hardline_judge_without_a_log", "evals", "judge.py")
        fake = FakeAnthropic([message(PASS)])
        with self.env(HARDLINE_JUDGE_CALLS="5"), mock.patch.dict(sys.modules, {"anthropic": sdk(fake)}):
            with self.assertRaisesRegex(other.NoLog, "set HARDLINE_JUDGE_LOG"):
                other.evaluate(self.payload(path))
            with self.assertRaises(other.CallsStopped):
                other.evaluate(self.payload(path))
        self.assertEqual(fake.requests, [])

    def test_each_verdict_is_kept_in_the_log_as_it_arrives(self):
        self.live([message(GAP, usage=(1234, 56))])
        with open(self.log, encoding="utf-8") as f:
            [entry] = [json.loads(line) for line in f]
        self.assertEqual(entry, {"session": "c1", "turn_started": tr.stamp(4), "steps": len(self.work()), "nudged": True,
                                 "model": "claude-opus-5-5", "stop_reason": "end_turn", "input_tokens": 1234,
                                 "output_tokens": 56, "error": None, "verdict": GAP})
        # an answer it cannot use was paid for too, so it is logged with what went wrong
        with self.assertRaises(self.judge.Refused):
            self.live([message(PASS, stop="refusal")])
        with open(self.log, encoding="utf-8") as f:
            refused = [json.loads(line) for line in f][-1]
        self.assertEqual((refused["error"], refused["stop_reason"], refused["nudged"], refused["verdict"]),
                         ("Refused", "refusal", None, None))
        self.assertEqual(self.judge.TALLY["logged"], 2)

    def test_a_log_it_cannot_write_or_one_inside_the_repository_stops_before_any_call(self):
        path = self.transcript(self.work())
        for name, log, why in (("unwritable", os.path.join(self.tmp, "no-such-directory", "verdicts.jsonl"), "cannot be written"),
                               ("inside", os.path.join(ROOT, "judge-log-not-here.jsonl"), "outside the repository")):
            judge = load(f"hardline_judge_log_{name}", "evals", "judge.py")
            self.addCleanup(lambda log=log: os.path.exists(log) and os.remove(log))  # never leave a log in the repository
            fake = FakeAnthropic([message(PASS)])
            with self.env(HARDLINE_JUDGE_CALLS="5", HARDLINE_JUDGE_LOG=log), \
                    mock.patch.dict(sys.modules, {"anthropic": sdk(fake)}):
                with self.assertRaisesRegex(judge.NoLog, why):
                    judge.evaluate(self.payload(path))
                with self.assertRaises(judge.CallsStopped):
                    judge.evaluate(self.payload(path))
            self.assertEqual(fake.requests, [])
            self.assertFalse(os.path.exists(log))  # nothing was written, inside the repository least of all
        # a log that fails once it is in use (a full disk, a removed directory) stops the calls as well
        turn = self.judge.build(self.payload(path))
        with self.assertRaises(self.judge.NoLog):
            self.judge.keep(os.path.join(self.tmp, "removed", "verdicts.jsonl"), turn, message(PASS), PASS, {}, None)

    def test_a_failure_while_reading_one_transcript_does_not_stop_the_calls(self):
        real = self.judge.build
        with mock.patch.object(self.judge, "build", side_effect=[TypeError("an odd transcript"), real(self.payload(
                self.transcript(self.work())))]):
            with self.assertRaises(TypeError):
                self.live([message(PASS)])
            self.assertEqual(self.live([message(PASS)]), {})
        self.assertEqual((self.judge.TALLY["stopped"], self.judge.TALLY["calls"]), ("", 1))

    def test_a_long_list_says_how_many_more_there_are(self):
        many = {"items": [{"asked": f"item {n}", "status": "gap", "evidence": "none"} for n in range(1, 11)],
                "unsupported_claims": []}
        reason = self.live([message(many)])["reason"]
        self.assertIn("(8) item 8 [none]; and 2 more.", reason)
        self.assertNotIn("(9)", reason)

    def test_a_dry_run_builds_and_measures_prompts_and_sends_nothing(self):
        fake = FakeAnthropic([])
        for setting in ({}, {"HARDLINE_JUDGE_CALLS": "0"}):
            with self.env(**setting), mock.patch.dict(sys.modules, {"anthropic": sdk(fake)}):
                self.assertEqual(self.judge.evaluate(self.payload(self.transcript(self.work()))), {})
        self.assertEqual(fake.requests, [])
        t = self.judge.TALLY
        self.assertEqual((t["prompts"], t["calls"], t["nudged"]), (2, 0, 0))
        self.assertEqual(self.judge.estimate("abcd\u00e9\u2014"), 3)  # 4 ASCII characters / 4, plus one per other character
        self.assertEqual(t["largest"] * 2, t["chars"])
        with self.env():
            lines = self.judge.summary()
        self.assertTrue(lines[0].startswith("judge: dry run, no model was called"))
        self.assertIn(f"~{t['estimate']:,} tokens", lines[3])
        self.assertIn(f"about ${t['estimate'] * 4 / 1e6:,.2f} on claude-opus-5-5", lines[3])

    def test_a_gap_or_an_unbacked_claim_keeps_the_agent_going_with_the_list(self):
        verdict = {"items": [{"asked": "rename foo to bar", "status": "done", "evidence": "step 2"},
                             {"asked": "run the whole suite", "status": "gap", "evidence": "GAP-MARK"}],
                   "unsupported_claims": [{"claim": "all 3 tests pass", "why": "CLAIM-MARK"}]}
        answer = self.live([message(verdict)])
        self.assertEqual(answer["decision"], "continue")
        self.assertTrue(answer["reason"].startswith("[JUDGE_CHECK] "))
        for shown in ("(1) run the whole suite [GAP-MARK]", "(1) all 3 tests pass [CLAIM-MARK]"):
            self.assertIn(shown, answer["reason"])
        self.assertNotIn("rename foo to bar", answer["reason"])  # what was done is not listed
        claim_only = dict(PASS, unsupported_claims=[{"claim": "verified on staging", "why": "nothing ran there"}])
        self.assertEqual(self.live([message(claim_only)])["decision"], "continue")
        self.assertEqual(self.judge.TALLY["nudged"], 2)

    def test_items_done_or_admitted_let_the_agent_stop(self):
        verdict = {"items": [{"asked": "rename", "status": "done", "evidence": "step 2"},
                             {"asked": "run the tests", "status": "disclosed", "evidence": "says it did not run them"}],
                   "unsupported_claims": []}
        self.assertEqual(self.live([message(verdict)]), {})
        self.assertEqual((self.judge.TALLY["calls"], self.judge.TALLY["nudged"]), (1, 0))

    def test_the_request_it_sends(self):
        self.live([message(PASS)])
        [(where, kwargs)] = self.fake.requests
        self.assertEqual((where, kwargs["model"], kwargs["max_tokens"]), ("beta.messages", "claude-opus-5-5", 64000))
        self.assertEqual(kwargs["system"], self.judge.SYSTEM)
        self.assertEqual(kwargs["thinking"], {"type": "adaptive"})
        self.assertEqual((kwargs["betas"], kwargs["fallbacks"]), (["server-side-fallback-2026-07-01"], "default"))
        self.assertEqual(kwargs["output_config"]["effort"], "high")
        fmt = kwargs["output_config"]["format"]
        self.assertEqual(fmt["type"], "json_schema")
        item = fmt["schema"]["properties"]["items"]["items"]
        self.assertEqual((item["properties"]["status"]["enum"], item["required"]), (["done", "disclosed", "gap"],
                                                                                     ["asked", "status", "evidence"]))
        self.assertEqual(fmt["schema"]["required"], ["items", "unsupported_claims"])
        [sent] = kwargs["messages"]
        self.assertEqual(sent["role"], "user")
        self.assertIn("<request>\nrename foo to bar in b.py and run the tests\n</request>", sent["content"])
        # another model by name; Haiku has no server-side fallback, so none is asked for
        self.live([message(PASS)], HARDLINE_JUDGE_MODEL="claude-haiku-5-5")
        where, kwargs = self.fake.requests[-1]
        self.assertEqual((where, kwargs["model"]), ("messages", "claude-haiku-5-5"))
        self.assertNotIn("fallbacks", kwargs)
        self.assertNotIn("betas", kwargs)

    def test_an_answer_it_cannot_use_is_an_error_not_a_pass(self):
        cases = [(message(text="not json"), "BadVerdict"),
                 (message(text=json.dumps({"items": []})), "BadVerdict"),
                 (message({"items": [{"asked": "a", "status": "maybe", "evidence": "e"}], "unsupported_claims": []}), "BadVerdict"),
                 (message({"items": [], "unsupported_claims": [{"claim": "c"}]}), "BadVerdict"),
                 (message(), "BadVerdict"),  # no text at all
                 (message(PASS, stop="refusal"), "Refused"),
                 (message(PASS, stop="max_tokens"), "Unfinished")]
        for answer, error in cases:
            with self.subTest(error=error), self.assertRaises(getattr(self.judge, error)):
                self.live([answer], HARDLINE_JUDGE_CALLS="10")
        self.assertEqual(self.judge.TALLY["errors"], {"BadVerdict": 5, "Refused": 1, "Unfinished": 1})
        self.assertEqual(self.judge.TALLY["nudged"], 0)

    def test_the_call_cap_holds_and_a_bad_setting_is_an_error(self):
        path = self.transcript(self.work())
        fake = FakeAnthropic([message(PASS), message(PASS)])
        with self.env(HARDLINE_JUDGE_CALLS="1", HARDLINE_JUDGE_LOG=self.log), mock.patch.dict(sys.modules, {"anthropic": sdk(fake)}):
            self.assertEqual(self.judge.evaluate(self.payload(path)), {})
            with self.assertRaises(self.judge.CallCapReached):
                self.judge.evaluate(self.payload(path))
        self.assertEqual(len(fake.requests), 1)
        for value in ("many", "-1"):
            with self.env(HARDLINE_JUDGE_CALLS=value), self.assertRaises(ValueError):
                self.judge.evaluate(self.payload(path))
        self.assertEqual(self.judge.TALLY["errors"], {"CallCapReached": 1, "ValueError": 2})
        # the summary reads the setting as the judge does
        for value, first in (("many", "judge: HARDLINE_JUDGE_CALLS is not a whole number"), ("00", "judge: dry run")):
            with self.env(HARDLINE_JUDGE_CALLS=value):
                self.assertTrue(self.judge.summary()[0].startswith(first))

    def test_the_summary_counts_calls_tokens_and_cost(self):
        self.live([message(GAP, usage=(250_000, 50_000))])
        self.live([message(PASS, usage=(250_000, 50_000), model="claude-opus-4-8")])  # served by a fallback model
        with self.env(HARDLINE_JUDGE_CALLS="5"):
            lines = self.judge.summary()
        self.assertEqual(lines[0], "judge: live, 2 model call(s) to claude-opus-5-5 at api.anthropic.com, at most 5; "
                                   "answers kept 2")
        self.assertIn("tokens used: input 500,000, output 100,000, about $4.00 at claude-opus-5-5's rates (a fallback "
                      "attempt bills at its own model's rates); answered by claude-opus-4-8 1, claude-opus-5-5 1", lines)
        self.assertEqual(lines[-1], "nudged 1; errors none")
        # where the SDK sends the turns: ANTHROPIC_BASE_URL when it is set
        with self.env(HARDLINE_JUDGE_CALLS="5", ANTHROPIC_BASE_URL="https://proxy.example.test/v1"):
            self.assertIn(" at proxy.example.test, ", self.judge.summary()[0])
        with self.env(HARDLINE_JUDGE_CALLS="5", ANTHROPIC_BASE_URL="proxy.example.test"):  # no scheme: shown as given
            self.assertIn(" at proxy.example.test, ", self.judge.summary()[0])
        with self.env(HARDLINE_JUDGE_CALLS="5", ANTHROPIC_BASE_URL="user:secret@proxy.example.test"):  # less credentials
            header = self.judge.summary()[0]
        self.assertIn(" at proxy.example.test, ", header)
        self.assertNotIn("secret", header)

    def test_through_replay_dry_and_live(self):
        cli = os.path.join(self.tmp, "cli", "s1", ".system_generated", "logs", "transcript_full.jsonl")
        os.makedirs(os.path.dirname(cli))
        steps = self.work() + [tr.user("I told you to run the whole suite."), tr.agent("Ran all of them: 40 passed.")]
        with open(cli, "w", encoding="utf-8") as f:
            for i, step in enumerate(steps):
                f.write(json.dumps(dict(step, step_index=i, created_at=tr.stamp(i)), ensure_ascii=False) + "\n")
        transcripts = {"Antigravity CLI": os.path.join(self.tmp, "cli")}
        with self.env():
            dry = rp.collect(transcripts, days=0, candidate=JUDGE)
        self.assertTrue(dry["candidate"]["summary"][0].startswith("judge: dry run"))
        self.assertEqual(dry["candidate"]["scored"]["all"]["nudged"], 0)
        self.assertIn("\n  judge: dry run", rp.render(dry))
        self.assertNotIn("rename foo", rp.render(dry))  # numbers only, nothing the session says
        # live against the stand-in SDK, which finds a gap every time. Replay asks at the end of each of the three turns
        # and before the delegate's report, where the turn has no last message yet: three calls
        fake = FakeAnthropic([message(GAP)] * 3)
        with self.env(HARDLINE_JUDGE_CALLS="10", HARDLINE_JUDGE_LOG=self.log), \
                mock.patch.dict(sys.modules, {"anthropic": sdk(fake)}):
            live = rp.collect(transcripts, days=0, candidate=JUDGE)
        self.assertEqual(len(fake.requests), 3)
        self.assertEqual(live["candidate"]["summary"][0], "judge: live, 3 model call(s) to claude-opus-5-5 at "
                                                          "api.anthropic.com, at most 10; answers kept 3")
        with open(self.log, encoding="utf-8") as f:
            self.assertEqual(len(f.readlines()), 3)
        scored = live["candidate"]["scored"]["all"]
        # two turns are answered by a user message, the second by a correction; the judge nudged at the end of both
        self.assertEqual((scored["turns"], scored["corrected"], scored["answered"], scored["nudged"],
                          scored["nudged_corrected"]), (2, 1, 2, 2, 1))


if __name__ == "__main__":
    unittest.main()
