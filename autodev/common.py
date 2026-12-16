"""Narrow process and data boundaries shared by the command-line tools."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

KIT = Path(__file__).resolve().parents[1]
WC = KIT / "tools" / "workcycle"
FLEET = KIT / "tools" / "fleet"
CYCLE = WC / "cycle.py"
FLOW = FLEET / "flow.py"
RUNNER = FLEET / "adapter" / "local.py"
CORES = {
    CYCLE: "c23c7d992ea3b225566047df53b866bb6e8d7c19dece3023b71af0c1ce238ae2",
    FLOW: "7a641f37c071fa3f19d694875991d1342911a25ff253f94b1f7e1c4e63126dd3",
    RUNNER: "28247de783d974bc52d5d8d89e96e3e88940092abbd376059fc251a5d486998a",
}
ADAPTERS = {
    "brief@2": (WC / "adapters/brief-2", "85c42008fdcb34b139bebcf480ec1f3ca5a60ecd4a883c711540224f0ced58b7"),
    "totals@1": (WC / "adapters/totals-1", "2470a6c30d316f591aec9818373c5e566ce3b11f3a70648663a041ea750b52b7"),
    "observations@1": (KIT / "adapters/observations", "c31fb1365b93753f7929b50e308a67ec62866678a9cf4ef1fcc46529c03f05dc"),
    "fleet-result@1": (KIT / "adapters/fleet-result", "a95450ac4b6c7411da1643ee6473a57ae06c6c421a94d6edd64b1c7383b878f4"),
}


class Refused(ValueError):
    """Report a rejected operation without a traceback."""


def need(ok, message):
    if not ok:
        raise Refused(message)


def unique(pairs):
    need(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def invalid_number(_):
    raise Refused("invalid number")


def parse(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid_number)


def encode(data, *, pretty=False):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      indent=2 if pretty else None, separators=None if pretty else (",", ":")).encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def hash_obj(obj):
    return digest(encode(obj))


def is_sha(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


def path_of(path):
    raw = Path(path).absolute()
    p = Path(os.path.abspath(raw))
    need(p == raw.resolve() and p == p.resolve() and
         not any(item.is_symlink() for item in (raw, *raw.parents)), "linked paths are not permitted")
    return p


def read(path, limit=8 << 20):
    p = path_of(path)
    s = p.lstat()
    need(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_size <= limit, "expected one bounded regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(p, flags), "rb") as f:
        before = os.fstat(f.fileno())
        need(os.path.samestat(s, before) and before.st_nlink == 1, "input replaced before read")
        data = f.read(limit + 1)
        after = os.fstat(f.fileno())
    need(len(data) == s.st_size == after.st_size and len(data) <= limit and
         s.st_mtime_ns == after.st_mtime_ns and after.st_nlink == 1, "input changed or too large")
    return data


def load(path, limit=8 << 20):
    return parse(read(path, limit))


def save(path, obj):
    p = path_of(path)
    body = encode(obj, pretty=True) + b"\n"
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(body)
    return digest(body)


def fresh(path):
    p = path_of(path)
    need(not p.is_relative_to(KIT) or p.is_relative_to(KIT / ".work"),
         "choose a separate working directory or .work/")
    p.mkdir(exist_ok=True, parents=True, mode=0o700)
    need(not any(p.iterdir()), "use a new or empty directory")
    return p


def pin(path, expected):
    need(digest(read(path)) == expected, f"changed tool: {path.name}")


def execute(script, *args, codes=(0,), timeout=50, cwd=None):
    # Run only named, reviewed executables. No shell, inherited API keys or implicit installs.
    if script in CORES:
        pin(script, CORES[script])
    keep = ("SYSTEMROOT", "WINDIR", "COMSPEC", "TMPDIR", "TMP", "TEMP")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    command = [sys.executable, "-IB", "-X", "utf8", str(script), *map(str, args)]
    p = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                       cwd=cwd or KIT, timeout=timeout)
    need(p.returncode in codes, f"{script.name} refused: " + p.stderr.decode("utf-8", "replace")[:320])
    return parse(p.stdout)


def wc(root, *args, **opt):
    return execute(CYCLE, "--root", root / "ledger", *args, **opt)


def flow(root, verb, *args):
    return execute(FLOW, verb, root / "fleet", *args)
