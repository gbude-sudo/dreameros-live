"""Run: python -m unittest install/vibe/tests/test_vibe_check.py -v

Payload fields follow docs.mistral.ai/vibe/code/cli/hooks and mistral-vibe
3.2.7 (vibe/app_server/_hook_runner.py), both read 2026-12-21.
"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

VIBE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CHECK = os.path.join(VIBE, "dreameros_vibe_check.py")
INSTALL = os.path.join(VIBE, "install.py")


class VibeCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = dict(
            os.environ,
            DREAMEROS_VIBE_STATE=os.path.join(self.tmp.name, "state"),
            CLAUDE_PLUGIN_DATA=os.path.join(self.tmp.name, "log"),
            VIBE_HOME=os.path.join(self.tmp.name, "vibe home"),
        )

    def hook(self, event, **fields):
        payload = dict(
            {"session_id": "s1", "parent_session_id": None, "cwd": self.tmp.name,
             "transcript_path": self.tmp.name, "hook_event_name": event},
            **fields
        )
        run = subprocess.run(
            [sys.executable, CHECK], input=json.dumps(payload), env=self.env,
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout) if run.stdout else None

    def answer(self, text, turn="t1", **fields):
        return self.hook("post_agent", agent_name="main", turn_id=turn, response_text=text, **fields)

    def test_untested_claim_is_sent_back(self):
        out = self.answer("All tests pass.")
        self.assertEqual(out["decision"], "deny")
        self.assertIn("no test command ran", out["reason"])

    def test_claim_is_accepted_after_a_test_run(self):
        self.hook("post_tool", tool_name="file_system.bash", tool_input={"command": "pytest -q"})
        self.assertIsNone(self.answer("All tests pass."))

    def test_other_command_does_not_count_as_a_test_run(self):
        self.hook("post_tool", tool_name="file_system.bash", tool_input={"command": "ls"})
        self.assertEqual(self.answer("All tests pass.")["decision"], "deny")

    def test_a_subagent_test_run_counts_for_its_parent(self):
        self.hook("post_tool", session_id="child", parent_session_id="s1",
                  tool_name="file_system.bash", tool_input={"command": "npm test"})
        self.assertIsNone(self.answer("All tests pass."))

    def test_sent_back_once_per_turn(self):
        self.assertIsNotNone(self.answer("All tests pass."))
        self.assertIsNone(self.answer("All tests pass."))
        self.assertIsNotNone(self.answer("All tests pass.", turn="t2"))

    def test_missing_file_is_sent_back(self):
        self.assertIn("nope.py", self.answer("I added `nope.py`.")["reason"])

    def test_plain_answer_and_bad_input_are_accepted(self):
        self.assertIsNone(self.answer("The tests did not run yet."))
        run = subprocess.run([sys.executable, CHECK], input="not json", env=self.env,
                             capture_output=True, text=True, timeout=20)
        self.assertEqual((run.returncode, run.stdout), (0, ""))

    def test_install_keeps_old_hooks_and_runs_twice_safely(self):
        home = self.env["VIBE_HOME"]
        os.makedirs(home)
        hooks = os.path.join(home, "hooks.toml")
        mine = '[[hooks]]\nname = "mine"\ntype = "post_tool"\ncommand = "echo"\n'
        with open(hooks, "w", encoding="utf-8") as handle:
            handle.write(mine)
        run = lambda *a: subprocess.run([sys.executable, INSTALL, *a], env=self.env, check=True,
                                        capture_output=True, text=True, timeout=20)
        read = lambda: pathlib.Path(hooks).read_text(encoding="utf-8")
        run()
        self.assertEqual(read(), mine)
        run("--apply")
        first = read()
        self.assertTrue(first.startswith(mine))
        self.assertEqual(first.count("[[hooks]]"), 3)
        run("--apply")
        self.assertEqual(read(), first)

    def test_install_refuses_a_file_it_would_break(self):
        home = self.env["VIBE_HOME"]
        os.makedirs(home)
        hooks = pathlib.Path(home, "hooks.toml")
        for text in ("hooks = []", "broken = ["):
            hooks.write_text(text, encoding="utf-8")
            run = subprocess.run([sys.executable, INSTALL, "--apply"], env=self.env,
                                 capture_output=True, text=True, timeout=20)
            self.assertEqual(run.returncode, 1)
            self.assertEqual(hooks.read_text(encoding="utf-8"), text)
            self.assertFalse(os.path.exists(os.path.join(home, "dreameros")))


if __name__ == "__main__":
    unittest.main()
