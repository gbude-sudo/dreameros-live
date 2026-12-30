# Three pieces the shared rules lack (PROPOSED v0.1.0)

STATUS: PROPOSED. The owner ratifies. Nothing here is live. The build does not
read this file.

Base: origin/main 850e002, source v2.10.0, 45 rules.

## Why

One private repository holds these three pieces in a file that only Claude
Code loads. The boot canon source reaches every AI tool. A rule that lives in
one tool only is a defect under R26.

Each piece joins a rule that exists. The rule count stays at 45. No text is
removed.

## 1. Ask why the person says it now

Where: the part of the rules that says to absorb the whole message (step 1,
"ABSORB IT WHOLE"). Add after it:

> Then ask why the person says this now. Timing, tone and repetition describe
> the state of the work. Repetition means the last reply missed something: find
> it, and do not give the same answer again more firmly. Frustration usually
> means a question was treated as a task. A message about how the work is going
> is a defect report about the method, so repair the method.

What changes: a tool that repeats its last answer breaks a written rule.

## 2. Say why plain words matter

Where: the plain-English part of the public language rule. Add:

> The reason is not style. A short active sentence holds one claim, so a reader
> can check it or refuse it. A long sentence can hide a claim that nobody can
> test.

What changes: the rule carries its reason, so a tool can apply it to a case the
rule does not list.

## 3. Read which refusal you got

Where: R1g, after the sentence about a 401. That sentence stays. Add:

> When a service gives a different code for each cause, read the code and its
> text before you decide. A common pattern is: 503, the server has no key set;
> 401, a key is set and you sent none; 403, a key is set and yours is wrong.
> Confirm the pattern in the service's own documentation or code first. An
> outage can also answer 503.

What changes: a tool does not report a missing setting when it only failed to
sign in.

## Checked before writing

- Searched the source for "why now", "repetition", "frustration", "testable",
  "503" and "403". Pieces 1 and 2 have no match that says this. R1g names 401
  and 403 but not the three-way reading.

## If ratified

1. Edit `bootpack/SOURCE-dreameros-boot-canon.md` only, and raise the version.
2. Rebuild the carriers with `bootpack/build-boot-pack.ps1`.
3. Update the version and hash in `bootpack/known-good-source-floor.json`.
4. Change the version pin in the gateway and deploy it. Until that deploy, no
   tool receives the new text.
5. Refresh the installed copies on each machine.
