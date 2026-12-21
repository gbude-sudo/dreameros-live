#!/usr/bin/env python3
"""Install the DreamerOS done check for Mistral Vibe Code, user level.

  python install/vibe/install.py            show what would change
  python install/vibe/install.py --apply    write it

It copies two files to <vibe home>/dreameros/ and appends two hooks to
<vibe home>/hooks.toml. It keeps every hook already there and saves a backup.
A second run changes nothing.
"""

import os
import shlex
import shutil
import sys
import time

try:
    import tomllib
except ImportError:  # Python 3.10 and older
    tomllib = None

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = (
    os.path.join(HERE, "dreameros_vibe_check.py"),
    os.path.join(HERE, "..", "claude-code", "plugin", "done_check.py"),
)
TEMPLATE = """
[[hooks]]
name = "dreameros-test-runs"
type = "post_tool"
match = "re:bash|process_start"
command = '''%(command)s'''
timeout = 20.0
description = "DreamerOS: remember that a test command ran."

[[hooks]]
name = "dreameros-done-check"
type = "post_agent"
command = '''%(command)s'''
timeout = 20.0
description = "DreamerOS: send back an answer whose claims do not match."
"""


def hook_command(target, windows):
    # On Windows, Vibe runs a hook in Git Bash or PowerShell. A line that starts
    # with a quoted path is not a command in PowerShell, so it starts with python.
    if windows:
        return 'python "%s"' % target.replace("\\", "/")
    return "%s %s" % (shlex.quote(sys.executable), shlex.quote(target))


def main(argv):
    home = os.environ.get("VIBE_HOME") or os.path.join(os.path.expanduser("~"), ".vibe")
    folder = os.path.join(home, "dreameros")
    hooks = os.path.join(home, "hooks.toml")
    old = ""
    if os.path.exists(hooks):
        with open(hooks, encoding="utf-8") as handle:
            old = handle.read()
    present = '"dreameros-done-check"' in old
    print("copy 2 files to", folder)
    print("hooks already in" if present else "append 2 hooks to", hooks)
    if "--apply" not in argv:
        print("Nothing written. Add --apply to write it.")
        return 0
    command = hook_command(os.path.join(folder, "dreameros_vibe_check.py"), os.name == "nt")
    added = "" if present else TEMPLATE % {"command": command}
    if tomllib is None:
        print("Python 3.11 or newer is needed. Nothing written.")
        return 1
    try:
        tomllib.loads(old + added)
    except tomllib.TOMLDecodeError as error:
        print("Nothing written. Adding hooks would break %s: %s" % (hooks, error))
        print("Remove a line such as 'hooks = []' from that file, then run this again.")
        return 1
    os.makedirs(folder, exist_ok=True)
    for source in SOURCES:
        shutil.copyfile(source, os.path.join(folder, os.path.basename(source)))
    if not present:
        if old:
            shutil.copyfile(hooks, "%s.%d.bak" % (hooks, int(time.time())))
        with open(hooks, "a", encoding="utf-8") as handle:
            handle.write(added)
    print("Installed. Start a new Vibe session, then run /hooks to see both.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
