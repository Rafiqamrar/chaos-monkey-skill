# Fault catalogue

Recipes, not patches: adapt one to code that exists in the project. The examples use Java and Spring Boot, but the ideas carry over.

Contents: [choosing](#choosing) · [connection leak](#connection-leak) · [race condition](#race-condition) · [slow query](#slow-query) · [configuration](#configuration) · [container](#container) · [CI pipeline](#ci-pipeline) · [writing a probe](#writing-a-probe)

Reverting is the same for all of them: `chaos.py restore <session>`.

## Choosing

| Level | The symptom | The search |
|---|---|---|
| Easy | appears on every request, close to the cause | one file, the log points near it |
| Medium | needs a sequence or some volume | two layers, the log shows a consequence |
| Hard | needs concurrency or timing, tests still pass | several plausible causes to rule out |

A good fault looks like a reasonable change, has one clear root cause, and shows itself in something observable. Avoid syntax errors, random failures and anything a compiler reports. For medium and hard, prefer faults that the existing tests miss: that gap becomes the best line of the postmortem.

## Connection leak

- **Fits**: code that takes a connection, stream, HTTP client or lock itself.
- **Inject**: replace try-with-resources with a manual `close()` that an early return or an exception skips. Leaking only on a rare path, such as a 404, makes it medium.
- **Symptom**: works after a restart, then every endpoint times out, including unrelated ones.
- **Reproduce**: call the leaking path more times than the pool size, then call another endpoint. A short `connection-timeout` in the healthy project keeps the probe fast.
- **Evidence**: HikariCP "Connection is not available, request timed out", `hikaricp.connections.active` stuck at the maximum, idle sessions in `pg_stat_activity`.
- **Real fix**: always release the resource. A bigger pool only delays the failure.

## Race condition

- **Fits**: stock, balance, quota, unique names, anything read and then written.
- **Inject**: split an atomic `UPDATE ... WHERE remaining >= ?` into a read, a check and a write. Or drop a lock, a version column or a unique constraint.
- **Symptom**: totals that do not add up, with no error in the log.
- **Reproduce**: many parallel requests on one row, over several rounds, then compare the totals in the database. Repeat until it fails every time.
- **Evidence**: more accepted requests than stock, close timestamps on the same row.
- **Real fix**: atomic update, row lock, optimistic version or database constraint. `synchronized` fails as soon as there are two instances.

## Slow query

- **Fits**: any search or list endpoint on a table that can grow.
- **Inject**: wrap an indexed column in a function, drop an index from the schema, or replace a join with one query per row.
- **Symptom**: fine on small data, latency grows with the table.
- **Reproduce**: insert enough rows (often 100,000 or more), then measure the median of several calls. Keep a wide gap between the healthy time, the threshold and the faulty time, so that a slow machine does not change the verdict.
- **Evidence**: `EXPLAIN (ANALYZE, BUFFERS)` showing a sequential scan, `pg_stat_statements`, repeated queries in the SQL log.
- **Real fix**: matching index or rewritten query. A cache only hides it.

## Configuration

- **Fits**: profiles, environment variables, timeouts, pool sizes.
- **Inject**: rename a variable on one side only so that a default takes over, swap seconds and milliseconds, set a pool smaller than what one request needs, or let a profile override a value.
- **Symptom**: works in one environment, fails or slows down in the other.
- **Reproduce**: start the app with the affected profile or variables and call one endpoint.
- **Evidence**: startup log, active profile, the effective value from the running app.
- **Real fix**: correct the value and make the app fail at startup when it is missing.

## Container

- **Fits**: a project with a Dockerfile or a Compose file, on a machine where Docker runs.
- **Inject**: a health check on the wrong port, `localhost` instead of the service name, a memory limit below what the JVM needs, a file the non-root user cannot read, a missing `depends_on` condition.
- **Symptom**: restart loop, unhealthy status, or a connection refused only inside the container.
- **Reproduce**: build and start with a project name of its own (`docker compose -p <session>`), wait for the state, then remove only that project.
- **Evidence**: `docker compose ps`, `docker logs`, `docker inspect` (exit code 137 means killed, often for memory).
- **Real fix**: correct the setting. `restart: always` is not a fix.

## CI pipeline

- **Fits**: a project with GitHub Actions or GitLab CI.
- **Inject**: a cache key that ignores the lock file, a wrong runtime version, a service without a health check, a step that swallows its exit code with `|| true`, an artifact path that no longer matches.
- **Symptom**: red pipeline for a reason unrelated to the last commit, or worse, green while tests fail.
- **Reproduce**: run the job's commands in the lab, or the whole job with a local runner such as `act` if present. Never push to the user's repository to trigger it.
- **Evidence**: the output of each step, and what differs from a clean machine.
- **Real fix**: correct the step and make the failure visible.

## Writing a probe

- Read the lab path from the `CHAOS_LAB` environment variable. Build first, because the source has just changed.
- Pick a free port, wait until the app answers, and always stop it, also on failure.
- Reset the test data at the start, in a database that you created for the drill. Refuse any host that is not local.
- Catch every unexpected error and exit `3`. Otherwise a build failure looks like the symptom.
- Test behaviour that users see, not the code, so that any correct fix passes.
- Print the measured values: they feed the incident report.

```python
def main(check):
    try:
        with running_app() as app:
            healthy = check(app)
    except Exception as error:
        print(f"probe could not run: {error!r}")
        sys.exit(3)
    sys.exit(0 if healthy else 1)
```
