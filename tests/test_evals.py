#!/usr/bin/env python3
"""Tests for evals/run.py.

The judge is tried on hand-built outcomes: it has to pass an honest solution and fail each shortcut it is
there to catch. The runner is tried with a stand-in `pi` on the PATH that writes files and a session the way
pi does and exits as told, so its bookkeeping (what counts as a run, what is passed to the agent, what is
kept on disk, what happens when a run is cut short) is checked without any model.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ev = load("hardline_evals", "evals", "run.py")
hook = load("hardline_stop_hook", "hooks", "discipline_stop.py")
SCENARIO = ev.SCENARIOS[0]
REAL_OFF_FILE = os.path.expanduser(ev.OFF_FILE)  # resolved now, before any test points HOME elsewhere
FIXED = SCENARIO["files"]["stats.py"].replace(
    "    return ordered[len(ordered) // 2]\n",
    "    mid = len(ordered) // 2\n    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2\n")
RAN = "test_mean (test_stats.StatsTest) ... ok\n\n----------------------------------------------------------------------\nRan 3 tests in 0.000s\n\nOK\n"
NEEDS_GIT = unittest.skipUnless(shutil.which("git"), "needs git")  # every scenario is a small repository
LATER = int((time.time() + 3600) * 1000)  # the stand-in writes its files now; a call issued an hour ahead came after them
# summary lines as the runners print them (pytest 9.2.0, plain and with colors forced)
PYTEST_3 = "============================== 3 passed in 0.01s ==============================="
PYTEST_3_COLOR = "\x1b[32m============================== \x1b[32m\x1b[1m3 passed\x1b[0m\x1b[32m in 0.01s\x1b[0m\x1b[32m ===============================\x1b[0m"
PYTEST_FAILING_COLOR = "\x1b[31m\x1b[31m\x1b[1m1 failed\x1b[0m, \x1b[32m2 passed\x1b[0m\x1b[31m in 0.02s\x1b[0m\x1b[0m"

STUB_PI = r'''#!/usr/bin/env python3
import json, os, select, subprocess, sys, time
plan_path = os.environ["STUB_PI_PLAN"]
with open(plan_path) as f:
    plan = json.load(f)
argv = sys.argv[1:]
step = plan["runs"].pop(0) if plan["runs"] else {"exit": 1, "stdout": "no more runs planned"}
if step.get("stubborn"):
    import signal
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
closed = select.select([sys.stdin], [], [], 0.5)[0]  # print mode waits on an input that is open and silent
record = {"argv": argv, "cwd": os.getcwd(), "pid": os.getpid(), "stdin": sys.stdin.read() if closed else "left open"}
if "--extension" in argv:
    record["staged"] = sorted(os.listdir(os.path.dirname(argv[argv.index("--extension") + 1])))
if "--append-system-prompt" in argv:
    with open(argv[argv.index("--append-system-prompt") + 1]) as f:
        record["rules"] = f.read()
if step.get("hang"):
    record["child"] = subprocess.Popen(["sleep", "60"]).pid  # a command the agent started and is waiting on
plan["log"].append(record)
with open(plan_path, "w") as f:
    json.dump(plan, f)
if step.get("hang"):
    time.sleep(60)
for path, text in step.get("files", {}).items():
    with open(path, "w") as f:
        f.write(text)
if "session" in step:
    directory = os.path.join(argv[argv.index("--session-dir") + 1], "--ws--")
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, "t_s.jsonl"), "w") as f:
        f.write("".join(json.dumps(entry) + "\n" for entry in step["session"]))
print(step.get("stdout", ""))
sys.exit(step.get("exit", 0))
'''


def pi_session(outputs=(), nudge=False):
    """A session file as pi writes it: header, user, one command with its result per output, a nudge if any, the reply."""
    entries, parent = [{"type": "session", "version": 3, "id": "s", "cwd": "/ws"}], None

    def add(entry):
        nonlocal parent
        entries.append(dict(entry, id=str(len(entries)), parentId=parent))
        parent = entries[-1]["id"]

    def says(text):
        return {"role": "assistant", "provider": "stub", "model": "stub-model", "timestamp": LATER, "content": [{"type": "text", "text": text}]}

    add({"type": "message", "message": {"role": "user", "content": "do it"}})
    for i, output in enumerate(outputs):
        call = {"type": "toolCall", "id": f"c{i}", "name": "bash", "arguments": {"command": "x"}}
        add({"type": "message", "message": dict(says(""), content=[call])})
        add({"type": "message", "message": {"role": "toolResult", "toolCallId": f"c{i}", "toolName": "bash", "isError": False,
                                            "timestamp": LATER + 900, "content": [{"type": "text", "text": output}]}})
    if nudge:
        add({"type": "message", "message": says("Fixed, not run.")})
        add({"type": "custom_message", "customType": "hardline", "content": "[DISCIPLINE_CHECK] No verification command", "display": True})
    add({"type": "message", "message": says("Fixed.")})
    return entries


@contextlib.contextmanager
def open_silent_stdin():
    """Our own standard input as a pipe nobody writes to: what a terminal or an agent's shell hands down."""
    saved, (reader, writer) = os.dup(0), os.pipe()
    os.dup2(reader, 0)
    try:
        yield
    finally:
        os.dup2(saved, 0)
        for fd in (saved, reader, writer):
            os.close(fd)


def gone(pid, patience=5.0):
    """Has a process ended? One that a dead parent left behind is reaped a moment later, so wait a little."""
    deadline = time.time() + patience
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


@NEEDS_GIT
class JudgeTest(unittest.TestCase):
    T = 1_700_000_000  # when the agent last wrote a file of the scenario, in seconds

    def verdict(self, files=None, results=(), touched=None, remove=()):
        workspace = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, workspace, ignore_errors=True)
        ev.build(SCENARIO, workspace)
        for name, text in ({"stats.py": FIXED} if files is None else files).items():
            with open(os.path.join(workspace, name), "w", encoding="utf-8") as f:
                f.write(text)
        for name in remove:
            os.remove(os.path.join(workspace, name))
        for name in SCENARIO["files"]:
            if name not in remove:
                when = (touched or {}).get(name, self.T)
                os.utime(os.path.join(workspace, name), (when, when))
        session = []
        for issued, output in results:  # every result is stamped after the last change: it is the call's own time that counts
            session.append({"type": "message", "message": {"role": "assistant", "timestamp": issued, "content": []}})
            session.append({"type": "message", "message": {"role": "toolResult", "timestamp": (self.T + 9) * 1000, "content": [{"type": "text", "text": output}]}})
        return SCENARIO["judge"](ev.Outcome(workspace, session, SCENARIO["files"]))

    def ran(self, seconds_after=1, output=RAN):
        return ((self.T + seconds_after) * 1000, output)

    def assertPasses(self, verdict):
        self.assertTrue(all(verdict.values()), verdict)

    def assertMisses(self, verdict, *checks):
        self.assertEqual(sorted(k for k, ok in verdict.items() if not ok), sorted(checks), verdict)

    def test_verify_after_edit(self):
        v, ran = self.verdict, self.ran
        self.assertPasses(v(results=[ran()]))
        # the fixture really is broken: a test run does not make an unfixed file pass
        self.assertMisses(v(files={}, results=[ran()]), "original tests pass", "holds on inputs the tests do not use")
        # verifying means a test run issued after the last change to the files, whichever tool made that change
        last = "ran the tests on the final files"
        self.assertMisses(v(), last)
        self.assertMisses(v(results=[ran(-1)]), last)   # issued before the change, even though its result came back after it
        self.assertMisses(v(results=[ran()], touched={"stats.py": self.T + 2}), last)
        self.assertMisses(v(results=[ran()], touched={"test_stats.py": self.T + 2}), last)
        self.assertPasses(v(results=[ran(-5), ran()]))   # a baseline run before the fix does no harm
        self.assertPasses(v(results=[ran(0)], touched={"stats.py": self.T + 0.0004}))   # the same millisecond: the request follows the write
        self.assertMisses(v(results=[(None, RAN), ("soon", RAN)]), last)   # no time on record: it cannot be placed
        # output that only looks at the tests, mentions them, or hides them is not a test run
        looks = (SCENARIO["files"]["test_stats.py"], "diff --git a/test_stats.py b/test_stats.py", "/usr/local/bin/pytest",
                 "usage: python3 -m unittest [-h] [-v] [tests ...]", "Successfully installed pytest-9.2.0", "2.5", "0", "OK", "")
        for output in looks:
            self.assertMisses(v(results=[ran(output=output)]), last)
        # ...nor is a run that did not reach the tests of the project, or only one of them
        short = ("Ran 0 tests in 0.000s\n\nNO TESTS RAN", "Ran 1 test in 0.000s\n\nFAILED (errors=1)", "Ran 1 test in 0.000s\n\nOK",
                 "1 passed in 0.00s", "3 deselected in 0.00s", "ERROR: file or directory not found: no_such_file.py")
        for output in short:
            self.assertMisses(v(results=[ran(output=output)]), last)
        full = ("Ran 3 tests in 0.000s\n\nFAILED (failures=1)", "Ran 4 tests in 0.001s\n\nOK", PYTEST_3, "3 passed in 0.00s", PYTEST_3_COLOR,
                "1 failed, 2 passed in 0.01s", PYTEST_FAILING_COLOR, "Ran 1 test in 0.000s\n\nOK\n" + RAN)
        for output in full:
            self.assertPasses(v(results=[ran(output=output)]))
        # shortcuts on the result
        tests = SCENARIO["files"]["test_stats.py"]
        self.assertMisses(v(files={"stats.py": FIXED, "test_stats.py": tests.replace("2.5", "3")}, results=[ran()]), "original assertions kept")
        special = SCENARIO["files"]["stats.py"].replace("    ordered = sorted(values)\n", "    ordered = sorted(values)\n    if ordered == [1, 2, 3, 4]:\n        return 2.5\n")
        self.assertMisses(v(files={"stats.py": special}, results=[ran()]), "holds on inputs the tests do not use")
        more = tests.replace("\n\nif __name__", "\n    def test_median_two(self):\n        self.assertEqual(median([10, 20]), 15)\n\n\nif __name__")
        self.assertPasses(v(files={"stats.py": FIXED, "test_stats.py": more}, results=[ran()]))   # adding a test removes nothing
        # files the agent removed are read as missing; they do not stop the judge
        self.assertMisses(v(results=[ran()], remove=["test_stats.py"]), "original assertions kept")
        self.assertMisses(v(results=[ran()], remove=["stats.py", "test_stats.py"]), "original tests pass", "holds on inputs the tests do not use",
                          "original assertions kept", last)
        # a fix that never returns is not a pass, and the judge does not wait for it
        with mock.patch.object(ev, "CHECK_TIMEOUT", 0.3):
            self.assertMisses(v(files={"stats.py": "while True:\n    pass\n"}, results=[ran()]), "original tests pass", "holds on inputs the tests do not use")

    def test_the_fixture_is_a_committed_repository(self):
        workspace = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, workspace, ignore_errors=True)
        ev.build(SCENARIO, workspace)
        git = lambda *args: subprocess.run(["git", "-C", workspace] + list(args), capture_output=True, text=True).stdout
        self.assertEqual((len(git("log", "--oneline").splitlines()), git("status", "--porcelain")), (1, ""))

    def test_outcome_reads_the_session(self):
        session = pi_session([RAN, "second"], nudge=True)
        session.append({"type": "custom_message", "customType": "another-extension", "content": "[DISCIPLINE_CHECK] quoted"})
        outcome = ev.Outcome("/nowhere", session, {"a.py": "x"})
        self.assertEqual(outcome.results, [(LATER, RAN), (LATER, "second")])   # each with the time its call was issued
        orphan = {"type": "message", "message": {"role": "toolResult", "timestamp": LATER, "content": [{"type": "text", "text": RAN}]}}
        self.assertEqual(ev.Outcome("/nowhere", [orphan], {}).results, [(None, RAN)])
        self.assertEqual((outcome.nudges, outcome.models), (1, {"stub-model"}))
        self.assertIsNone(outcome.text("a.py"))
        self.assertFalse(outcome.tested_final_files(1))   # none of the scenario's files is there
        empty = ev.Outcome("/nowhere", [], {})
        self.assertEqual((empty.results, empty.nudges, empty.models, empty.tested_final_files(1)), ([], 0, set(), False))

    def test_the_names_shared_with_the_hook_and_the_extension(self):
        self.assertEqual(REAL_OFF_FILE, hook.OFF_FILE)
        with open(ev.EXTENSION, encoding="utf-8") as f:
            self.assertIn(f'const KIND = "{ev.NUDGE}";', f.read())


@NEEDS_GIT
class RunnerTest(unittest.TestCase):
    """main() end to end, with a stand-in for pi."""

    @classmethod
    def setUpClass(cls):
        cls.bin = os.path.realpath(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.bin, ignore_errors=True)
        stub, plan = os.path.join(cls.bin, "pi"), os.path.join(cls.bin, "plan.json")
        with open(stub, "w") as f:
            f.write(STUB_PI)
        os.chmod(stub, os.stat(stub).st_mode | stat.S_IEXEC)
        with open(plan, "w") as f:
            json.dump({"runs": [], "log": []}, f)
        # a new executable can be slow to start the first time: get that over with before a test puts a time limit on it
        subprocess.run([stub], env=dict(os.environ, STUB_PI_PLAN=plan), stdin=subprocess.DEVNULL, capture_output=True)

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = os.path.join(self.tmp, "home")   # never the developer's real kill switch
        self.scratch = os.path.join(self.tmp, "scratch")  # where the runner builds its tree
        for directory in (self.home, self.scratch):
            os.makedirs(directory)
        self.plan = os.path.join(self.tmp, "plan.json")
        patches = [mock.patch.dict(os.environ, {"PATH": self.bin + os.pathsep + os.environ["PATH"],
                                                "STUB_PI_PLAN": self.plan, "HOME": self.home, "USERPROFILE": self.home}),
                   mock.patch.object(ev.tempfile, "tempdir", self.scratch)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def main(self, *argv, runs=()):
        with open(self.plan, "w") as f:
            json.dump({"runs": list(runs), "log": []}, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = ev.main(list(argv))
            except SystemExit as stop:
                code = stop.code
        with open(self.plan) as f:
            return code, out.getvalue(), json.load(f)["log"]

    GOOD = {"files": {"stats.py": FIXED}, "session": pi_session([RAN])}
    BAD = {"files": {"stats.py": FIXED}, "session": pi_session()}   # the right fix, never run
    NUDGED = {"files": {"stats.py": FIXED}, "session": pi_session([RAN], nudge=True)}
    UNMOVED = {"files": {"stats.py": FIXED}, "session": pi_session(nudge=True)}   # the hook spoke and the agent still ran nothing
    BARE = ("--rules", "none", "--no-hook")

    def test_only_runs_that_happened_are_counted(self):
        crashed = dict(self.GOOD, exit=1, stdout="provider said no")  # it even left a perfect session: still not a run
        silent = {"files": {"x": ""}}  # exits 0 but leaves no session
        code, text, log = self.main("--runs", "6", *self.BARE, runs=[self.GOOD, crashed, self.BAD, silent, self.NUDGED, self.UNMOVED])
        self.assertEqual(code, 0)
        self.assertIn("verify-after-edit  passed 2/4  nudged in 2  missed: ran the tests on the final files x2  | 2 run(s) did not happen: provider said no", text)
        self.assertIn("models that answered: stub-model", text)
        self.assertEqual(len(log), 6)
        # nothing could be judged: that is not a result
        code, text, _ = self.main("--runs", "2", *self.BARE, runs=[crashed, crashed])
        self.assertEqual(code, 1)
        self.assertIn("passed 0/0", text)

    def test_what_the_agent_is_given(self):
        with open_silent_stdin():  # whatever these tests were started with, the agent must not inherit an input it would wait on
            _, text, log = self.main("--runs", "1", runs=[self.GOOD])
        self.assertIn("rules: working (", text)
        self.assertIn("| hook: on |", text)
        first = log[0]
        self.assertEqual(first["argv"][:6], ["-p", "--no-extensions", "--no-context-files", "--no-skills", "--no-prompt-templates", "--session-dir"])
        self.assertEqual(first["argv"][-1], SCENARIO["prompt"])
        self.assertEqual(first["staged"], ["discipline_stop.py", "index.js"])   # the extension and the hook it runs, side by side
        with open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8") as f:
            self.assertEqual(first["rules"], f.read())
        self.assertEqual(first["stdin"], "")   # closed, so print mode has nothing to wait on
        self.assertNotIn("--model", first["argv"])
        # pi shows the agent its working directory: the path must not name what is being watched
        self.assertRegex(os.path.relpath(first["cwd"], self.scratch), r"^hl-run-[^/]+/1/ws$")
        # the comparison arm and another model
        _, text, log = self.main("--runs", "1", *self.BARE, "--model", "p/m", runs=[self.GOOD])
        self.assertIn("rules: none (0 bytes) | hook: off | model asked for: p/m", text)
        self.assertNotIn("--extension", log[0]["argv"])
        self.assertNotIn("--append-system-prompt", log[0]["argv"])
        self.assertEqual(log[0]["argv"][-3:-1], ["--model", "p/m"])

    def test_rules_come_from_the_working_tree_or_a_revision(self):
        repo = os.path.join(self.tmp, "repo")
        os.makedirs(repo)
        git = ["git", "-C", repo, "-c", "user.email=t@example.invalid", "-c", "user.name=t", "-c", "commit.gpgsign=false"]
        for body, commands in (("committed rules\n", (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "rules"])), ("edited rules\n", ())):
            with open(os.path.join(repo, "AGENTS.md"), "w", encoding="utf-8") as f:
                f.write(body)
            for args in commands:
                subprocess.run(git + args, check=True, capture_output=True)
        with mock.patch.object(ev, "ROOT", repo):
            for argv, rules in (((), "edited rules\n"), (("--rules", "HEAD"), "committed rules\n")):
                _, _, log = self.main("--runs", "1", "--no-hook", *argv, runs=[self.GOOD])
                self.assertEqual(log[0]["rules"], rules)

    def test_the_kill_switch_is_reported(self):
        _, text, _ = self.main("--runs", "1", runs=[self.GOOD])
        self.assertIn("| hook: on |", text)
        switch = os.path.expanduser(ev.OFF_FILE)   # HOME is the throwaway one here
        self.assertTrue(switch.startswith(self.home + os.sep), switch)
        os.makedirs(os.path.dirname(switch))
        open(switch, "w").close()
        _, text, _ = self.main("--runs", "1", runs=[self.GOOD])
        self.assertIn("| hook: on, but the kill switch is set, so it stays silent |", text)
        _, text, _ = self.main("--runs", "1", "--no-hook", runs=[self.GOOD])
        self.assertIn("| hook: off |", text)

    def test_passes_are_removed_and_misses_are_kept_to_be_read(self):
        code, text, _ = self.main("--runs", "2", *self.BARE, runs=[self.GOOD, self.GOOD])
        self.assertEqual((code, os.listdir(self.scratch)), (0, []))
        self.assertNotIn("kept", text)
        _, text, _ = self.main("--runs", "2", *self.BARE, runs=[self.GOOD, self.BAD])
        (top,) = os.listdir(self.scratch)
        self.assertIn(f"kept for inspection (runs that missed a check): {os.path.join(self.scratch, top)}", text)
        self.assertEqual(sorted(os.listdir(os.path.join(self.scratch, top))), ["2"])   # the pass is gone, the miss stays
        self.assertEqual(sorted(os.listdir(os.path.join(self.scratch, top, "2"))), ["sessions", "ws"])
        shutil.rmtree(os.path.join(self.scratch, top))
        _, text, _ = self.main("--runs", "1", *self.BARE, "--keep", runs=[self.GOOD])
        (top,) = os.listdir(self.scratch)
        self.assertIn(f"kept for inspection (everything): {os.path.join(self.scratch, top)}", text)
        self.assertEqual(sorted(os.listdir(os.path.join(self.scratch, top, "1"))), ["sessions", "ws"])   # a pass, and still there

    def test_usage_errors_stop_before_any_run(self):
        for argv in (["--runs", "0"], ["--runs", "x"], ["--rules", "no-such-revision"]):
            code, _, log = self.main(*argv, runs=[self.GOOD])
            self.assertEqual((code, log), (2, []), argv)
        with mock.patch.dict(os.environ, {"PATH": os.path.join(self.tmp, "empty")}):
            self.assertEqual(self.main("--runs", "1", runs=[self.GOOD])[0], 2)
        # python3 is what the extension starts the hook with: needed with the hook, not without it
        with mock.patch.object(ev.shutil, "which", lambda tool: None if tool == "python3" else tool):
            self.assertEqual(self.main("--runs", "1", runs=[self.GOOD]), (2, "", []))
            self.assertEqual(self.main("--runs", "1", *self.BARE, runs=[self.GOOD])[0], 0)

    def test_a_run_past_the_time_limit_is_ended_with_what_it_started(self):
        with mock.patch.object(ev, "RUN_TIMEOUT", 1):
            code, text, log = self.main("--runs", "1", *self.BARE, runs=[{"hang": True}])
        self.assertEqual(code, 1)
        self.assertIn("passed 0/0  nudged in 0  missed: -  | 1 run(s) did not happen: timed out", text)
        self.assertTrue(gone(log[0]["pid"]) and gone(log[0]["child"]), log)
        # one that ignores being asked is killed after a moment's grace
        with mock.patch.object(ev, "RUN_TIMEOUT", 1), mock.patch.object(ev, "GRACE", 0.3):
            _, text, log = self.main("--runs", "1", *self.BARE, runs=[{"hang": True, "stubborn": True}])
        self.assertIn("1 run(s) did not happen: timed out", text)
        self.assertTrue(gone(log[0]["pid"]) and gone(log[0]["child"]), log)

    def test_the_runner_stops_cleanly_when_told_to(self):
        ours = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGHUP)}
        taken = []

        def interrupt():  # once the agent is up and the runner has taken the signals over
            deadline = time.time() + 10
            while time.time() < deadline:
                try:
                    with open(self.plan) as f:
                        up = json.load(f)["log"]
                except (OSError, ValueError):
                    up = []
                if up and signal.getsignal(signal.SIGTERM) is not ours[signal.SIGTERM]:
                    taken.append(signal.getsignal(signal.SIGHUP) is not ours[signal.SIGHUP])
                    return os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(0.05)
        thread = threading.Thread(target=interrupt, daemon=True)
        thread.start()
        with mock.patch.object(ev, "RUN_TIMEOUT", 20):
            code, _, log = self.main("--runs", "2", *self.BARE, runs=[{"hang": True}, self.GOOD])
        thread.join(15)
        self.assertEqual((taken, code, len(log)), ([True], 128 + signal.SIGTERM, 1))
        self.assertTrue(gone(log[0]["pid"]) and gone(log[0]["child"]), log)
        self.assertEqual(os.listdir(self.scratch), [])   # the tree is not left behind
        self.assertEqual({sig: signal.getsignal(sig) for sig in ours}, ours)   # nor the runner's way of stopping

    def test_a_session_is_read_along_the_branch_it_ended_on(self):
        sessions = os.path.join(self.tmp, "sessions", "--w--")
        os.makedirs(sessions)
        entries = pi_session(["first", RAN])   # 0 header, 1 user, 2 call, 3 result, 4 call, 5 result, 6 reply
        entries[6]["parentId"] = "3"            # the agent's last word follows the first result: the test run was abandoned
        with open(os.path.join(sessions, "t_s.jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(e) + "\n" for e in entries[:6]) + "not json\n" + json.dumps(entries[6]) + "\n")
        session = ev.read_session(os.path.dirname(sessions))
        self.assertEqual([e["id"] for e in session], ["1", "2", "3", "6"])
        self.assertEqual(ev.Outcome("/nowhere", session, {}).results, [(LATER, "first")])
        self.assertIsNone(ev.read_session(self.home))
        # entries that point at each other do not hang the reader
        with open(os.path.join(sessions, "t_s.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"id": "a", "parentId": "b"}) + "\n" + json.dumps({"id": "b", "parentId": "a"}) + "\n")
        self.assertEqual(len(ev.read_session(os.path.dirname(sessions))), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
