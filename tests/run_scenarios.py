#!/usr/bin/env python3
"""End-to-end test: play each fault on the ticket-shop sample with chaos.py.

For each scenario: healthy before, symptom after injection, not fixed while the
fault is there, fixed by a correct patch, original code back after restore.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHAOS = ROOT / "chaos-monkey" / "scripts" / "chaos.py"
SCENARIOS = ROOT / "tests" / "scenarios"
TEST = os.environ.get("SHOP_TEST", "mvn -q -B verify")


def digest(folder):
    """Hash every source file, independently from chaos.py and git."""
    result = {}
    for path in sorted(folder.rglob("*")):
        parts = path.relative_to(folder).parts
        if path.is_file() and parts[0] not in (".git", "target"):
            result["/".join(parts)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def expect(condition, message):
    print(f"  {'ok  ' if condition else 'FAIL'} {message}", flush=True)
    if not condition:
        raise AssertionError(message)


def play(scenario, tmp):
    meta = json.loads((scenario / "scenario.json").read_text())
    env = dict(os.environ, CHAOS_HOME=str(tmp / "home"), SCENARIOS=str(SCENARIOS))
    project = tmp / "ticket-shop"
    shutil.copytree(ROOT / "examples" / "ticket-shop", project, ignore=shutil.ignore_patterns("target"))
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "init"]):
        subprocess.run(git + args, cwd=project, check=True)
    before = digest(project)

    def chaos(*args):
        done = subprocess.run([sys.executable, str(CHAOS), *args], env=env, text=True, capture_output=True)
        return done.returncode, done.stdout + done.stderr

    code, out = chaos("start", str(project), "--test", TEST)
    log = tmp / "home"
    if code:
        for path in log.rglob("run.log"):
            print(path.read_text(errors="replace")[-6000:])
    expect(code == 0, "healthy project passes its tests")
    sid = re.search(r"session: (\S+)", out)[1]
    lab = Path(re.search(r"lab: +(.+)", out)[1])
    run_log = tmp / "home" / "sessions" / sid / "run.log"

    def patch(name):
        subprocess.run(["git", "apply", str(scenario / name)], cwd=lab, check=True)

    try:
        patch("fault.patch")
        code, out = chaos("seal", sid, "--probe", str(scenario / "probe.py"), "--family", meta["family"],
                          "--difficulty", meta["difficulty"], "--summary", meta["summary"])
        print("       " + out.strip().replace("\n", "\n       "))
        expect(code == 0, "probe passes when healthy, symptom reproduced with the fault")
        history = subprocess.run(["git", "log", "-p", "--format=%s"], cwd=lab, text=True, capture_output=True).stdout
        expect(history.count("Production snapshot") == 1 and "\n-" not in history.replace("\n--- ", "\n"),
               "lab history does not show the change")
        code, out = chaos("verify", sid)
        expect(code == 1 and "NOT FIXED" in out, "not accepted while the fault is there")
        patch("fix.patch")
        code, out = chaos("verify", sid)
        expect(code == 0 and "result:  FIXED" in out, "correct fix accepted, tests pass")
        code, out = chaos("restore", sid)
        expect(code == 0 and "unchanged" in out and digest(lab) == before, "restore gives the original code back")
        expect(digest(project) == before, "original project never modified")
    finally:
        text = run_log.read_text(errors="replace")
        for line in re.findall(r"^(?:GET /|event 1-10:|probe could).*", text, re.M):
            print("       | " + line)


def main():
    wanted = sys.argv[1:] or sorted(p.parent.name for p in SCENARIOS.glob("*/scenario.json"))
    failed = []
    for name in wanted:
        print(f"\n== {name}", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            try:
                play(SCENARIOS / name, Path(tmp))
            except AssertionError:
                failed.append(name)
    print(f"\n{len(wanted) - len(failed)}/{len(wanted)} scenarios passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
