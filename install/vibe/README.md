# DreamerOS for Mistral Vibe Code

Vibe is Mistral's coding tool for the terminal. This folder adds the DreamerOS
done check to it. When the agent says work is pushed, saved, added or tested,
the check reads the real Git and file state. If the claim does not match, the
answer goes back to the agent once, with the reason, before the turn ends.

Nothing leaves the machine. No DreamerOS account is needed for this check.

## Install

    python install/vibe/install.py            # shows the change, writes nothing
    python install/vibe/install.py --apply    # writes it

Start a new Vibe session and run `/hooks`. You see `dreameros-test-runs` and
`dreameros-done-check`. To remove them, delete those two entries with `x`.

## Limits

- The installer needs Python 3.11 or newer. It writes nothing if your hooks file
  would stop loading.
- A sentence such as "the CI tests passed yesterday" can cause one extra retry.
- Vibe Code CLI only. Read against mistral-vibe 3.2.7 on 2026-12-21.
- The check compares four kinds of claim. It does not judge the answer.
- "Tests pass" is matched to a test command that ran, not to its result.
- The hook was run through Vibe's own hook runner. It was not yet run in a
  full session with a Mistral account, or on Windows.
