"""Fast tests of chaos.py on a tiny project. Run: python3 -m unittest discover tests"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "chaos-monkey" / "scripts"))
import chaos  # noqa: E402

PY = f'"{sys.executable}"'
PROBE = """import os, sys
sys.path.insert(0, os.environ["CHAOS_LAB"])
sys.dont_write_bytecode = True
import calc
sys.exit(0 if calc.add(-1, 1) == 0 else 1)
"""


class ChaosTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patcher = mock.patch.object(chaos, "HOME", self.tmp / "home with space")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.project = self.tmp / "My Project"
        self.project.mkdir()
        (self.project / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        (self.project / "test_calc.py").write_text("import calc\nassert calc.add(1, 2) == 3\n")
        (self.project / ".gitignore").write_text("__pycache__/\n.env\n")
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "init"]):
            chaos.git(*args, cwd=self.project)
        self.probe = self.tmp / "p.py"
        self.probe.write_text(PROBE)
        self.test_cmd = f"{PY} -B test_calc.py"

    def call(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = chaos.main([str(a) for a in args])
        return code, out.getvalue()

    def start(self):
        code, out = self.call("start", self.project, "--test", self.test_cmd)
        self.assertEqual(code, 0, out)
        sid = out.split()[1]
        return sid, chaos.Session.load(sid).lab

    def seal(self, sid, probe=None):
        return self.call("seal", sid, "--probe", probe or self.probe, "--family", "other",
                         "--difficulty", "easy", "--summary", "add loses the sign", "--runs", 2)

    def break_lab(self, lab):
        (lab / "calc.py").write_text("def add(a, b):\n    return abs(a) + abs(b)\n")

    def test_full_round(self):
        (self.project / ".env").write_text("SECRET=1")
        sid, lab = self.start()
        self.assertFalse((lab / ".env").exists(), "ignored files must stay out of the lab")
        self.break_lab(lab)
        code, out = self.seal(sid)
        self.assertEqual(code, 0, out)
        self.assertIn("still pass", out)
        self.assertNotIn("loses the sign", (chaos.HOME / "sessions" / sid / "session.json").read_text())
        self.assertEqual(chaos.git("status", "--porcelain", cwd=lab), "")
        self.assertEqual(chaos.git("rev-list", "--count", "HEAD", cwd=lab), "1")
        self.assertEqual(self.call("verify", sid)[0], 1)
        self.call("hint", sid)
        (lab / "calc.py").write_text("def add(a, b):\n    return b + a\n")
        (lab / "notes.txt").write_text("added by the user")
        code, out = self.call("verify", sid)
        self.assertEqual(code, 0, out)
        self.assertIn("hints used: 1", out)
        code, out = self.call("reveal", sid)
        self.assertIn("loses the sign", out)
        self.assertIn("abs(a)", out)
        code, out = self.call("restore", sid)
        self.assertEqual(code, 0, out)
        self.assertIn("unchanged", out)
        self.assertFalse((lab / "notes.txt").exists())
        self.assertEqual((lab / "calc.py").read_bytes(), (self.project / "calc.py").read_bytes())
        self.assertEqual(self.call("clean", sid)[0], 0)
        self.assertFalse(lab.exists())
        self.assertTrue((self.project / "calc.py").exists())

    def test_unhealthy_project_is_refused(self):
        code, out = self.call("start", self.project, "--test", f'{PY} -c "raise SystemExit(4)"')
        self.assertEqual(code, 2)
        self.assertIn("exit 4", out)
        sid = out.split()[1]
        self.assertEqual(self.seal(sid)[0], 2)

    def test_not_a_git_repository(self):
        self.assertEqual(self.call("start", self.tmp, "--test", "true")[0], 2)

    def test_seal_needs_a_change(self):
        sid, _ = self.start()
        code, out = self.seal(sid)
        self.assertEqual(code, 2)
        self.assertIn("no fault", out)

    def test_seal_refuses_bad_probes_and_can_be_retried(self):
        sid, lab = self.start()
        self.break_lab(lab)
        for body, message in (("raise SystemExit(0)", "must exit 1"),
                              ("raise SystemExit(1)", "must exit 0"),
                              ("raise SystemExit(3)", "must exit 0")):
            bad = self.tmp / "bad.py"
            bad.write_text(body)
            code, out = self.seal(sid, bad)
            self.assertEqual(code, 2)
            self.assertIn(message, out)
            self.assertIn("abs(a)", (lab / "calc.py").read_text(), "the fault must still be there")
        self.assertEqual(self.seal(sid)[0], 0)

    def test_weakened_tests_are_flagged(self):
        sid, lab = self.start()
        self.break_lab(lab)
        self.seal(sid)
        (lab / "test_calc.py").write_text("")
        code, out = self.call("verify", sid)
        self.assertEqual(code, 1)
        self.assertIn("review:", out)

    def test_change_in_original_is_reported(self):
        sid, _ = self.start()
        (self.project / "calc.py").write_text("x = 1\n")
        self.assertIn("changed since the start", self.call("restore", sid)[1])

    @unittest.skipIf(os.name == "nt", "POSIX process groups")
    def test_timeout_stops_the_command(self):
        code, out = self.call("start", self.project, "--timeout", 1, "--test", "sleep 30")
        self.assertEqual(code, 2)
        self.assertIn("exit 124", out)

    def test_session_id_cannot_escape(self):
        code, _ = self.call("clean", "../../x")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
