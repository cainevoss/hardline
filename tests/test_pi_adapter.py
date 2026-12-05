#!/usr/bin/env python3
"""Tests for pi/hardline/index.js, the pi side of the Stop hook.

Session entries use the shapes pi writes: a `message` entry holds a user, assistant or toolResult
message, an assistant message carries `toolCall` blocks with `arguments`, a tool result may record
`nestedCalls`, and a nudge comes back as a `custom_message` entry. Node loads the extension with a
plain require and a stub in place of pi (pi's own loader takes the same file), from a directory laid
out like an install: index.js with discipline_stop.py beside it. The handler runs the real hook script
with whichever `python3` is first on the PATH.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTENSION = os.path.join(ROOT, "pi", "hardline", "index.js")
HOOK = os.path.join(ROOT, "hooks", "discipline_stop.py")
NODE = shutil.which("node")

DRIVER = r"""
const extension = require(process.argv[1]);
const input = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
const print = (value) => console.log(JSON.stringify(value === undefined ? null : value));
if (input.steps) {
  print(extension.toSteps(input.entries));
} else if (input.timeoutMs) {
  extension.runHook({}, input.timeoutMs).then(print);
} else {
  let handler;
  extension({ on: (name, fn) => { if (name === "agent_before_settle") handler = fn; } });
  const getBranch = () => { if (input.unreadable) throw new Error("session is unreadable"); return input.entries; };
  const sessionManager = { getSessionFile: () => input.sessionFile || undefined, getBranch };
  handler({ entries: input.pending, outcome: input.outcome }, { cwd: input.cwd, sessionManager }).then(print);
}
"""


def body(n, tag="x"):
    return "".join(f"{tag}{i} = {i}\n" for i in range(n))


def user(text):
    return {"type": "message", "message": {"role": "user", "content": [{"type": "text", "text": text}], "timestamp": 0}}


def assistant(text="", calls=()):
    content = ([{"type": "text", "text": text}] if text else []) + [
        {"type": "toolCall", "id": call_id, "name": name, "arguments": arguments} for call_id, name, arguments in calls]
    return {"type": "message", "message": {"role": "assistant", "content": content, "provider": "p", "model": "m",
                                           "stopReason": "toolUse" if calls else "stop", "timestamp": 0}}


def result(call_id, tool, text="ok", failed=False, nested=None):
    message = {"role": "toolResult", "toolCallId": call_id, "toolName": tool, "isError": failed,
               "content": [{"type": "text", "text": text}], "timestamp": 0}
    if nested is not None:
        message["nestedCalls"] = {"complete": True, "calls": [
            {"id": f"{call_id}.{i}", "name": name, "arguments": arguments, "status": status} for i, (name, arguments, status) in enumerate(nested)]}
    return {"type": "message", "message": message}


def nudge(text):
    return {"type": "custom_message", "customType": "hardline", "content": text, "display": True}


@unittest.skipUnless(NODE, "needs Node.js, which pi itself runs on")
class PiAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        self.home = os.path.join(self.tmp, "home")
        self.scratch = os.path.join(self.tmp, "tmpdir")  # where the extension keeps its transcript while the hook reads it
        self.installed = os.path.join(self.home, ".pi", "agent", "extensions", "hardline")
        for d in (self.repo, self.scratch, self.installed):
            os.makedirs(d)
        shutil.copy(EXTENSION, self.installed)
        shutil.copy(HOOK, self.installed)

    def p(self, name):
        return os.path.join(self.repo, name)

    def edit(self, call_id, name, changed=8):
        edits = [{"oldText": body(changed, "old"), "newText": body(changed, "new")}]
        return (call_id, "edit", {"path": self.p(name), "edits": edits})

    def node(self, payload):
        env = dict(os.environ, HOME=self.home, USERPROFILE=self.home, TMPDIR=self.scratch, TMP=self.scratch, TEMP=self.scratch)
        r = subprocess.run([NODE, "-e", DRIVER, os.path.join(self.installed, "index.js")], input=json.dumps(payload).encode("utf-8"),
                           capture_output=True, env=env, cwd=self.tmp, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(os.listdir(self.scratch), [], "the extension left its transcript behind")
        return json.loads(r.stdout.decode("utf-8"))

    def steps(self, entries):
        return self.node({"steps": True, "entries": entries})

    def settle(self, entries, session_file="/sessions/s.jsonl", **extra):
        return self.node(dict({"entries": entries, "cwd": self.repo, "sessionFile": session_file, "outcome": "completed"}, **extra))

    def assertNudged(self, outcome, *needles):
        self.assertIsNotNone(outcome)
        self.assertIs(outcome["continue"], True)
        message = outcome["entries"][-1]
        self.assertEqual({k: message[k] for k in ("type", "customType", "display")},
                         {"type": "custom_message", "customType": "hardline", "display": True})
        self.assertTrue(message["content"].startswith("[DISCIPLINE_CHECK] "), message["content"])
        for needle in needles:
            self.assertIn(needle, message["content"])
        return message

    # ---- the mapping ----

    def test_tool_calls_become_the_calls_the_hook_reads(self):
        calls = [
            ("edit", {"path": "a.py", "edits": [{"oldText": "a", "newText": "b"}, {"oldText": "c", "newText": "d"}]}),
            ("edit", {"path": "d.py", "oldText": "old", "newText": "new"}),  # the older single-edit form
            ("write", {"path": "b.py", "content": "x = 1\n"}),
            ("read", {"path": "c.py", "offset": 1, "limit": 5}),
            ("bash", {"command": "pytest -q", "timeout": 60}),
            # tools that extensions add are told apart by their arguments
            ("bg_run", {"command": "npm test", "name": "tests"}),
            ("grep", {"pattern": "retries", "path": "src"}),
            ("find", {"pattern": "*.py"}),
            ("codemode", {"code": "await tools.bash({ command: 'pytest -q' })"}),
            ("read_symbol", {"path": "src/quota.py", "symbol": "limit"}),
            ("subagent", {"agent": "reviewer", "task": "inspect the diff"}),
            ("subagent", {"tasks": [{"agent": "scout", "task": "a"}, {"agent": "reviewer", "task": "b"}]}),
            ("subagent", {"chain": [{"agent": "planner"}, {"agent": "worker"}]}),
            ("bg_delegate", {"name": "reviewer", "task": "inspect the diff"}),
            ("subagent", {"action": "list"}),
            ("todo", {"action": "list"}),
            ("odd", None),
        ]
        entries = [user("do it"), assistant("Working.", calls=[(f"c{i}", n, a) for i, (n, a) in enumerate(calls)])]
        entries += [result(f"c{i}", n, f"out {i}") for i, (n, _) in enumerate(calls)] + [assistant("Done.")]
        steps = self.steps(entries)
        self.assertEqual([s["type"] for s in steps], ["USER_INPUT", "PLANNER_RESPONSE"] + ["GENERIC"] * len(calls) + ["PLANNER_RESPONSE"])
        self.assertEqual((steps[0]["content"], steps[1]["content"]), ("do it", "Working."))
        self.assertEqual(steps[1]["tool_calls"], [
            {"name": "edit_file", "args": {"Path": "a.py", "Edits": [{"Target": "a", "Replacement": "b"}, {"Target": "c", "Replacement": "d"}]}},
            {"name": "edit_file", "args": {"Path": "d.py", "Edits": [{"Target": "old", "Replacement": "new"}]}},
            {"name": "write_file", "args": {"Path": "b.py", "Content": "x = 1\n"}},
            {"name": "read_file", "args": {"Path": "c.py"}},
            {"name": "run_command", "args": {"CommandLine": "pytest -q"}},
            {"name": "run_command", "args": {"CommandLine": "npm test"}},
            # look-ups: what they print is first-hand, but they are not runs
            {"name": "grep_search", "args": {"Query": "retries", "SearchPath": "src"}},
            {"name": "grep_search", "args": {"Query": "*.py", "SearchPath": ""}},
            {"name": "grep_search", "args": {"Query": "await tools.bash({ command: 'pytest -q' })", "SearchPath": ""}},
            {"name": "read_file", "args": {"Path": "src/quota.py"}},
            {"name": "invoke_subagent", "args": {"TypeName": "reviewer", "Role": ""}},
            {"name": "invoke_subagent", "args": {"TypeName": "scout reviewer", "Role": ""}},
            {"name": "invoke_subagent", "args": {"TypeName": "planner worker", "Role": ""}},
            {"name": "invoke_subagent", "args": {"TypeName": "reviewer", "Role": ""}},
            {"name": "subagent", "args": {"action": "list"}},
            {"name": "todo", "args": {"action": "list"}},
            {"name": "odd", "args": {}},
        ])
        self.assertEqual([s["content"] for s in steps[2:-1]], [f"out {i}" for i in range(len(calls))])
        self.assertEqual(steps[-1], {"type": "PLANNER_RESPONSE", "content": "Done."})

    def test_results_follow_their_calls_whatever_order_they_arrived_in(self):
        entries = [user("look"), assistant(calls=[("r", "read", {"path": "a.py"}), ("b", "bash", {"command": "rg -n x"})]),
                   result("b", "bash", "bash output"), result("r", "read", "read output"), assistant("Seen.")]
        self.assertEqual([s.get("content") for s in self.steps(entries)[2:4]], ["read output", "bash output"])
        # a result that never arrived leaves its place empty instead of shifting the others
        entries.pop(3)
        self.assertEqual([s.get("content") for s in self.steps(entries)[2:4]], ["", "bash output"])

    def test_calls_a_tool_made_on_its_own_are_followed(self):
        script = ("s", "codemode", {"code": "edit(...); bash(...)"})
        nested = [("edit", {"path": self.p("a.py"), "edits": [{"oldText": body(8, "old"), "newText": body(8, "new")}]}, "ok"),
                  ("edit", {"path": self.p("b.py"), "edits": [{"oldText": body(400, "old"), "newText": body(400, "new")}]}, "error"),
                  ("bash", {"command": "pytest -q"}, "ok")]
        entries = [user("update"), assistant(calls=[script]), result("s", "codemode", "script output", nested=nested), assistant("Done.")]
        steps = self.steps(entries)
        self.assertEqual([c["name"] for c in steps[1]["tool_calls"]], ["grep_search", "edit_file", "run_command"])  # the failed edit is gone
        self.assertEqual([s["content"] for s in steps[2:5]], ["script output", "", ""])
        self.assertIsNone(self.settle(entries))  # edited and then tested, both inside the script
        untested = [user("update"), assistant(calls=[script]), result("s", "codemode", "script output", nested=nested[:1]), assistant("Done.")]
        self.assertNudged(self.settle(untested), "No verification command")
        # a script that runs no command is not a verification of an edit made before it
        looked = [user("update"), assistant(calls=[self.edit("e", "a.py")]), result("e", "edit"),
                  assistant(calls=[script]), result("s", "codemode", "a.py: 8 lines", nested=[("read", {"path": self.p("a.py")}, "ok")]), assistant("Done.")]
        self.assertNudged(self.settle(looked), "No verification command")

    def test_other_entries_and_plain_text_content_are_handled(self):
        entries = [{"type": "session", "version": 3, "id": "s", "cwd": "/x"}, {"type": "model_change", "provider": "p", "modelId": "m"},
                   {"type": "message", "message": {"role": "system", "content": "system prompt"}},
                   {"type": "message", "message": {"role": "user", "content": "plain text"}},
                   {"type": "custom", "customType": "todo-state", "data": {"n": 1}},
                   {"type": "custom_message", "customType": "background-task-notification", "content": "task finished", "display": True},
                   {"type": "message", "message": {"role": "bashExecution", "command": "ls", "output": "a.py"}},
                   assistant("Hello."), nudge("[DISCIPLINE_CHECK] something"), None]
        self.assertEqual(self.steps(entries), [{"type": "USER_INPUT", "content": "plain text"}, {"type": "PLANNER_RESPONSE", "content": "Hello."},
                                               {"type": "SYSTEM_MESSAGE", "content": "[DISCIPLINE_CHECK] something"}])
        self.assertEqual(self.steps(None), [])

    # ---- the handler, through the real hook script ----

    def test_unverified_edit_is_nudged_once(self):
        turn = [user("update a.py"), assistant(calls=[self.edit("c1", "a.py")]), result("c1", "edit"), assistant("Updated a.py.")]
        message = self.assertNudged(self.settle(turn), "No verification command")
        self.assertNotIn("major threshold", message["content"])
        # the nudge is now part of the session: the same turn is not nudged again
        self.assertIsNone(self.settle(turn + [message, assistant("Still not verified.")]))
        # ...but only this extension's own message counts, not another one quoting the tag
        quoting = {"type": "custom_message", "customType": "background-task-notification", "display": True, "content": message["content"]}
        self.assertNudged(self.settle(turn + [quoting, assistant("Still not verified.")]), "No verification command")
        # a new user turn is judged on its own
        again = turn + [message, assistant("Noted."), user("now b.py"), assistant(calls=[self.edit("c2", "b.py")]),
                        result("c2", "edit"), assistant("Updated b.py.")]
        self.assertNudged(self.settle(again), "No verification command")

    def test_it_speaks_once_per_boundary_and_keeps_what_others_proposed(self):
        turn = [user("update"), assistant(calls=[self.edit("c1", "a.py")]), result("c1", "edit"), assistant("Updated.")]
        other = {"type": "custom", "customType": "someone-else", "data": 1}
        outcome = self.settle(turn, pending=[other])
        self.assertNudged(outcome)
        self.assertEqual(outcome["entries"][0], other)
        self.assertEqual(len(outcome["entries"]), 2)
        self.assertNudged(self.settle(turn, pending=None))  # no entries proposed at all
        # a second loaded copy sees the first one's nudge among the proposed entries and stays quiet
        self.assertIsNone(self.settle(turn, pending=[nudge("[DISCIPLINE_CHECK] from the other copy")]))

    def test_only_a_completed_run_is_judged(self):
        turn = [user("update"), assistant(calls=[self.edit("c1", "a.py")]), result("c1", "edit"), assistant("Updated.")]
        self.assertNudged(self.settle(turn, outcome="completed"))
        for outcome in ("error", "aborted"):
            self.assertIsNone(self.settle(turn, outcome=outcome), outcome)

    def test_verified_work_and_plain_answers_pass_silently(self):
        verified = [user("update"), assistant(calls=[self.edit("c1", "a.py")]), result("c1", "edit"),
                    assistant(calls=[("c2", "bash", {"command": "pytest -q"})]), result("c2", "bash", "1 passed"), assistant("Done.")]
        self.assertIsNone(self.settle(verified))
        self.assertIsNone(self.settle([user("what does a.py do?"), assistant("It adds numbers.")]))
        # searching after the edit runs nothing, so it verifies nothing
        searched_only = verified[:3] + [assistant(calls=[("c2", "ffgrep", {"pattern": "def ", "path": "."})]),
                                        result("c2", "ffgrep", "a.py:1: def add(a, b):"), assistant("Looks right.")]
        self.assertNudged(self.settle(searched_only), "No verification command")
        # a command run through an extension's tool counts like one run through bash
        through_extension = verified[:3] + [assistant(calls=[("c2", "bg_run", {"command": "npm test", "name": "t"})]),
                                            result("c2", "bg_run", "started"), assistant("Running.")]
        self.assertIsNone(self.settle(through_extension))

    def test_an_edit_that_failed_is_not_a_change(self):
        big = [(f"e{i}", "edit", {"path": self.p("a.py"), "edits": [{"oldText": body(80, "old"), "newText": body(80, "new")}]}) for i in range(4)]
        rejected = [user("rewrite"), assistant(calls=big), *[result(f"e{i}", "edit", "no match", failed=True) for i in range(4)],
                    assistant("Could not apply it.")]
        self.assertIsNone(self.settle(rejected))
        applied = rejected[:2] + [result(f"e{i}", "edit") for i in range(4)] + [assistant("Applied.")]
        self.assertNudged(self.settle(applied), "No verification command", "major threshold (1 files / ~320 lines)")

    def test_major_change_needs_a_subagent_named_as_reviewer(self):
        four = [self.edit(f"e{i}", name) for i, name in enumerate(("a.py", "b.py", "c.py", "d.py"))]
        def turn(tool, arguments):
            return [user("refactor"), assistant(calls=four), *[result(f"e{i}", "edit") for i in range(4)],
                    assistant(calls=[("t", "bash", {"command": "pytest -q"})]), result("t", "bash", "4 passed"),
                    assistant(calls=[("s", tool, arguments)]), result("s", tool, "report"), assistant("Done.")]
        for tool, arguments in (("subagent", {"agent": "reviewer", "task": "check it"}), ("bg_delegate", {"name": "code-reviewer", "task": "check it"})):
            reviewed = self.assertNudged(self.settle(turn(tool, arguments)), "challenge it once before you finish")
            self.assertNotIn("major threshold", reviewed["content"], tool)
        # the agent's name decides, not the wording of the task
        self.assertNudged(self.settle(turn("subagent", {"agent": "worker", "task": "review the diff"})), "major threshold (4 files", "challenge it once")

    def test_second_hand_citation_from_a_subagent_is_nudged(self):
        def turn(*middle):
            return [user("audit"), assistant(calls=[("s", "subagent", {"agent": "scout", "task": "find it"})]),
                    result("s", "subagent", "quota.py:12 caps it"), *middle, assistant("See `quota.py:12`.")]
        self.assertNudged(self.settle(turn()), "(quota.py)")
        opened = [assistant(calls=[("r", "read", {"path": self.p("src/quota.py")})]), result("r", "read")]
        self.assertIsNone(self.settle(turn(*opened)))
        # a hit from a search tool is first-hand, like one from grep in a shell
        searched = [assistant(calls=[("g", "grep", {"pattern": "retries", "path": "."})]), result("g", "grep", "src/quota.py:12: retries = 5")]
        self.assertIsNone(self.settle(turn(*searched)))
        elsewhere = [assistant(calls=[("g", "grep", {"pattern": "retries", "path": "."})]), result("g", "grep", "src/other.py:3: retries = 1")]
        self.assertNudged(self.settle(turn(*elsewhere)), "(quota.py)")
        pointed = [assistant(calls=[("g", "grep", {"pattern": "x", "path": "src/quota.py"})]), result("g", "grep", "no matches")]
        self.assertIsNone(self.settle(turn(*pointed)))  # pointed at the file by name, like a command naming it
        printed = [assistant(calls=[("s2", "codemode", {"code": "print(search())"})]), result("s2", "codemode", "src/quota.py:12: retries = 5")]
        self.assertIsNone(self.settle(turn(*printed)))  # a script's own output is first-hand as well
        # listing or managing agents delegates nothing
        listing = [user("audit"), assistant(calls=[("s", "subagent", {"action": "list"})]), result("s", "subagent", "scout, reviewer"),
                   assistant("See `quota.py:12`.")]
        self.assertIsNone(self.settle(listing))

    @unittest.skipUnless(os.path.isdir("/tmp"), "needs a /tmp directory")
    def test_the_working_directory_reaches_the_hook(self):
        workspace = tempfile.mkdtemp(dir="/tmp")  # the hook ignores files under /tmp unless the workspace itself is there
        self.addCleanup(shutil.rmtree, workspace, ignore_errors=True)
        call = ("c1", "write", {"path": os.path.join(workspace, "a.py"), "content": body(40)})
        turn = [user("write it"), assistant(calls=[call]), result("c1", "write"), assistant("Written.")]
        self.assertIsNone(self.settle(turn))
        self.assertNudged(self.settle(turn, cwd=workspace), "No verification command")

    def test_it_stays_out_and_fails_open(self):
        turn = [user("update"), assistant(calls=[self.edit("c1", "a.py")]), result("c1", "edit"), assistant("Updated.")]
        self.assertNudged(self.settle(turn))
        # an unsaved child run (how subagents are usually started) is left alone
        self.assertIsNone(self.settle(turn, session_file=""))
        # a session that cannot be read is no reason to stop the agent
        self.assertIsNone(self.settle(turn, unreadable=True))
        # the kill switch is the hook's own
        switch = os.path.join(self.home, ".gemini", "config", "DISCIPLINE_HOOK_OFF")
        os.makedirs(os.path.dirname(switch))
        open(switch, "w").close()
        self.assertIsNone(self.settle(turn))
        os.remove(switch)
        # a hook that prints nonsense, crashes or is missing means no nudge
        script = os.path.join(self.installed, "discipline_stop.py")
        for broken in ("print('not json')", "raise SystemExit(3)", "import sys; sys.stdout.write('[1, 2]')", "print('null')"):
            with open(script, "w") as f:
                f.write(broken + "\n")
            self.assertIsNone(self.settle(turn), broken)
        os.remove(script)
        self.assertIsNone(self.settle(turn))
        # with no script beside it, the one installed for Antigravity is used
        shutil.copy(HOOK, os.path.join(self.home, ".gemini", "config"))
        self.assertNudged(self.settle(turn), "No verification command")

    def test_a_hook_that_hangs_is_cut_off(self):
        with open(os.path.join(self.installed, "discipline_stop.py"), "w") as f:
            f.write("import time\ntime.sleep(30)\nprint('{}')\n")
        started = time.time()
        self.assertEqual(self.node({"timeoutMs": 300}), {})
        self.assertLess(time.time() - started, 10)

    def test_extension_registers_only_the_settle_boundary(self):
        probe = ("const names = []; require(process.argv[1])({ on: (name) => names.push(name) }); "
                 "console.log(JSON.stringify(names));")
        r = subprocess.run([NODE, "-e", probe, os.path.join(self.installed, "index.js")], capture_output=True, timeout=60)
        self.assertEqual(json.loads(r.stdout.decode("utf-8")), ["agent_before_settle"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
