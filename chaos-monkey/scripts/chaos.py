#!/usr/bin/env python3
"""chaos.py - manage chaos-monkey debugging labs.

A lab is a throwaway copy of a project. The original project is only ever read.
Session data (snapshots, answer key) lives outside the lab so that looking
around in the lab does not spoil the exercise.

Standard library only. Needs Python 3.9+ and git.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("CHAOS_HOME", Path.home() / ".chaos-monkey"))
FAMILIES = ["connection-leak", "race-condition", "ci-pipeline",
            "configuration", "container", "slow-query", "other"]
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec)/|(Test|Tests|IT)\.java$|(^|/)test_[^/]*$|\.(test|spec)\.")


class ChaosError(Exception):
    """A problem to show to the user without a traceback."""


# --- helpers ---------------------------------------------------------------

def git(*args, cwd=None, store=None, lab=None, check=True):
    cmd = ["git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
           "-c", "user.name=chaos-lab", "-c", "user.email=chaos-lab@localhost",
           "-c", "core.autocrlf=false"]
    if store:
        cmd += [f"--git-dir={store}", f"--work-tree={lab}"]
        cwd = lab
    done = subprocess.run(cmd + list(args), cwd=cwd, text=True, encoding="utf-8",
                          errors="replace", capture_output=True)
    if check and done.returncode:
        raise ChaosError(f"git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def run(command, lab, log, timeout):
    """Run a shell command in the lab. Returns its exit code (124 on timeout)."""
    env = dict(os.environ, CHAOS_LAB=str(lab))
    with open(log, "ab") as out:
        out.write(f"\n$ {command}\n".encode())
        out.flush()
        extra = {} if os.name == "nt" else {"start_new_session": True}
        proc = subprocess.Popen(command, shell=True, cwd=lab, env=env,
                                stdout=out, stderr=subprocess.STDOUT, **extra)
        try:
            return proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                proc.kill()
            else:
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            return 124


def fingerprint(project):
    """Identify the state of the original project, uncommitted changes included."""
    parts = [git("rev-parse", "HEAD", cwd=project),
             git("status", "--porcelain", cwd=project),
             git("diff", "HEAD", cwd=project)]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


class Session:
    def __init__(self, sid):
        if not re.fullmatch(r"[a-z0-9-]+", sid):
            raise ChaosError(f"invalid session id: {sid}")
        self.id = sid
        self.dir = HOME / "sessions" / sid
        self.lab = HOME / "labs" / sid
        self.store = self.dir / "store.git"
        self.log = self.dir / "run.log"
        self.data = {}

    @classmethod
    def load(cls, sid):
        session = cls(sid)
        try:
            session.data = json.loads((session.dir / "session.json").read_text("utf-8"))
        except FileNotFoundError:
            raise ChaosError(f"no session named {sid}") from None
        if not session.lab.is_dir():
            raise ChaosError(f"the lab of {sid} is gone: {session.lab}")
        return session

    def save(self):
        (self.dir / "session.json").write_text(json.dumps(self.data, indent=2), "utf-8")

    def need(self, *states):
        if self.data["state"] not in states:
            raise ChaosError(f"session is '{self.data['state']}', expected {' or '.join(states)}")

    def snapshot(self, label):
        git("add", "-A", store=self.store, lab=self.lab)
        git("commit", "-q", "--allow-empty", "-m", label, store=self.store, lab=self.lab)
        commit = git("rev-parse", "HEAD", store=self.store, lab=self.lab)
        self.data.setdefault("snapshots", {})[label] = commit
        self.save()
        return commit

    def switch(self, label):
        """Put the lab's files in the state of a snapshot, removing files added since."""
        git("add", "-A", store=self.store, lab=self.lab)
        git("read-tree", "--reset", "-u", self.data["snapshots"][label],
            store=self.store, lab=self.lab)

    def changed(self, a, b):
        out = git("diff", "--name-only", self.data["snapshots"][a],
                  self.data["snapshots"][b], store=self.store, lab=self.lab)
        return out.splitlines()

    def original_untouched(self):
        project = Path(self.data["project"])
        return project.is_dir() and fingerprint(project) == self.data["fingerprint"]

    def fresh_history(self):
        """Give the lab a one-commit history, so git log and git diff hold no spoiler."""
        shutil.rmtree(self.lab / ".git", ignore_errors=True)
        git("init", "-q", "-b", "main", cwd=self.lab)
        git("add", "-A", cwd=self.lab)
        git("commit", "-q", "-m", "Production snapshot", cwd=self.lab)


# --- commands --------------------------------------------------------------

def cmd_start(args):
    project = Path(args.project).resolve()
    if git("rev-parse", "--is-inside-work-tree", cwd=project, check=False) != "true":
        raise ChaosError(f"{project} is not a git repository")
    project = Path(git("rev-parse", "--show-toplevel", cwd=project))
    if not git("rev-parse", "--verify", "-q", "HEAD", cwd=project, check=False):
        raise ChaosError("the project has no commit yet")

    slug = re.sub(r"[^a-z0-9]+", "-", project.name.lower()).strip("-")[:30] or "project"
    session = Session(f"{slug}-{secrets.token_hex(3)}")
    session.dir.mkdir(parents=True)
    session.lab.parent.mkdir(parents=True, exist_ok=True)
    before = fingerprint(project)
    git("clone", "-q", "--no-hardlinks", "--", str(project), str(session.lab))
    shutil.rmtree(session.lab / ".git")
    git("init", "-q", "--bare", str(session.store))
    session.data = {"id": session.id, "state": "unhealthy", "project": str(project),
                    "fingerprint": before, "test": args.test, "timeout": args.timeout,
                    "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    session.snapshot("healthy")

    print(f"session: {session.id}\nlab:     {session.lab}")
    if git("status", "--porcelain", cwd=project):
        print("note:    uncommitted changes in the project are not in the lab")
    code = run(args.test, session.lab, session.log, args.timeout)
    if code:
        raise ChaosError(f"the healthy project does not pass its tests (exit {code}), "
                         f"so no fault should be injected. Log: {session.log}")
    session.data["state"] = "healthy"
    session.save()
    session.fresh_history()
    print("tests:   pass\nstate:   healthy, ready for a fault")


def cmd_seal(args):
    session = Session.load(args.session)
    session.need("healthy")
    probe_source = Path(args.probe).resolve()
    if not probe_source.is_file():
        raise ChaosError(f"probe not found: {probe_source}")
    if session.lab.resolve() in probe_source.parents:
        raise ChaosError("keep the probe outside the lab, it is a spoiler")
    session.snapshot("faulty")
    files = session.changed("healthy", "faulty")
    if not files:
        raise ChaosError("the lab is identical to the healthy project: no fault to seal")

    probe = session.dir / ("probe" + probe_source.suffix)
    if probe != probe_source:
        shutil.copy2(probe_source, probe)
    runner = f'"{sys.executable}" "{probe}"' if probe.suffix == ".py" else f'"{probe}"'
    timeout = session.data["timeout"]
    try:
        session.switch("healthy")
        code = run(runner, session.lab, session.log, timeout)
        if code:
            raise ChaosError(f"the probe must exit 0 on the healthy project, got {code}. Log: {session.log}")
        session.switch("faulty")
        for attempt in range(1, args.runs + 1):
            code = run(runner, session.lab, session.log, timeout)
            if code != 1:
                raise ChaosError(f"the probe must exit 1 on the faulty project, got {code} "
                                 f"on run {attempt}. Log: {session.log}")
    finally:
        session.switch("faulty")
    tests = run(session.data["test"], session.lab, session.log, timeout)

    answer = {"family": args.family, "summary": args.summary, "files": files}
    session.data.update(state="sealed", probe=runner, runs=args.runs, difficulty=args.difficulty,
                        tests_catch_fault=bool(tests), hints=0,
                        answer=base64.b64encode(json.dumps(answer).encode()).decode())
    session.save()
    session.fresh_history()
    print(f"sealed:  healthy probe passes, symptom reproduced {args.runs}/{args.runs}")
    print(f"tests:   {'fail with the fault' if tests else 'still pass with the fault'}")
    print("state:   sealed, the investigation can start")


def cmd_hint(args):
    session = Session.load(args.session)
    session.need("sealed")
    session.data["hints"] += 1
    session.save()
    print(f"hints used: {session.data['hints']}")


def cmd_verify(args):
    session = Session.load(args.session)
    session.need("sealed", "fixed")
    session.snapshot("attempt")
    files = session.changed("faulty", "attempt")
    print("changed files: " + (", ".join(files) or "none"))
    touched_tests = [f for f in files if TEST_PATH.search(f)]
    if touched_tests:
        print("review:  test files changed, check they were not weakened: " + ", ".join(touched_tests))
    timeout = session.data["timeout"]
    passed = 0
    for _ in range(session.data["runs"]):
        code = run(session.data["probe"], session.lab, session.log, timeout)
        if code not in (0, 1):
            raise ChaosError(f"the probe could not run (exit {code}): the project may not build "
                             f"or start. Log: {session.log}")
        passed += code == 0
    tests = run(session.data["test"], session.lab, session.log, timeout)
    ok = passed == session.data["runs"] and tests == 0
    print(f"symptom: gone in {passed}/{session.data['runs']} runs")
    print(f"tests:   {'pass' if tests == 0 else f'fail (exit {tests})'}")
    session.data["state"] = "fixed" if ok else "sealed"
    session.save()
    print(f"result:  {'FIXED' if ok else 'NOT FIXED'}   hints used: {session.data['hints']}")
    return 0 if ok else 1


def cmd_reveal(args):
    session = Session.load(args.session)
    session.need("sealed", "fixed", "restored")
    answer = json.loads(base64.b64decode(session.data["answer"]))
    print(f"family:  {answer['family']}\nfault:   {answer['summary']}\n")
    print(git("diff", session.data["snapshots"]["healthy"], session.data["snapshots"]["faulty"],
              store=session.store, lab=session.lab))


def cmd_restore(args):
    session = Session.load(args.session)
    session.snapshot("before-restore")
    session.switch("healthy")
    clean = not git("diff", "--cached", "--name-only", session.data["snapshots"]["healthy"],
                    store=session.store, lab=session.lab)
    untouched = session.original_untouched()
    session.data["state"] = "restored" if "answer" in session.data else "healthy"
    session.save()
    print(f"lab:      {'identical to the healthy project' if clean else 'NOT fully restored'}")
    print(f"original: {'unchanged since the start' if untouched else 'changed since the start (not by this script)'}")
    return 0 if clean else 1


def cmd_list(_args):
    for path in sorted((HOME / "sessions").glob("*/session.json")):
        data = json.loads(path.read_text("utf-8"))
        print(f"{data['id']}  {data['state']:<9}  {data['created']}  {data['project']}")


def cmd_clean(args):
    session = Session(args.session)
    if not (session.dir / "session.json").is_file():
        raise ChaosError(f"no session named {args.session}")
    for path in (session.lab, session.dir):
        if path.is_symlink():
            raise ChaosError(f"refusing to delete a link: {path}")
        shutil.rmtree(path, ignore_errors=True)
    print(f"deleted session and lab {args.session}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Manage chaos-monkey debugging labs.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("start", help="copy a project into a lab and check that it is healthy")
    p.add_argument("project")
    p.add_argument("--test", required=True, help="command that builds and tests the project")
    p.add_argument("--timeout", type=int, default=900, help="seconds allowed per command")
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("seal", help="prove the fault with a probe, then hide it")
    p.add_argument("session")
    p.add_argument("--probe", required=True, help="script: exit 0 healthy, 1 symptom, other = broken")
    p.add_argument("--family", required=True, choices=FAMILIES)
    p.add_argument("--difficulty", required=True, choices=["easy", "medium", "hard"])
    p.add_argument("--summary", required=True, help="the answer, in one sentence")
    p.add_argument("--runs", type=int, default=3, help="times the probe must agree")
    p.set_defaults(func=cmd_seal)

    for name, func, text in [
            ("hint", cmd_hint, "count one hint"),
            ("verify", cmd_verify, "check the user's fix"),
            ("reveal", cmd_reveal, "print the answer"),
            ("restore", cmd_restore, "put the healthy code back in the lab"),
            ("clean", cmd_clean, "delete a session and its lab")]:
        p = sub.add_parser(name, help=text)
        p.add_argument("session")
        p.set_defaults(func=func)
    sub.add_parser("list", help="list sessions").set_defaults(func=cmd_list)

    args = parser.parse_args(argv)
    if getattr(args, "runs", 1) < 1:
        parser.error("--runs must be at least 1")
    try:
        return args.func(args) or 0
    except ChaosError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
