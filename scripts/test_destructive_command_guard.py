"""One case table, three tools. Every deny row must be refused in Claude Code,
Codex and Cursor. Every pass row must get through the shared guard."""
import importlib.util
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLAUDE = ROOT / "install/claude-code/payload/hooks/gate_destructive_command.py"
CODEX = ROOT / "install/codex/payload/hooks/gate_destructive_command.py"
CASES = json.loads((ROOT / "scripts/destructive_command_cases.json").read_text(encoding="utf-8"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load("gate_destructive_command", CLAUDE)
cursor = load("dreameros_cursor_hook_cases", ROOT / "cursor/hooks/dreameros_cursor_hook.py")


def run_hook(path, stdin):
    return subprocess.run([sys.executable, str(path)], input=stdin.encode("utf-8"), capture_output=True, timeout=20)


def payload(command, tool="Bash"):
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"command": command}})


class CaseTable(unittest.TestCase):
    def test_table_is_not_empty(self):
        self.assertGreaterEqual(len(CASES["deny"]), 40)
        self.assertGreaterEqual(len(CASES["pass"]), 30)

    def test_shared_guard_refuses(self):
        for command in CASES["deny"]:
            with self.subTest(command=command):
                self.assertIsNotNone(guard.check(command))

    def test_shared_guard_lets_ordinary_work_through(self):
        for command in CASES["pass"]:
            with self.subTest(command=command):
                self.assertIsNone(guard.check(command))

    def test_cursor_refuses(self):
        for command in CASES["deny"]:
            with self.subTest(command=command):
                self.assertEqual(cursor.shell_decision(command)["permission"], "deny")


class Reading(unittest.TestCase):
    def test_powershell_text(self):
        for command in ("git push `\n  --force", "& \"C:\\Program Files\\Git\\cmd\\git.exe\" push -f",
                        "if ($x) {git reset --hard}", "Remove-Item -Recurse -Force ~", "Remove-Item -Recurse C:\\"):
            with self.subTest(command=command):
                self.assertIsNotNone(guard.check(command, 0, True))
        for command in ('Write-Output "use `git push -f` never"', "Remove-Item -Recurse .\\build"):
            with self.subTest(command=command):
                self.assertIsNone(guard.check(command, 0, True))

    def test_long_or_broken_input_is_fast(self):
        start = time.monotonic()
        for text in ("<<a " * 50000, "<<a " * 50000 + "\nx", "<<a\n" * 20000, "$(" * 100000, "`" * 100000,
                     "'" + "a" * 200000, "$((" * 60000, "${" * 60000, "( " * 100000):
            guard.check(text)
        self.assertLess(time.monotonic() - start, 6)


class HookProcess(unittest.TestCase):
    def test_deny_holds_only_the_documented_fields(self):
        for path in (CLAUDE, CODEX):
            out = run_hook(path, payload("git -C /repo reset --hard"))
            self.assertEqual((out.returncode, out.stderr), (0, b""))
            body = json.loads(out.stdout)
            self.assertEqual(set(body), {"hookSpecificOutput"})
            self.assertEqual(set(body["hookSpecificOutput"]), {"hookEventName", "permissionDecision", "permissionDecisionReason"})
            self.assertEqual(body["hookSpecificOutput"]["hookEventName"], "PreToolUse")
            self.assertEqual(body["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_allowed_command_prints_nothing(self):
        out = run_hook(CLAUDE, payload("git status"))
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, b"", b""))

    def test_command_given_as_a_list(self):
        self.assertIsNotNone(guard.run(payload(["bash", "-lc", "git clean -xfd"])))
        self.assertIsNone(guard.run(payload(["bash", "-lc", "git status"])))

    def test_bad_input_fails_open_and_says_so(self):
        out = run_hook(CLAUDE, "not json")
        self.assertEqual((out.returncode, out.stdout), (0, b""))
        self.assertIn(b"failed open", out.stderr)


class Wiring(unittest.TestCase):
    def test_both_payloads_carry_the_same_guard(self):
        self.assertEqual(CLAUDE.read_bytes(), CODEX.read_bytes())

    def commands(self, path, matcher):
        groups = json.loads((ROOT / path).read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
        return [h["command"] for g in groups if g.get("matcher") == matcher for h in g["hooks"]]

    def test_claude_code_registers_the_guard(self):
        found = self.commands("install/claude-code/payload/settings.fragment.json", "Bash|PowerShell")
        self.assertEqual(sum("gate_destructive_command.py" in c for c in found), 1)

    def test_codex_registers_the_guard(self):
        found = self.commands("install/codex/payload/hooks.fragment.json", "^Bash$")
        self.assertEqual(sum("gate_destructive_command.py" in c for c in found), 1)


if __name__ == "__main__":
    unittest.main()
