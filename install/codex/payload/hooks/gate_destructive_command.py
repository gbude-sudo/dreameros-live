#!/usr/bin/env python3
"""PreToolUse gate: refuse a shell command that destroys work beyond recovery.

One file for every tool that can run a pre-command hook. The Claude Code and
Codex installer payloads carry the same bytes. The Cursor hook has its own
policy and is held to the same case table by
scripts/test_destructive_command_guard.py.

Why a parser and not a longer deny list: a deny rule matches the start of the
usual spelling. `git -C repo reset --hard` starts differently and passes. This
gate reads the command, skips the options that sit between `git` and its verb,
then looks at the verb and its flags.

It refuses: a forced push in any form, `reset --hard`, a forced `clean`,
`stash drop` and `stash clear`, `worktree prune`, a forced local branch delete,
and a recursive delete of the root or home folder.

Named limits: it reads text and runs nothing. It does not see a script file's
content, a git alias, a command built from variables, text piped into a shell,
or a command sent to another machine or container. It is a seat belt, not a
security boundary. On an internal error it lets the command through and says
so on stderr, the same as the other gates here.

Output: nothing when the command may run. Otherwise one JSON object with only
the documented deny fields, exit code 0.
"""
import json
import re
import sys

# Words that may stand before the real command. The first group takes no
# arguments. The second group takes flags or values of its own.
KEYWORDS = {
    "then", "do", "else", "elif", "if", "while", "until", "!", "{", "}",
    "exec", "builtin", "coproc",
}
WRAPPERS = {
    "sudo", "doas", "env", "command", "time", "nohup", "nice", "ionice", "xargs",
    "timeout", "stdbuf", "setsid", "watch", "parallel",
}
POWERSHELLS = {"pwsh", "powershell"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "cmd"} | POWERSHELLS
DELETERS = {"rm", "remove-item", "ri"}
KNOWN = SHELLS | DELETERS | {"git", "find", "eval"}
PRINTERS = {"echo", "printf", "grep", "rg", "cat", "man", "which", "write-output", "write-host"}
GIT_VALUE_OPTIONS = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path",
    "--super-prefix", "--config-env", "--attr-source",
}
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_][\w.-]*))")
HOME_OR_ROOT = re.compile(
    r"^(?:/|~|\$HOME|\$\{HOME\}|\$env:USERPROFILE|/root|(?:/[a-z])?/(?:home|Users)/[^/]+|[a-z]:|[a-z]:[\\/]Users[\\/][^\\/]+)"
    r"[\\/]*(?:\*|\.|\.\*)?$", re.I)
WINDOWS_PATH = re.compile(r"(?:^|[\s\"'])[A-Za-z]:\\")
MAX_DEPTH = 20
MAX_HEREDOCS = 10


class Reader:
    """Split shell text into commands. Text inside $(...) and backticks is
    read too, because the shell runs it. One pass, so long input stays fast."""

    def __init__(self, text, powershell=False):
        self.text = text
        self.ps = powershell
        self.commands = []  # (words, text sent to the command's standard input)
        self.missing = set()  # closing marks already searched for and not found
        self.read(0, "", 0)

    def heredocs(self, i, pending, depth):
        """Skip the bodies that start at i. Return the index after them."""
        for command, dash, quoted, tag in pending:
            if (dash, tag) in self.missing:
                continue
            j, lines = i, []
            while j < len(self.text):
                end = self.text.find("\n", j)
                end = len(self.text) if end == -1 else end
                line = self.text[j:end].rstrip("\r")
                j = end + 1
                if (line.lstrip("\t") if dash else line) == tag:
                    break
                lines.append(line)
            else:
                self.missing.add((dash, tag))
                continue  # no closing line, so this was not a heredoc
            body = "\n".join(lines)
            command[1].append(body)
            if not quoted and depth < MAX_DEPTH and ("$(" in body or "`" in body):
                inner = Reader.__new__(Reader)
                inner.text, inner.ps, inner.commands, inner.missing = body, False, [], set()
                inner.read(0, "body", depth + 1)
                self.commands += inner.commands
            i = j
        return i

    def read(self, i, stop, depth):
        text, n = self.text, len(self.text)
        command, word, started, skip, parens, pending = ([], []), [], False, "", 0, []
        quote = "body" if stop == "body" else ""

        def end_word():
            nonlocal word, started, skip
            if started:
                value = "".join(word)
                if skip == "input":
                    command[1].append(value)
                elif not skip:
                    command[0].append(value)
                skip = ""
            word, started = [], False

        def end_command():
            nonlocal command
            end_word()
            if command[0]:
                self.commands.append(command)
            command = ([], [])

        while i < n:
            c = text[i]
            if quote == "'":
                if c == "'":
                    quote = ""
                else:
                    word.append(c)
                i += 1
                continue
            if quote == "$'":
                if c == "\\" and i + 1 < n:
                    word.append(text[i + 1])
                    i += 2
                    continue
                if c == "'":
                    quote = ""
                else:
                    word.append(c)
                i += 1
                continue
            if stop == "`" and c == "`" and not quote:
                break
            if text.startswith("$((", i) and "))" not in self.missing:
                end = text.find("))", i)
                if end == -1:
                    self.missing.add("))")
                if end != -1:
                    word.append("$(())")
                    started = True
                    i = end + 2
                    continue
            if text.startswith("$(", i) and depth < MAX_DEPTH:
                i = self.read(i + 2, ")", depth + 1) + 1
                word.append("$()")
                started = True
                continue
            if c == "`" and not self.ps and depth < MAX_DEPTH and text.find("`", i + 1) != -1:
                i = self.read(i + 1, "`", depth + 1) + 1
                word.append("$()")
                started = True
                continue
            if c == ("`" if self.ps else "\\") and i + 1 < n:
                if text[i + 1] != "\n":
                    word.append(text[i + 1])
                    started = True
                i += 2
                continue
            if quote:
                if c == '"' and quote == '"':
                    quote = ""
                else:
                    word.append(c)
                i += 1
                continue
            if text.startswith("$'", i) and not self.ps:
                quote, started = "$'", True
                i += 2
                continue
            if c in "'\"":
                quote, started = c, True
            elif text.startswith("${", i):
                end = text.find("}", i)
                end = n - 1 if end == -1 else end
                word.append(text[i:end + 1])
                started = True
                i = end
            elif c == "#" and not started:
                end = text.find("\n", i)
                i = n if end == -1 else end
                continue
            elif c in "<>":
                if started and "".join(word).isdigit():
                    word, started = [], False
                end_word()
                found = None if self.ps else HEREDOC.match(text, i)
                if text.startswith("<<<", i):
                    skip = "input"
                    i += 3
                    continue
                if found:
                    if len(pending) < MAX_HEREDOCS:
                        tag = found.group(2) or found.group(3) or found.group(4)
                        quoted = bool(found.group(2) or found.group(3)) or "\\" in found.group(0)
                        pending.append((command, found.group(1), quoted, tag))
                    i = found.end()
                    continue
                while i + 1 < n and text[i + 1] in "<>&|":
                    i += 1
                if i + 1 < n and text[i + 1] != "(":
                    skip = "target"
            elif c == "\n":
                end_command()
                if pending:
                    i = self.heredocs(i + 1, pending, depth)
                    pending = []
                    continue
            elif c == ")" and stop == ")" and parens == 0:
                break
            elif c in ";&|()" or (self.ps and c in "{}"):
                parens += (c == "(") - (c == ")" and parens > 0)
                end_command()
            elif c.isspace():
                end_word()
            else:
                word.append(c)
                started = True
            i += 1
        if stop != "body":
            end_command()
        return i


def _name(word):
    base = re.split(r"[\\/]", word)[-1].lower()
    return base[:-4] if base.endswith(".exe") else base


def _short(args, letter, stop=""):
    """True when a short flag cluster such as -xfd holds the letter. A letter
    in `stop` takes a value, so the rest of that cluster is not flags."""
    for arg in args:
        if arg == "--":
            return False
        if arg.startswith("-") and not arg.startswith("--"):
            for ch in arg[1:]:
                if ch == letter:
                    return True
                if ch in stop:
                    break
    return False


def _long(args, name, least):
    """True for a long flag or an abbreviation git accepts."""
    for arg in args:
        if arg == "--":
            return False
        flag = arg.split("=", 1)[0]
        if len(flag) >= least and name.startswith(flag):
            return True
    return False


def check_git(words, depth):
    i, unforced_clean = 0, False
    while i < len(words) and words[i].startswith("-"):
        option = words[i]
        if option in GIT_VALUE_OPTIONS:
            value = words[i + 1] if i + 1 < len(words) else ""
            i += 2
        else:
            value = option[2:] if option.startswith("-c") else ""
            i += 1
        if value.lower().replace(" ", "") in ("clean.requireforce=false", "clean.requireforce=0", "clean.requireforce=no"):
            unforced_clean = True
    if i >= len(words):
        return None
    verb, args = words[i], words[i + 1:]
    if _long(args, "--help", 6):
        return None

    if verb == "push":
        flags = args[:args.index("--")] if "--" in args else args
        flags = [a for a in flags if a != "--force-if-includes"]
        if _short(args, "n", "o") or _long(args, "--dry-run", 4):
            return None
        if any(a.startswith("--force") for a in flags) or _short(args, "f", "o"):
            return "a forced push, which can erase other people's commits"
        if _long(args, "--mirror", 4):
            return "a mirror push, which overwrites and deletes remote branches"
        if any(a.startswith("+") and len(a) > 1 for a in args):
            return "a forced push (the + before a branch name means force)"
    elif verb == "reset":
        if _long(args, "--hard", 4):
            return "git reset --hard, which throws away uncommitted work"
    elif verb == "clean":
        dry = (_short(args, "n", "e") or _long(args, "--dry-run", 4)
               or _short(args, "i", "e") or _long(args, "--interactive", 4))
        if not dry and (unforced_clean or _short(args, "f", "e") or _long(args, "--force", 3)):
            return "a forced git clean, which deletes files git does not track"
    elif verb == "stash":
        action = next((a for a in args if not a.startswith("-")), "")
        if action in ("drop", "clear"):
            return "git stash %s, which deletes saved work" % action
    elif verb == "worktree":
        if args and args[0] == "prune" and not (_short(args[1:], "n") or _long(args[1:], "--dry-run", 4)):
            return "git worktree prune, which removes worktree records"
    elif verb == "branch":
        forced = _short(args, "f") or _long(args, "--force", 5)
        deleting = _short(args, "d") or _long(args, "--delete", 4)
        if _short(args, "D") or (forced and deleting):
            return "a forced branch delete, which can lose unmerged commits"
    elif verb == "submodule" and "foreach" in args:
        rest = [a for a in args[args.index("foreach") + 1:] if a != "--recursive"]
        return check(rest[0], depth + 1) if len(rest) == 1 else check_words(rest, depth + 1)
    elif verb == "bisect" and args[:1] == ["run"]:
        return check_words(args[1:], depth + 1)
    elif verb == "rebase":
        for k, arg in enumerate(args):
            if arg in ("-x", "--exec") and k + 1 < len(args):
                text = args[k + 1]
            elif arg.startswith("--exec="):
                text = arg[7:]
            else:
                continue
            reason = check(text, depth + 1)
            if reason:
                return reason
    return None


def check_delete(args, powershell):
    if powershell:
        recursive = any(a.lower().startswith("-r") for a in args)
    else:
        recursive = _short(args, "r") or _short(args, "R") or _long(args, "--recursive", 4)
    if recursive and any(HOME_OR_ROOT.match(a) for a in args if not a.startswith("-")):
        return "a recursive delete of the root or home folder"
    return None


def check_shell(name, args, stdin, depth):
    powershell = name in POWERSHELLS
    for k, arg in enumerate(args):
        low = arg.lower()
        if low in ("/c", "/k") or (powershell and len(low) > 1 and "-command".startswith(low)) or (
                re.match(r"^-[a-z]*c$", low)):
            rest = args[k + 1:]
            if rest and rest[0] == "--":
                rest = rest[1:]
            if not rest:
                return None
            whole = powershell or name == "cmd"
            return check(" ".join(rest) if whole else rest[0], depth + 1, whole)
        if not low.startswith("-"):
            # A script file, or for PowerShell a command given without a flag.
            return check(" ".join(args[k:]), depth + 1, True) if powershell else None
    for text in stdin:
        reason = check(text, depth + 1, powershell)
        if reason:
            return reason
    return None


def check_words(words, depth, stdin=()):
    if depth > MAX_DEPTH:
        return None
    i = 0
    while i < len(words):
        name = _name(words[i])
        if ASSIGNMENT.match(words[i]) or name in KEYWORDS:
            i += 1
        elif name in WRAPPERS:
            rest = range(i + 1, len(words))
            if name == "command" and i + 1 < len(words) and words[i + 1].lower() == "-v":
                return None
            i = next((k for k in rest if _name(words[k]) in KNOWN | PRINTERS), len(words))
        else:
            break
    if i >= len(words):
        return None
    name, args = _name(words[i]), words[i + 1:]
    if name == "git":
        return check_git(args, depth)
    if name in DELETERS:
        return check_delete(args, name != "rm" or any(a.lower().startswith("-rec") for a in args))
    if name == "eval":
        return check(" ".join(args), depth + 1)
    if name in SHELLS:
        return check_shell(name, args, stdin, depth)
    if name == "find":
        for k, arg in enumerate(args):
            if arg in ("-exec", "-execdir", "-ok", "-okdir"):
                reason = check_words(args[k + 1:], depth + 1)
                if reason:
                    return reason
    return None


def check(command, depth=0, powershell=False):
    """Return the plain reason to refuse, or None."""
    if depth > MAX_DEPTH or not command:
        return None
    for words, stdin in Reader(command, powershell).commands:
        reason = check_words(words, depth, stdin)
        if reason:
            return reason
    # Some tools name every shell "Bash", also when Windows runs PowerShell.
    # There a backslash is part of a path, so read such text that way too.
    if not powershell and "<<" not in command and WINDOWS_PATH.search(command):
        return check(command, depth, True)
    return None


def check_payload(payload):
    tool_input = payload.get("tool_input")
    value = tool_input.get("command") if isinstance(tool_input, dict) else None
    if isinstance(value, list):
        return check_words([str(v) for v in value], 0)
    if isinstance(value, str):
        return check(value, 0, payload.get("tool_name") == "PowerShell")
    return None


def run(raw):
    reason = check_payload(json.loads(raw))
    if not reason:
        return None
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            "DreamerOS stopped this command: it holds %s. Do not look for another "
            "spelling. Use a step that can be undone, or name the exact command and "
            "why it is needed so the person can run it." % reason
        ),
    }})


def main():
    try:
        out = run(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception as exc:  # fail open, and say so
        sys.stderr.write("gate_destructive_command failed open: %s\n" % type(exc).__name__)
        return 0
    if out:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
