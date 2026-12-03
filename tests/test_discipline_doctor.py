#!/usr/bin/env python3
"""Unit tests for hooks/discipline_doctor.py.

Every test runs against a throwaway home directory laid out like a real install
(~/.gemini/config with the repo's hooks, and a T3 Code profile tree), so nothing
on the developer's machine is read or changed.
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

HOOKS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks")
spec = importlib.util.spec_from_file_location("discipline_doctor", os.path.join(HOOKS_DIR, "discipline_doctor.py"))
dd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dd)

SHARED = ["hooks.json", "discipline_doctor.py", "discipline_stop.py"]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


REGISTERED = json.loads(read(os.path.join(HOOKS_DIR, "hooks.json")))
(SESSION_START_COMMAND,) = dd.commands(REGISTERED, "SessionStart")  # what Antigravity is told to run


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.config = os.path.join(self.home, ".gemini", "config")
        os.makedirs(self.config)
        for name in SHARED:
            shutil.copy(os.path.join(HOOKS_DIR, name), self.config)
        self.t3 = os.path.join(self.home, ".t3", "userdata", "providers", "antigravity")
        fake = dict(
            CONFIG_DIR=self.config,
            OFF_FILE=os.path.join(self.config, "DISCIPLINE_HOOK_OFF"),
            T3_PROFILES=os.path.join(self.t3, "*", "config"),
            TRANSCRIPTS={"Antigravity CLI": os.path.join(self.home, ".gemini", "antigravity-cli", "brain"),
                         "T3 Code": os.path.join(self.t3, "*", "antigravity-acp", "brain")},
        )
        for key, value in fake.items():  # point the module at the throwaway home
            self.addCleanup(setattr, dd, key, getattr(dd, key))
            setattr(dd, key, value)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home})  # and every child process too
        env.start()
        self.addCleanup(env.stop)

    def profile(self, name="ac0a3dfd6dddb209"):
        d = os.path.join(self.t3, name, "config")
        write(os.path.join(d, "config.json"), '{"plugins": {}}')
        return d

    def set_hooks(self, hooks):
        write(os.path.join(self.config, "hooks.json"), hooks if isinstance(hooks, str) else json.dumps(hooks))

    def stop_hook(self, command):
        return {"discipline-stop": {"Stop": [{"type": "command", "command": command}]}}

    def session_start(self, stdin='{"hookEventName": "SessionStart", "conversationId": "c", "rootConversationId": "c"}', extra=""):
        """The real entry point: the registered command, run from the config dir as the hook runner does."""
        r = subprocess.run(SESSION_START_COMMAND + extra, shell=True, cwd=self.config, input=stdin.encode("utf-8"),
                           capture_output=True, timeout=30)
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        return json.loads(r.stdout.decode("utf-8"))

    def shown_to_user(self, result):
        # errorMessage is the one step type shown to the user and withheld from the model
        self.assertEqual(list(result), ["injectSteps"])
        (step,) = result["injectSteps"]
        self.assertEqual(list(step), ["errorMessage"])
        self.assertEqual(list(step["errorMessage"]), ["userMessage"])
        return step["errorMessage"]["userMessage"]

    def report(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = dd.main(list(argv))
        return code, out.getvalue()

    # ---- registration ----

    def test_hooks_json_registers_both_hooks_on_real_events(self):
        self.assertEqual(dd.commands(REGISTERED, "Stop"), ["python3 ./discipline_stop.py"])
        self.assertEqual(SESSION_START_COMMAND, "python3 ./discipline_doctor.py --hook")
        self.assertEqual(sorted(event for hook in REGISTERED.values() for event in hook), ["SessionStart", "Stop"])
        self.assertEqual(dd.shared_files(REGISTERED), SHARED)
        on_another_event = {"x": {"SessionStart": [{"command": "python3 ./discipline_stop.py"}]}}
        self.assertEqual(dd.stop_command(on_another_event), "", "only a Stop registration runs the Stop hook")

    # ---- SessionStart: silent when healthy, one user-only line otherwise ----

    def test_healthy_install_is_silent(self):
        self.assertEqual(self.session_start(), {})
        self.profile()
        self.assertEqual(dd.fix_t3()[1], [])
        self.assertEqual(self.session_start(), {})
        self.assertEqual(self.report()[0], 0)

    def test_missing_hook_script_is_shown_to_the_user_only(self):
        os.remove(os.path.join(self.config, "discipline_stop.py"))
        self.assertEqual(self.shown_to_user(self.session_start()), "hardline: discipline_stop.py is missing, so the Stop hook cannot run.")
        code, text = self.report()
        self.assertEqual(code, 1)
        self.assertIn("[!!] discipline_stop.py is missing: " + os.path.join(self.config, "discipline_stop.py"), text)

    def test_your_own_choices_are_not_nagged_about(self):
        write(dd.OFF_FILE)  # kill switch
        self.assertEqual(self.session_start(), {})
        self.assertIn("kill switch is ON", self.report()[1])
        os.remove(dd.OFF_FILE)

        d = self.profile()  # a profile that keeps its own hooks.json
        write(os.path.join(d, "hooks.json"), "{}")
        dd.fix_t3()
        self.assertEqual(self.session_start(), {})
        code, text = self.report()
        self.assertIn("[--] ac0a3dfd: has its own hooks.json, left alone", text)
        self.assertEqual(code, 0)

        for hooks in (dict(REGISTERED, **{"discipline-stop": dict(REGISTERED["discipline-stop"], enabled=False)}),
                      {"discipline-doctor": REGISTERED["discipline-doctor"]}):  # Stop hook disabled, then removed
            self.set_hooks(hooks)
            self.assertEqual(self.session_start(), {})
            code, text = self.report()
            self.assertIn("does not run discipline_stop.py on Stop", text)
            self.assertEqual(code, 1)
        os.remove(os.path.join(self.config, "discipline_stop.py"))  # ...and its script deleted as well: an uninstall
        self.assertEqual(self.session_start(), {})

    def test_session_start_never_runs_the_stop_hook_or_repairs_anything(self):
        marker = os.path.join(self.home, "stop-hook-ran")
        write(os.path.join(self.config, "discipline_stop.py"), f"open({marker!r}, 'w').close()\nprint('{{}}')\n")
        d = self.profile()
        self.assertIn("is not linked", self.shown_to_user(self.session_start(extra=" --fix")))
        self.assertFalse(os.path.exists(marker))
        self.assertEqual(sorted(os.listdir(d)), ["config.json"])

    def test_subagent_sessions_and_unreadable_payloads(self):
        self.assertEqual(self.session_start("not json"), {})
        self.assertEqual(self.session_start("[]"), {})
        os.remove(os.path.join(self.config, "discipline_stop.py"))
        self.assertEqual(self.session_start('{"conversationId": "sub", "rootConversationId": "root"}'), {})
        self.assertIn("is missing", self.shown_to_user(self.session_start("not json")))  # the check does not need the payload

    def test_malformed_hooks_json_never_breaks_a_session(self):
        for hooks in ("{ not json", "[]", {"a": {"Stop": 5}, "b": 7, "c": {"Stop": [3, {"command": 9}, {"hooks": 4}]}}):
            self.set_hooks(hooks)
            self.assertEqual(self.session_start(), {})
            code, text = self.report()
            self.assertEqual(code, 1)
            self.assertIn("[!!] hooks.json", text)

    def test_a_crashing_check_still_answers_with_an_empty_object(self):
        out, err = io.StringIO(), io.StringIO()
        stdin = mock.Mock(buffer=io.BytesIO(b"{}"))
        with mock.patch.object(dd, "warnings", side_effect=RuntimeError("boom")), mock.patch.object(sys, "stdin", stdin), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(dd.main(["--hook"]), 0)
        self.assertEqual(out.getvalue(), "{}\n")
        self.assertIn("discipline_doctor: RuntimeError: boom", err.getvalue())

    # ---- T3 Code profiles ----

    def test_unlinked_t3_profile_is_reported_then_fixed_with_one_command(self):
        d = self.profile()
        fix = "python3 " + os.path.join(self.config, "discipline_doctor.py") + " --fix"
        self.assertEqual(self.shown_to_user(self.session_start()),
                         f"hardline: T3 Code profile ac0a3dfd is not linked to your hooks; run: {fix}.")
        code, text = self.report()
        self.assertEqual(code, 1)
        self.assertIn("[!!] ac0a3dfd: hooks.json is missing (run with --fix)", text)
        self.assertEqual(sorted(os.listdir(d)), ["config.json"], "a report must not change anything")

        code, text = self.report("--fix")
        self.assertEqual(code, 0, text)
        for name in SHARED:
            self.assertTrue(os.path.islink(os.path.join(d, name)), name)
            self.assertTrue(os.path.samefile(os.path.join(d, name), os.path.join(self.config, name)))
        self.assertEqual(read(os.path.join(d, "config.json")), '{"plugins": {}}')
        self.assertEqual(self.session_start(), {})
        self.assertEqual(dd.fix_t3(), ([], []), "a second run has nothing left to do")

    def test_every_profile_is_checked(self):
        self.profile("4da276f5f11d050f")
        dd.fix_t3()
        self.profile("ac0a3dfd6dddb209")  # provider instances added later
        self.assertIn("T3 Code profile ac0a3dfd is not linked", self.shown_to_user(self.session_start()))
        self.profile("ffff0000aaaa1111")
        self.assertIn("T3 Code profiles ac0a3dfd, ffff0000 are not linked", self.shown_to_user(self.session_start()))

    def test_fix_repairs_a_dangling_link_but_leaves_your_files_alone(self):
        d = self.profile()
        mine = os.path.join(self.home, "my_doctor.py")
        write(mine, "print('{}')\n")
        os.symlink(os.path.join(self.home, "gone", "discipline_stop.py"), os.path.join(d, "discipline_stop.py"))  # dangling
        os.symlink(mine, os.path.join(d, "discipline_doctor.py"))  # a live link to something else
        write(os.path.join(d, "hooks.json"), '{"mine": {}}')  # a real file
        code, text = self.report("--fix")
        self.assertTrue(os.path.samefile(os.path.join(d, "discipline_stop.py"), os.path.join(self.config, "discipline_stop.py")))
        self.assertEqual(os.readlink(os.path.join(d, "discipline_doctor.py")), mine)
        self.assertEqual(read(os.path.join(d, "hooks.json")), '{"mine": {}}')
        self.assertIn("[--] ac0a3dfd: has its own hooks.json, left alone", text)
        self.assertIn("[--] ac0a3dfd: has its own discipline_doctor.py, left alone", text)
        self.assertEqual(code, 0)
        self.assertEqual(self.session_start(), {})

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "needs a non-root POSIX user")
    def test_fix_reports_what_it_could_not_link_and_carries_on(self):
        locked = self.profile("1111111111111111")
        os.chmod(locked, 0o555)
        self.addCleanup(os.chmod, locked, 0o755)
        os.makedirs(os.path.join(self.t3, "2222222222222222"))
        os.symlink(os.path.join(self.home, "gone"), os.path.join(self.t3, "2222222222222222", "config"))  # config is a dangling link
        fine = self.profile("3333333333333333")
        code, text = self.report("--fix")
        self.assertEqual(code, 1)
        self.assertIn("[!!] could not link " + os.path.join(locked, "hooks.json"), text)
        self.assertEqual(sorted(os.listdir(locked)), ["config.json"])
        self.assertTrue(os.path.samefile(os.path.join(fine, "hooks.json"), os.path.join(self.config, "hooks.json")))

    def test_shared_files_follow_whatever_hooks_json_runs(self):
        for rel in ("scripts/lint.sh", "off.py", "plain.py"):
            write(os.path.join(self.config, rel), "#\n")
        write(os.path.join(self.home, ".gemini", "up.py"), "#\n")
        self.set_hooks({
            "discipline-stop": {"Stop": [{"command": "python3 discipline_stop.py"}]},  # no ./ prefix
            "lint": {"PostToolUse": [{"matcher": "run_command", "hooks": [{"command": "sh ./scripts/lint.sh --quiet"}]}]},
            "elsewhere": {"Stop": [{"command": "python3 ../up.py"}, {"command": "python3 ~/x.py"}, {"command": "/usr/bin/true ./missing.py"}]},
            "switched-off": {"enabled": False, "Stop": [{"command": "python3 ./off.py"}]},
            "broken-quoting": {"Stop": [{"command": "python3 'plain.py"}]},  # would not run in a shell either
        })
        self.assertEqual(dd.shared_files(dd.read_hooks()), ["hooks.json", "discipline_stop.py", "scripts/lint.sh"])
        d = self.profile()
        self.assertEqual(self.report("--fix")[0], 0)
        self.assertTrue(os.path.samefile(os.path.join(d, "scripts", "lint.sh"), os.path.join(self.config, "scripts", "lint.sh")))
        self.assertFalse(os.path.lexists(os.path.join(d, "off.py")))
        self.assertEqual(self.session_start(), {})

    # ---- report ----

    def test_self_test_runs_the_registered_command(self):
        self.assertEqual(dd.self_test(), (True, "nudged as expected"))
        # the registered command decides which script runs, in whatever form it is written
        real = read(os.path.join(self.config, "discipline_stop.py"))
        write(os.path.join(self.config, "alt", "discipline_stop.py"), real)
        write(os.path.join(self.config, "discipline_stop.py"), "raise SystemExit(3)\n")
        for command in ("python3 ./alt/discipline_stop.py", "python3 ~/.gemini/config/alt/discipline_stop.py",
                        'python3 "$HOME/.gemini/config/alt/discipline_stop.py"'):
            self.set_hooks(self.stop_hook(command))
            self.assertEqual(dd.self_test(), (True, "nudged as expected"), command)
            self.assertEqual(self.report()[0], 0, command)

    def test_self_test_fails_for_a_hook_that_does_not_nudge(self):
        write(os.path.join(self.config, "discipline_stop.py"), "raise SystemExit(3)\n")
        ok, detail = dd.self_test()
        self.assertIs(ok, False)
        self.assertIn("exit 3", detail)
        code, text = self.report()
        self.assertEqual(code, 1)
        self.assertIn("[!!] Stop hook through its registered command", text)
        write(os.path.join(self.config, "discipline_stop.py"), "print('{}')\n")  # answers, but never nudges
        self.assertEqual(dd.self_test()[0], False)
        self.assertIn("answered {}", dd.self_test()[1])

    def test_self_test_is_skipped_while_the_kill_switch_is_on(self):
        write(dd.OFF_FILE)
        self.assertEqual(dd.self_test(), (None, "skipped while the kill switch is on"))
        code, text = self.report()
        self.assertIn("[--] Stop hook through its registered command: skipped", text)
        self.assertEqual(code, 0)

    def test_nudge_report_counts_what_transcripts_recorded(self):
        def transcript(session, steps, age_days=0):
            path = os.path.join(self.home, ".gemini", "antigravity-cli", "brain", session, ".system_generated", "logs", "transcript_full.jsonl")
            write(path, "".join(json.dumps(dict(s, step_index=i)) + "\n" for i, s in enumerate(steps)))
            os.utime(path, (time.time() - age_days * 86400,) * 2)
        nudge = {"source": "SYSTEM", "type": "SYSTEM_MESSAGE", "content": "Stop hook blocked termination: [DISCIPLINE_CHECK] No verification command was run"}
        both = dict(nudge, content=nudge["content"] + " (2) Non-test code changes reached the major threshold")
        user = {"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "x"}
        quoted = {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": 'the hook prints [DISCIPLINE_CHECK]; a step has "type":"USER_INPUT"'}
        transcript("root", [user, quoted, nudge, user, both])
        transcript("subagent", [dict(nudge, content="[Message] from parent"), quoted])
        transcript("long-ago", [user, nudge], age_days=dd.REPORT_DAYS + 1)
        rows = {label: rest for label, *rest in dd.nudge_report()}
        self.assertEqual(rows["Antigravity CLI"], [1, 2, 2, 2, 1])  # sessions, turns, nudges, verification, review
        self.assertEqual(rows["T3 Code"], [0, 0, 0, 0, 0])
        self.assertIn("sessions    1  turns     2  nudges    2  (verification 2, review 1)", self.report()[1])

    def test_help_and_unknown_flags_print_usage_instead_of_running(self):
        self.profile()
        for argv, expected in ((["--help"], 0), (["-h"], 0), (["--days", "3"], 2), (["--fix", "--everything"], 2)):
            code, text = self.report(*argv)
            self.assertEqual(code, expected, argv)
            self.assertIn("python3 discipline_doctor.py --fix", text)
            self.assertNotIn("T3 Code profiles:", text)
        self.assertEqual(sorted(os.listdir(os.path.join(self.t3, "ac0a3dfd6dddb209", "config"))), ["config.json"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
