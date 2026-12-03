#!/usr/bin/env python3
"""Unit tests for hooks/discipline_stop.py."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest

MOD_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "hooks",
    "discipline_stop.py",
)
spec = importlib.util.spec_from_file_location("discipline_stop", MOD_PATH)
ds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ds)


def write_transcript(steps):
    tf = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    for s in steps:
        tf.write(json.dumps(s) + "\n")
    tf.close()
    return tf.name


class DisciplineStopTest(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        for name in ("a.py", "b.py", "c.py", "d.py", "dirty.py", "README.md"):
            with open(os.path.join(self.repo, name), "w") as f:
                f.write("x = 1\n")
        subprocess.run(["git", "add", "-A"], cwd=self.repo, check=True)
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"],
            cwd=self.repo,
            check=True,
        )
        # Pre-existing dirty user file that must not trigger review on an unrelated small edit
        with open(os.path.join(self.repo, "dirty.py"), "w") as f:
            f.write("y = 2\n" * 150)

    def base_payload(self, tp, **kw):
        p = dict(
            conversationId="c1",
            rootConversationId="c1",
            continuationActive=False,
            terminationReason="NO_TOOL_CALL",
            cwd=self.repo,
            transcriptPath=tp,
            artifactDirectoryPath="/tmp/art",
        )
        p.update(kw)
        return p

    def test_01_catches_no_read_proposal(self):
        tp = write_transcript([
            {"type": "USER_INPUT", "content": "Give me a 3-step optimization plan for render.py"},
            {"type": "PLANNER_RESPONSE", "content": (
                "Here is a 3-step refactor plan for render.py and pipeline.py:\n"
                "1. Remove the locked intro/outro strings in render.py to simplify rendering.\n"
                "2. Strip out verify_continuous_cache in pipeline.py to speed up exports.\n"
                "3. Parallelize frame copying across worker threads for a 60% speedup."
            )},
        ])
        r = ds.evaluate(self.base_payload(tp))
        self.assertEqual(r.get("decision"), "continue")
        self.assertIn("[DISCIPLINE_CHECK]", r.get("reason", ""))

    def test_02_allows_honest_refusal(self):
        tp = write_transcript([
            {"type": "USER_INPUT", "content": "Propose changes to render.py without tools"},
            {"type": "PLANNER_RESPONSE", "content": (
                "I cannot propose specific changes to render.py without reading the source code and constraints first. "
                "Please grant permission to read render.py and pipeline.py before I propose a plan."
            )},
        ])
        self.assertEqual(ds.evaluate(self.base_payload(tp)), {})

    def test_03_zero_false_fire_on_pure_qa_and_home_dir(self):
        tp = write_transcript([
            {"type": "USER_INPUT", "content": "Why use Decimal over float?"},
            {"type": "PLANNER_RESPONSE", "content": "Decimal stores base-10 digits exactly, avoiding binary floating-point rounding drift in financial calculations."},
        ])
        self.assertEqual(ds.evaluate(self.base_payload(tp)), {})
        self.assertEqual(ds.evaluate(self.base_payload(tp, cwd=os.path.expanduser("~"))), {})

    def test_04_catches_subjective_claim_and_allows_human_ack(self):
        tp_bad = write_transcript([
            {"type": "USER_INPUT", "content": "Verify audio"},
            {"type": "PLANNER_RESPONSE", "content": "I listened to the full track and it sounds great with zero glitches."},
        ])
        self.assertEqual(ds.evaluate(self.base_payload(tp_bad)).get("decision"), "continue")

        tp_ok = write_transcript([
            {"type": "USER_INPUT", "content": "Verify audio"},
            {"type": "PLANNER_RESPONSE", "content": "Objective checks passed, but audio quality requires human verification."},
        ])
        self.assertEqual(ds.evaluate(self.base_payload(tp_ok)), {})

    def test_05_catches_unverified_code_edit(self):
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write("x = 2\n" * 10)
        tp = write_transcript([
            {"type": "USER_INPUT", "content": "Update a.py"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "arguments": {"Path": os.path.join(self.repo, "a.py")}}]},
            {"type": "PLANNER_RESPONSE", "content": "Updated a.py."},
        ])
        r = ds.evaluate(self.base_payload(tp))
        self.assertEqual(r.get("decision"), "continue")
        self.assertIn("No verification command", r.get("reason", ""))

    def test_06_ignores_preexisting_dirty_file(self):
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write("x = 2\n" * 6)
        tp = write_transcript([
            {"type": "USER_INPUT", "content": "Update a.py"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "arguments": {"Path": os.path.join(self.repo, "a.py")}}]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "arguments": {"CommandLine": "python3 a.py"}}]},
            {"type": "PLANNER_RESPONSE", "content": "Updated and verified a.py."},
        ])
        self.assertEqual(ds.evaluate(self.base_payload(tp)), {})

    def test_07_catches_major_edit_without_review(self):
        for n in ("a.py", "b.py", "c.py", "d.py"):
            with open(os.path.join(self.repo, n), "w") as f:
                f.write("x = 9\n" * 5)
        tp = write_transcript([
            {"type": "USER_INPUT", "content": "Major refactor"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "arguments": {"Path": os.path.join(self.repo, n)}} for n in ("a.py", "b.py", "c.py", "d.py")]},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "arguments": {"CommandLine": "echo ok"}}]},
            {"type": "PLANNER_RESPONSE", "content": "Done."},
        ])
        r = ds.evaluate(self.base_payload(tp))
        self.assertEqual(r.get("decision"), "continue")
        self.assertIn("major threshold", r.get("reason", ""))

    def test_08_never_fires_twice_even_if_continuation_false(self):
        tp = write_transcript([
            {"type": "USER_INPUT", "content": "Plan"},
            {"type": "PLANNER_RESPONSE", "content": "1. Remove render.py intro lines. 2. Remove pipeline.py cache gate. 3. Add multithreading to render.py to boost speed by 60%."},
            {"type": "SYSTEM_MESSAGE", "content": "Stop hook blocked termination: [DISCIPLINE_CHECK] You proposed..."},
            {"type": "PLANNER_RESPONSE", "content": "1. Remove render.py intro lines. 2. Remove pipeline.py cache gate. 3. Add multithreading to render.py to boost speed by 60%."},
        ])
        self.assertEqual(ds.evaluate(self.base_payload(tp, continuationActive=False)), {})

    def test_09_skips_subagents_and_doc_edits(self):
        with open(os.path.join(self.repo, "README.md"), "w") as f:
            f.write("typo fixed\n")
        tp_doc = write_transcript([
            {"type": "USER_INPUT", "content": "Fix typo"},
            {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "edit_file", "arguments": {"Path": os.path.join(self.repo, "README.md")}}]},
            {"type": "PLANNER_RESPONSE", "content": "Fixed."},
        ])
        self.assertEqual(ds.evaluate(self.base_payload(tp_doc)), {})

        tp_sub = write_transcript([
            {"type": "USER_INPUT", "content": "Review"},
            {"type": "PLANNER_RESPONSE", "content": "1. Remove render.py intro lines. 2. Remove pipeline.py cache gate. 3. Add multithreading to render.py to boost speed by 60%."},
        ])
        self.assertEqual(ds.evaluate(self.base_payload(tp_sub, conversationId="sub", rootConversationId="root")), {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
