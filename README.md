# chaos-monkey-skill

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

A Claude skill that trains you to debug production incidents on your own code. It copies your project into a lab, hides one realistic fault, and hands you an incident report. You investigate, fix it, and write the postmortem.

## How a session goes

1. **Prepare**: the project's last commit is copied to a lab and its tests must pass.
2. **Inject**: one fault is added to the lab, and a probe proves that it causes a symptom.
3. **Investigate**: you get symptoms and real logs, never the cause. Hints come only when you ask.
4. **Fix**: the probe and the tests must pass. Any correct fix is accepted.
5. **Debrief**: guided postmortem, score out of 100, and a short version to tell in interviews.

Fault families: connection leak, race condition, slow query, configuration, container, CI pipeline. Levels: easy, medium, hard.

## Example

This shortened exchange uses measurements from this repository's sample app:

```
You:    chaos-monkey on ./ticket-shop, medium

Claude: INCIDENT ticket-shop-4f1a9c     Severity: SEV1
        Reported: "The whole site is down. It was fine after the last restart."
        Impact:   every endpoint answers 500 after about 2 s
        Your move: what do you check first?

You:    is the database up? show me its sessions
Claude: [runs the query in the lab and shows the output]
...
Claude: symptom: gone in 3/3 runs
        tests:   pass
        result:  FIXED   hints used: 1
```

## Install

Needs git, Python 3.9+ and whatever your project needs to run.

**Claude Code**

```bash
git clone https://github.com/Rafiqamrar/chaos-monkey-skill.git
mkdir -p ~/.claude/skills
cp -r chaos-monkey-skill/chaos-monkey ~/.claude/skills/
```

**Claude app**: zip the `chaos-monkey` folder and upload it as a skill in the settings, if your plan allows custom skills.

Then ask: `chaos-monkey on this project, medium difficulty`.

## Safety

- Your project is only read. Faults go into a copy under `~/.chaos-monkey/labs`.
- Uncommitted and ignored files, such as `.env`, are not copied.
- The skill tells Claude to use local or disposable services only. This is an instruction, not a sandbox: do not run a drill in a shell that holds production credentials.
- `restore` brings the healthy code back, and `clean` deletes the lab.

**Spoilers:** Claude makes the change with tools you may be able to see. Keep tool details collapsed until the debrief. The stored answer is only encoded, not encrypted.

## The lab script

Claude runs it for you, but it also works alone:

| Command | What it does |
|---|---|
| `start <project> --test "<command>"` | Copies the project and checks that it is healthy |
| `seal <session> --probe <file> ...` | Proves the fault, then hides it |
| `hint` / `verify` / `reveal <session>` | Counts a hint, checks the fix, shows the answer |
| `restore` / `clean <session>` | Puts the healthy code back, deletes the lab |
| `list` | Lists the sessions |

## Development

```
chaos-monkey/           the skill
examples/ticket-shop/   sample app: Java 21, Spring Boot, PostgreSQL
tests/                  script tests and end-to-end scenarios
```

```bash
pip install pyyaml
python3 tests/validate_skill.py
python3 -m unittest discover tests

# Needs Java 21, Maven, psql and a disposable local PostgreSQL. Drops the sample's tables.
docker compose -f examples/ticket-shop/compose.yaml up -d db
python3 tests/run_scenarios.py
```

The scenarios play a connection leak, a race condition and a slow query from start to finish. The configuration, container and CI families are documented recipes without an automated scenario.

Reading `tests/scenarios` spoils those three faults on the sample app.

## License

[MIT](LICENSE). Not affiliated with Netflix or its Chaos Monkey tool.
