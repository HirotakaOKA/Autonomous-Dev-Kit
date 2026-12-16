"""Run an explicitly trusted local Python validator on a disposable copy.

Standalone, no shell, no imports from the workflow. This does not sandbox code.
Only use reviewed validators, inputs and a trusted local account/environment.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata


LIMIT = 1 << 20
INPUT_LIMIT = 32 << 20
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}")
SHA = re.compile(r"[0-9a-f]{64}")
FIELDS = set("format run id round root plan input tree owner validator checks binding".split())
ERROR = (OSError, ValueError, RecursionError, OverflowError, subprocess.SubprocessError)


def require(condition, why):
    if not condition:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf8")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "JSON のキーが重複")
    return result


def decode(data, limit=LIMIT):
    require(len(data) <= limit, "JSON 容量超過")
    obj = json.loads(data.decode("utf8"), object_pairs_hook=unique)
    require(isinstance(obj, dict), "JSON の対象が辞書でない")
    canonical(obj)  # reject NaN/Infinity and unpaired surrogates
    return obj


def text(value):
    return (isinstance(value, str) and 1 <= len(value.strip()) <= 4096
            and "\x00" not in value)


def check_path(path, *, directory=False):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode) and
            not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
            f"リンクを拒否 {path}")
    if directory:
        require(stat.S_ISDIR(info.st_mode), f"ディレクトリではない {path}")
    else:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
                f"通常の独立ファイルではない {path}")


def absolute(raw):
    # Check components before collapsing '..', including links to other roots.
    path = Path(raw).absolute()
    for ancestor in reversed(path.parents):
        if os.path.lexists(ancestor):
            check_path(ancestor, directory=True)
    return Path(os.path.abspath(path))


def read(path):
    check_path(path)
    with path.open("rb") as stream:
        data = stream.read(INPUT_LIMIT + 1)
    require(len(data) <= INPUT_LIMIT, "入力票またはアダプターの容量超過")
    return data


def write(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def snapshot(src, dest=None):
    """Build a canonical file map and also track empty dirs across execution."""
    files, dirs = {}, set()

    def visit(folder):
        check_path(folder, directory=True)
        seen = set()
        for path in folder.iterdir():
            name = path.name
            key = unicodedata.normalize("NFC", name.casefold())
            require(key not in seen and name == unicodedata.normalize("NFC", name)
                    and key not in {".git", ".hg", ".svn"}
                    and not re.fullmatch(r"(nul|prn|con|aux|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(\..*)?", key)
                    and not name.endswith((" ", ".")) and
                    not re.search(r'[\x00-\x1f<>:"/\\|?*]', name), f"不正・衝突名 {name}")
            seen.add(key)
            rel = path.relative_to(src).as_posix()
            target = dest / rel if dest else None
            if stat.S_ISDIR(path.lstat().st_mode):
                if target:
                    target.mkdir()
                dirs.add(rel)
                visit(path)
            else:
                check_path(path)
                fingerprint = hashlib.sha256()
                with path.open("rb") as source:
                    if target:
                        with target.open("xb") as output:
                            for block in iter(lambda: source.read(LIMIT), b""):
                                output.write(block)
                                fingerprint.update(block)
                    else:
                        for block in iter(lambda: source.read(LIMIT), b""):
                            fingerprint.update(block)
                files[rel] = fingerprint.hexdigest()

    visit(src)
    return files, dirs


def validate(raw, trust):
    req = decode(raw, INPUT_LIMIT)
    require(set(req) == FIELDS and req["format"] == "fleet.request/1", "要求の形式が不正")
    require(isinstance(trust, str) and SHA.fullmatch(trust), "検査器の照合値が不正")
    for key in ("root", "plan", "input", "tree", "binding"):
        require(isinstance(req[key], str) and SHA.fullmatch(req[key]), f"照合値が不正 {key}")
    require(isinstance(req["run"], str) and re.fullmatch("[0-9a-f]+", req["run"]), "run が不正")
    require(type(req["round"]) is int and req["round"] >= 1, "round が不正")
    for key in ("id", "owner"):
        require(isinstance(req[key], str) and ID.fullmatch(req[key]), f"ID が不正 {key}")
    require(text(req["validator"]) and req["validator"].endswith(".py"), "検査器の名前が不正")
    checks = req["checks"]
    require(isinstance(checks, dict) and 1 <= len(checks) <= 64 and all(
        ID.fullmatch(key) and text(description)
        for key, description in checks.items()), "検査項目が不正")
    require(digest(canonical({k: v for k, v in req.items() if k != "binding"}))
            == req["binding"], "要求の結合値が不一致")
    return req


def execute(argv, cwd, tmp, timeout):
    # Inherit the trusted toolchain configuration, never take it from a request.
    env = dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp))
    posix = os.name == "posix"
    start = time.monotonic()
    child = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             start_new_session=posix)
    logs = [bytearray(), bytearray()]
    fault = threading.Event()

    def pump(pipe, data):
        try:
            with pipe:
                for chunk in iter(lambda: pipe.read1(65536), b""):
                    capacity = LIMIT - len(data)
                    data.extend(chunk[:capacity])
                    if len(chunk) > capacity:
                        fault.set()
                        break
        except OSError:
            fault.set()

    workers = [threading.Thread(target=pump, args=pair, daemon=True)
               for pair in zip((child.stdout, child.stderr), logs)]
    try:
        for thread in workers:
            thread.start()
        while child.poll() is None or any(t.is_alive() for t in workers):
            left = timeout - (time.monotonic() - start)
            if left <= 0 or fault.wait(min(0.01, left)):
                break
        timed_out = time.monotonic() - start >= timeout
    finally:
        if child.poll() is None or any(t.is_alive() for t in workers):
            try:
                if posix:
                    os.killpg(child.pid, signal.SIGKILL)
                else:
                    child.kill()
            except ProcessLookupError:
                pass
        child.wait()
        for thread in workers:
            if thread.ident is not None:
                thread.join(timeout=0.2)
    elapsed = int((time.monotonic() - start) * 1000)
    error = ("制限時間を超過" if timed_out else
             "ログが 1 MiB を超過、または読取に失敗" if fault.is_set() else "")
    return child.returncode, bytes(logs[0]), bytes(logs[1]), elapsed, error, timed_out


def verdict(req, code, stdout):
    obj = decode(stdout)
    require(set(obj) == {"binding", "checks"} and obj["binding"] == req["binding"],
            "検査結果の結合値・項目が不一致")
    checks = obj["checks"]
    require(isinstance(checks, dict) and checks.keys() == req["checks"].keys(),
            "検査 ID の過不足")
    for entry in checks.values():
        require(isinstance(entry, dict) and set(entry) == {"ok", "detail"} and
                type(entry["ok"]) is bool and text(entry["detail"]),
                "検査の判定値または理由が不正")
    require((code == 0) == all(r["ok"] for r in checks.values()), "終了値と判定が不一致")
    return checks


def run(request, output, trust, timeout):
    require(math.isfinite(timeout) and timeout > 0, "制限時間が不正")
    raw = read(request)
    req = validate(raw, trust)
    src = request.parent / "tree"
    adapter = absolute(__file__)
    adapter_sha = digest(read(adapter))
    require(not os.path.lexists(output) and src not in output.parents and output != src,
            "既存の出力先または入力内への出力を拒否")
    report = dict(format="fleet.report/1", binding=req["binding"], adapter=adapter_sha,
                  validator=trust, stdout="0"*64, stderr="0"*64, code=125, elapsed_ms=0)

    def failed(why):
        return {key: {"ok": False, "detail": why} for key in req["checks"]}

    require(len(canonical(dict(report, checks=failed("検査結果の容量超過")))) + 128 <= LIMIT,
            "結果に収まらない項目数")
    check_path(src, directory=True)
    files, dirs = snapshot(src)
    require(digest(canonical(files)) == req["tree"], "入力の照合値が不一致")
    validator = req["validator"]
    # Select only a previously enumerated regular file. Never resolve a user path.
    require(files.get(validator) == trust, "指定した検査器と信頼する照合値が不一致")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".local-") as folder:
        work = Path(folder)
        tree, cwd, tmp = work / "tree", work / "work", work / "tmp"
        for directory in (tree, cwd, tmp):
            directory.mkdir()
        require(snapshot(src, tree) == (files, dirs) == snapshot(tree), "複製中に入力が変化")
        script = work / "validator.py"
        script_data = (tree / validator).read_bytes()
        require(digest(script_data) == trust, "複製した検査器が不一致")
        write(script, script_data)
        require(read(request) == raw, "実行前に要求が変化")
        output.mkdir(mode=0o700)
        argv = [sys.executable, "-IB", str(script), str(tree), req["id"], req["binding"]]
        code, stdout, stderr, elapsed, fault, expired = execute(argv, cwd, tmp, timeout)
        report.update(stdout=digest(stdout), stderr=digest(stderr), elapsed_ms=elapsed, code=code)
        try:
            require(read(request) == raw and digest(read(adapter)) == adapter_sha,
                    "要求または実行アダプターが変化")
            require(snapshot(src) == (files, dirs) == snapshot(tree),
                    "実行中に入力または検査用複製が変化")
            check_path(script)
            require(script.read_bytes() == script_data, "実行中に検査器が変化")
            require(not fault, fault)
            report["checks"] = verdict(req, code, stdout)
            require(len(canonical(report)) <= LIMIT, "検査結果の容量超過")
        except ERROR as exc:
            reason = ("検査異常 (exit %d) " % code + str(exc)[:140]).encode(
                "utf8", "replace").decode("utf8")
            report.update(code=124 if expired else 125, checks=failed(reason))
            if len(canonical(report)) > LIMIT:
                report["checks"] = failed("検査結果の容量超過")
    check_path(output, directory=True)
    require(not any(output.iterdir()), "出力先が実行中に変化")
    write(output / "stdout.txt", stdout)
    write(output / "stderr.txt", stderr)
    write(output / "report.json", canonical(report))
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("request")
    cli.add_argument("output")
    cli.add_argument("--trust", required=True, help="SHA-256 of the reviewed validator")
    cli.add_argument("--timeout", type=float, default=120, help="seconds (default 120)")
    args = cli.parse_args()
    try:
        result = run(absolute(args.request), absolute(args.output), args.trust, args.timeout)
        sys.stdout.buffer.write(canonical(result) + b"\n")
    except ERROR as exc:
        cli.exit(2, f"local: {exc}\n")


if __name__ == "__main__":
    main()
