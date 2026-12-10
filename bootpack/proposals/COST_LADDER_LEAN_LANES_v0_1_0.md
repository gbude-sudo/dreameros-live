# Cost ladder and small-model lanes, one rule (PROPOSED v0.1.0)

STATUS: PROPOSED. UNRATIFIED. NOT IN FORCE. The Human Conductor ratifies canon.
This file is not read by the build. It changes no rule. It does not change
bootpack/SOURCE-dreameros-boot-canon.md.

Receipt zero and author session: recorded in DreamerOS.
Base: origin/main 9451897 (source v2.7.0).

Every reading below has its UTC time and its instrument. A reading older
than five minutes is a recall (R1j). Read it again before you act on it.

## 1. The two rules that pull apart

R30 rung 4 in the source says a lane is only for a large batch of
independent items (start value: 10 or more).

A later order from the Human Conductor (2026-12-09) says: use small-model
lanes for checks every time, use DreamerOS every time, and use every free
tool before a paid one. His words are kept in the private record.

Both orders want the same thing: the same truth for less cost. They differ
on one point only. R30 treats a lane as costly. The later order treats a
lane as the default for checks.

## 2. Why a lane is costly today

Reading, 2026-12-10T16:57Z, harness usage lines: two small-model lanes that
ran one command each printed 211,728 and 210,303 tokens.

Reading, 2026-12-10T16:57:42Z, `wc -c` over the project rule files that this
venue loads: 480,795 bytes. At about four bytes for each token, that is
about 120,000 tokens. So a little over half of each lane's cost is rule
files. The rest was not measured; tool and skill lists are the likely part.

## 3. What the vendor documents

Source: code.claude.com/docs/en/sub-agents.md, read whole with a plain web
request, HTTP 200, 2026-12-10T16:55:39Z.

- A subagent loads every level of the rule files that the main conversation
  loads.
- A subagent whose definition sets `omitClaudeMd: true` starts without the
  user, project and local rule files. Managed policy files still load.
  The page says to use it for subagents that take everything they need from
  the delegation prompt. It needs Claude Code v2.1.271 or later.
- The page also says the main conversation still has the rules when it
  reads the lane's result, and that a rule a lane must follow is restated in
  the delegation prompt.
- Model order: the call's own model, then the definition, then the
  environment setting, then the main conversation's model.

## 4. The proposed wording

Replace R30 rung 4 with:

      4  A LEAN LANE       checks that need a model (reading, sorting,
                           probing across files) go to a small-model lane
                           every time. The lane's definition starts
                           without the project rule files where the engine
                           offers that switch, has a short tool list, and
                           names its model. The delegation prompt restates
                           each rule the lane must follow: gather only,
                           never print a secret, a time limit. Report the
                           token count the harness prints. A check that
                           rung 0 or rung 1 answers in full still runs
                           there, because a command costs no tokens.

Add to R7a, after the small tier line:

      A lane that gathers does not need the rule book. The thread that
      reads its report has the rule book and checks the lines a conclusion
      rests on.

Add one sentence to BOOT CHECK step 1:

      Each turn that matters calls a DreamerOS tool and shows its receipt
      id, or says that DreamerOS did not check it and names the tool that
      failed.

Nothing is removed. The ten-item start value moves to the private record
as history.

## 5. What is not proven

- The switch was added to one gather definition inside a running cloud
  session at 2026-12-10T16:57Z. The next lane still printed 211,728 tokens.
  A running session may read definitions only at start. That was not
  measured. The proof is the token count of the first lane in a new session.
- No second engine reviewed this wording. Two requests to another vendor's
  model through DreamerOS returned no answer within 40 seconds each
  (2026-12-10T16:55Z and 16:56Z).
- Other engines (Codex, Cursor) may have no such switch. Where there is
  none, the written rule is the floor and the cost is reported.

## 6. Risks

1. A lean lane does not see the secret rule unless the prompt restates it.
2. A lean lane reads a subfolder's rule file when it works there, so the
   saving is smaller in a repository with its own rule file.
3. "Every time" can still spend tokens on a check a command could answer.
   The last sentence of the new rung 4 is the guard.
