"""Run: python -m unittest install/claude-code/tests/test_done_check_wording.py -v

Sentences and commands that fooled the done check, found by review 2026-12-21.
"""

import importlib.util
import os
import tempfile
import unittest

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "plugin", "done_check.py")
SPEC = importlib.util.spec_from_file_location("done_check_wording", PATH)
done_check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(done_check)


class Wording(unittest.TestCase):
    def missing(self, text):
        with tempfile.TemporaryDirectory() as cwd:
            return [c for c, _ in done_check.check({"last_assistant_message": text, "cwd": cwd})]

    def test_advice_and_questions_are_not_test_claims(self):
        for text in ("Make sure all tests pass before you merge.", "Do all tests pass?",
                     "Once the tests pass, merge it.", "When the tests pass, tell me."):
            self.assertFalse(done_check.claims_in(text)["tests"], text)

    def test_a_plain_test_claim_still_counts(self):
        for text in ("All tests pass.", "I fixed it and the tests pass."):
            self.assertTrue(done_check.claims_in(text)["tests"], text)

    def test_a_name_that_is_not_the_new_file_is_ignored(self):
        for text in ("I added support for `Node.js`.", "I added `os.path` handling.",
                     "I removed `old.py` and added a new helper."):
            self.assertEqual(self.missing(text), [], text)

    def test_a_missing_new_file_is_still_caught(self):
        for text in ("I added `nope.py`.", "Created the new file `src/nope.ts` with tests.",
                     "I created `a.py` and `b.py`."):
            self.assertIn("file_missing", self.missing(text), text)
        self.assertEqual(len(self.missing("I created `a.py` and `b.py`.")), 2)

    def test_real_test_commands_count(self):
        for command in ("make test", "tox -q", "bun test", "node --test", "./run_tests.sh",
                        "cd api && CI=1 uv run pytest -q", "npx vitest run", "python -m unittest"):
            self.assertTrue(done_check.is_test_run(command), command)

    def test_commands_that_only_name_a_test_tool_do_not_count(self):
        for command in ("grep -r pytest .", "pip install pytest", "echo jest",
                        "npm install --save-dev vitest", "cat pytest.ini", "uv add pytest"):
            self.assertFalse(done_check.is_test_run(command), command)


if __name__ == "__main__":
    unittest.main()
