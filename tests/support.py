"""Subprocess fixtures with no ambient credentials or project imports."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

KIT = Path(__file__).resolve().parents[1]
WC = KIT / "tools/workcycle"
FLEET = KIT / "tools/fleet"
PY = [sys.executable, "-IB", "-X", "utf8"]


def env(tmp):
    keep = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "LANG")
    return {**{key: os.environ[key] for key in keep if key in os.environ},
            "HOME": str(tmp), "USERPROFILE": str(tmp), "TMPDIR": str(tmp),
            "TEMP": str(tmp), "TMP": str(tmp), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"}


def load(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_bytes(json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    return path


class Trial(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="adk 試験 ")
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        self.root = self.tmp / "案件 A"

    def invoke(self, *args, rc=0, data=b"", cwd=None, timeout=120):
        proc = subprocess.run(list(map(str, args)), cwd=cwd or self.tmp, env=env(self.tmp),
                              input=data, capture_output=True, timeout=timeout)
        self.assertEqual(proc.returncode, rc, (args, proc.stdout[-400:], proc.stderr[-650:]))
        self.assertNotIn(b"Traceback", proc.stderr)
        return proc

    def command(self, *args, rc=0):
        p = self.invoke(*PY, *args, rc=rc)
        if rc == 2:
            self.assertFalse(p.stdout)
            return p.stderr.decode("utf8")
        return json.loads(p.stdout)

    def kit(self, *args, **kw):
        return self.command(KIT / "kit.py", *args, **kw)

    def session(self, action, *args, **kw):
        return self.kit(action, self.root, *args, **kw)

    def guarded(self, action, state, *args, **kw):
        return self.session(action, "--expect", state["checkpoint"], *args, **kw)

    def fleet(self, op, *args, **kw):
        return self.command(FLEET / "flow.py", op, self.root / "fleet", *args, **kw)
