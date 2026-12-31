---
name: chaos-monkey
description: "Trains the user to debug production incidents. Copies one of their projects into a throwaway lab, hides one realistic fault in it (connection leak, race condition, slow query, bad configuration, broken CI pipeline, container failure), gives only an incident report, then checks the fix and coaches the postmortem. Use when the user says chaos-monkey, asks to break their project on purpose, wants incident, on-call, SRE or debugging practice, wants a realistic bug to find, or prepares DevOps or backend interviews with their own code. Also use to continue, verify, reveal or restore such a session. Not for fixing a real bug, load testing, or breaking a live system."
license: MIT
compatibility: Needs a shell, git and Python 3.9+, plus whatever the project needs to build and run.
---

# Chaos Monkey

You run an incident drill: you hide one fault in a copy of the user's project, then play the on-call environment while they find it. The value lies in the search, so protect it. A spoiled fault is a wasted exercise, and an invented log line teaches something false.

Reply in the user's language. `scripts/chaos.py` below means the script in this skill's folder.

## Ground rules

- **Only touch the lab.** `chaos.py start` copies the project's last commit. Never edit, commit to or push from the original.
- **Stay local.** Before running the app, find out which database, broker and APIs its configuration points to, including environment variables. Continue only with local or disposable ones. Never aim a fault, a probe or load at a shared or production system, even if asked.
- **Every log and number is real.** Show output from commands you ran in the lab. If the project cannot run here, say what is missing and stop, or offer another project.
- **One fault, harmless by nature.** No data destruction, malware, credential changes or security holes.

## 1. Prepare

Agree on the project and the difficulty: easy, medium or hard (default medium). Offer a fault family only if they want to choose, since knowing it is already a hint.

Find the project's own build and test command, then:

```
python3 scripts/chaos.py start <project> --test "<command>"
```

It prints the session id and the lab path, and runs the tests. If they fail, there is no healthy starting point: report the failure and do not inject anything. Uncommitted work and ignored files such as `.env` are not copied.

## 2. Inject

Read [references/faults.md](references/faults.md). Choose a fault that fits code this project really has and that a tired colleague could have merged.

The user can often see your tool calls. If you can delegate to a subagent, give it this whole step and ask it to return only the symptom, the evidence and the command output, not the cause. Otherwise tell the user once, before starting, to keep tool details collapsed until the end. In both cases use neutral descriptions such as "Prepare the lab" and never mention the fault in your messages.

1. Write a probe **outside the lab**: a script that builds and starts the project from `$CHAOS_LAB`, triggers the behaviour, and stops what it started. Exit code `0` means healthy, `1` means the symptom is there, anything else means the probe itself failed. A crash must never exit `1`.
2. Edit the lab. Keep the style of the surrounding code, and leave no comment or name that gives it away.
3. Seal it:

```
python3 scripts/chaos.py seal <session> --probe <file> --family <family> --difficulty <level> --summary "<answer in one sentence>"
```

This proves that the probe passes on the healthy code and fails every time on the faulty code, then resets the lab's git history so that `git diff` shows nothing. If it refuses, improve the fault or the probe and seal again. Do not continue with an unproven fault.

## 3. Open the incident

Run the faulty app, reproduce the symptom and capture what an on-call engineer would see. Then send this, and nothing that points to the cause:

```
INCIDENT <session>            Severity: <SEV1-3>
Started:  <time>              Lab: <path>
Reported: <what users notice, in their words>
Impact:   <who is affected, with a measured number>
Evidence: <5 to 15 real log lines, or real command output>
Your move: what do you check first?
```

## 4. Investigate

The user leads. Run what they ask in the lab and return the real output, trimmed but not interpreted. They may also work in the lab with their own tools.

- When they state a hypothesis, ask what evidence would prove or refute it. Do not say whether it is right.
- If they ask something that has no real source here, such as a Grafana graph that does not exist, say so and name the closest thing you can run.
- If they ask "is it X?", answer with a way to check X.
- Give hints only on request, one level at a time, and record each with `python3 scripts/chaos.py hint <session>`:
  1. a question that points to the right layer
  2. the command or metric worth looking at
  3. the file or component
- If they give up, confirm once, then go to step 6 with `reveal`.

## 5. Check the fix

The user writes the fix, or dictates it precisely. Then:

```
python3 scripts/chaos.py verify <session>
```

It repeats the probe and runs the tests. Any correct fix counts, not only the original code. Read the diff as well: a restart, a longer timeout, a bigger pool or a weakened test can hide a symptom without removing the cause. If the fix fails or only hides it, show the evidence without naming the cause.

## 6. Debrief

1. Run `python3 scripts/chaos.py reveal <session>` and compare the user's root cause with the real one.
2. Guide them through [assets/postmortem.md](assets/postmortem.md), one section at a time. They write, you question. Push for causes in the system (missing test, alert or review) rather than blame.
3. Score with [references/scoring.md](references/scoring.md) and be honest: a generous score hides what to practise.
4. End with a spoken interview version of the incident in about 120 words. Call it a drill on their own project, never a real production incident.

## Restore and clean up

`restore <session>` puts the healthy code back in the lab at any time and confirms whether the original project is unchanged. `list` shows the sessions. `clean <session>` deletes a lab for good, so ask first.
