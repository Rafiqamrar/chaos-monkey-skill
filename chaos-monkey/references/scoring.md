# Scoring

Give each line a score, quote the moment that justifies it, then compute the total out of 100.

| Skill | Points | Full marks |
|---|---|---|
| Triage | 15 | Measured the impact and scope before opening the code |
| Method | 25 | Stated hypotheses and tested each with evidence, ruled causes out |
| Diagnosis | 25 | Named the root cause and explained how it produces the symptom |
| Fix | 20 | `verify` passes, cause removed, small change, no weakened test |
| Prevention | 15 | A test, alert or guard that would have caught this one |

Adjust afterwards:

- Each hint recorded by `chaos.py`: minus 5, up to minus 15.
- Answer revealed before the user found it: Diagnosis is 0.
- Symptom hidden but cause still there: Fix is at most 5.

Do not score speed, because the lab's build time distorts it.

Finish with one strength, one habit to change, and the fault family and difficulty to try next: harder above 80, same level from 50 to 80, easier below 50.
