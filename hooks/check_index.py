"""Optional staged-blob check, with no edits or external viewers. Git >= 2.30."""
import os
import re
import subprocess
import sys

MAX = 8 << 20
FORBIDDEN = re.compile(
    rb"(^|/)(?:\.env(?:\..*)?|\.ssh|\.aws|\.gitmodules|\.work|private|receipts|"
    rb"credentials(?:\.json)?|\.codex/(?:hooks\.json|config\.toml)|"
    rb".*\.(?:p12|pem|key|pfx|sqlite3?|log)|(?:history|journal)\.json)(?:/|$)", re.I)
PATTERNS = (
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    rb"(?:github_pat_\w{20,}|gh[pousr]_[A-Za-z0-9]{24,}|sk-(?:proj-)?[\w-]{24,}|AKIA[A-Z0-9]{16})",
    rb"(?:password|token|api[_-]?key|secret)['\"]?\s*[:=]\s*['\"][\w+/=-]{20,}['\"]",
    rb"https?://[^/ \r\n:]+:[^/ \r\n]+@",
    rb"(?:libfile_[\w-]{12,}|appgprj_[0-9a-z]{16,})",
)


def git(*args):
    proc = subprocess.run(["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *args],
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    if proc.returncode:
        raise ValueError("index read failed")
    return proc.stdout


def inspect():
    changed = set(git("diff", "--cached", "--name-only", "--no-ext-diff", "--no-textconv",
                      "--no-renames", "--diff-filter=ACMTU", "-z").split(b"\0")) - {b""}
    examined, problems = set(), 0
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        meta, path = row.split(b"\t", 1)
        if path not in changed:
            continue
        mode, key, stage = meta.split()
        examined.add(path)
        why = None
        if stage != b"0" or mode not in (b"100644", b"100755") or not re.fullmatch(b"[0-9a-f]{40,64}", key):
            why = "unsupported entry"
        elif FORBIDDEN.search(path):
            why = "private path"
        elif int(git("cat-file", "-s", key.decode("ascii"))) > MAX:
            why = "blob over 8 MiB"
        else:
            body = git("cat-file", "blob", key.decode("ascii"))
            if any(re.search(pattern, body, re.I) for pattern in PATTERNS):
                why = "review possible secret"
        if why:
            problems += 1
            print(why, ascii(os.fsdecode(path))[:256], file=sys.stderr)
    if changed != examined:
        raise ValueError("staged entries changed")
    print(f"checked {len(examined)} staged paths, {problems} to review")
    return int(bool(problems))


if __name__ == "__main__":
    try:
        sys.exit(inspect())
    except (OSError, subprocess.SubprocessError, ValueError):
        sys.exit("refused: use a stable Git index and inspect it manually")
