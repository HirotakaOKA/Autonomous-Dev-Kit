"""Black-box CLI exercise. Every run needs a fresh scratch directory.

Uses only public commands. The actor labels in this exercise are synthetic.
No command applies a candidate or changes an existing checkout.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

HOME = Path(__file__).resolve().parents[1]
SAMPLE = HOME / "sample"
SOURCE = SAMPLE / "base"
FLOW = HOME / "flow.py"
LOCAL = HOME / "adapter" / "local.py"
WRITER = SAMPLE / "writer.py"
PYTHON = [sys.executable, "-IB"]
PLAN = SAMPLE / "plan.json"
GUARDS = ("overlap", "cycle", "blocked", "wrong_base", "stale", "self_review",
          "off_path", "conflict", "premature", "tamper", "recovery", "positive")
PIN = "1f1714768a9f06319dd192b07cc2a064b44c82611fdf4678ce946b592e61898c"
EXPECTED = {"left": b"5\n", "right": b"7\n", "join": b"12\n"}


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, obj):
    with Path(path).open("xb") as stream:
        stream.write((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf8"))
    return path


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return sha(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf8"))


def manifest(tree):
    return {p.relative_to(tree).as_posix(): sha(p.read_bytes()) for p in tree.rglob("*") if p.is_file()}


def timestamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")


def writer_pair(trees, signed):
    """Both workers must have flushed partial results before either may finish."""
    workers = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        try:
            for name in ("left", "right"):
                args = PYTHON + [str(WRITER), name, str(trees[name]), "--barrier"]
                if signed and name == "right":
                    args.append("--signed")
                workers[name] = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                 stderr=subprocess.PIPE, cwd=trees[name])
            futures = {name: pool.submit(proc.stdout.readline) for name, proc in workers.items()}
            ready = {name: json.loads(future.result(timeout=15)) for name, future in futures.items()}
            require(len({r["pid"] for r in ready.values()}) == 2, "duplicate worker")
            for name, proc in workers.items():
                require(ready[name]["pid"] == proc.pid and ready[name]["job"] == name, "wrong writer")
                raw = (trees[name] / "parts" / name / "n.txt").read_bytes()
                wanted = EXPECTED[name][:-1]
                if signed and name == "right":
                    wanted = b"+" + wanted
                require(raw == wanted, "unexpected first part")
            for proc in workers.values():
                proc.stdin.write(b"finish\n")
                proc.stdin.flush()
            result = {}
            for name, proc in workers.items():
                raw, err = proc.communicate(timeout=15)
                require(proc.returncode == 0, err.decode("utf8", errors="replace"))
                report = json.loads(raw)
                require(all(report[k] == v for k, v in ready[name].items()), "worker changed")
                result[name] = report
            overlap = min(r["finished"] for r in result.values()) - max(r["started"] for r in result.values())
            require(overlap > 0, "no overlap")
            return {"processes": result, "overlap_ns": overlap, "both_partial_files_observed": True}
        finally:
            for proc in workers.values():
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)


class Exercise:
    def __init__(self, target, sample_only):
        self.target = target
        self.root = target / "state"
        self.cases = {}
        self.saved = {}
        self.plan = read(PLAN)
        self.jobs = {job["id"]: job for job in self.plan["jobs"]}
        self.summary = {"mode": "sample-only" if sample_only else "cli",
                        "exercise_only": True, "started": timestamp(),
                        "base": self.plan["root"], "validator": PIN, "guard": [],
                        "cases": self.cases, "calls": 0}
        self.trace = target / "events.jsonl"

    def event(self, **event):
        event["utc"] = timestamp()
        with self.trace.open("ab") as stream:
            stream.write((json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n").encode("utf8"))

    def mark(self, key, detail):
        require(key in GUARDS, key)
        self.cases.setdefault(key, []).append(detail)
        self.event(guard=key, passed=detail)

    def run(self, *cmd, code=0, parse=True):
        args = [str(item) for item in cmd]
        self.summary["calls"] += 1
        number = self.summary["calls"]
        self.event(call=number, argv=args, expected=code)
        start = time.monotonic_ns()
        proc = subprocess.run(PYTHON + args, capture_output=True, cwd=self.target, timeout=60)
        elapsed = time.monotonic_ns() - start
        error = proc.stderr.decode("utf8", errors="replace")
        output = proc.stdout.decode("utf8", errors="replace")
        self.event(call=number, elapsed_ns=elapsed, code=proc.returncode, stderr=error, stdout=output)
        require(proc.returncode == code,
                f"call {number} expected {code}, got {proc.returncode}: {args} {error} {output}")
        if code == 2:
            require(error.strip() and "Traceback (most recent call last)" not in error,
                    f"call {number} did not safely reject")
            return None
        if parse:
            result = json.loads(proc.stdout)
            require(isinstance(result, dict), f"call {number} returned a non-object")
            return result

    def flow(self, name, *args, code=0):
        return self.run(FLOW, name, self.root, *args, code=code)

    def reject(self, kind, case, *args):
        self.flow(*args, code=2)
        self.mark(kind, case)

    def dest(self, tree, name):
        return tree / self.jobs[name]["deliver"][0]

    def preserve(self, tree):
        self.saved[tree] = manifest(tree)

    def intact(self):
        for tree, before in self.saved.items():
            require(manifest(tree) == before, f"changed saved tree {tree}")

    def checks(self):
        require(sha((SOURCE / "Check.py").read_bytes()) == PIN, "untrusted example validator")
        self.initial = manifest(SOURCE)
        require(canonical(self.initial) == self.plan["root"], "untrusted sample base")
        self.preserve(SOURCE)
        self.summary["scripts"] = {p.relative_to(HOME).as_posix(): sha(p.read_bytes())
                                   for p in (Path(__file__).resolve(), PLAN, WRITER, FLOW, LOCAL) if p.is_file()}

    def sample(self):
        """Test only the isolated arithmetic example before the CLI has been staged."""
        trees = {name: shutil.copytree(SOURCE, self.target / name) for name in self.jobs}
        self.summary["parallel"] = writer_pair(trees, signed=False)
        for name in ("left", "right"):
            dest = self.dest(trees["join"], name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.dest(trees[name], name), dest)
        self.run(WRITER, "join", trees["join"])
        for name in (*self.jobs, "candidate"):
            tree = trees[name if name in trees else "join"]
            receipt = self.run(SOURCE / "Check.py", tree, name, "0" * 64)
            require(list(receipt["checks"].values())[0]["ok"] is True, name)
        require(self.dest(trees["join"], "join").read_bytes() == b"12\n", "sum")
        wrong = shutil.copytree(trees["join"], self.target / "wrong")
        self.dest(wrong, "join").write_bytes(b"13\n")
        result = self.run(SOURCE / "Check.py", wrong, "candidate", "0" * 64, code=1)
        require(result["checks"]["total"]["ok"] is False, "bad total passed")
        self.summary["sample"] = "two writers, two sums, total 12, reject 13"
        self.intact()

    def invalid(self):
        cases = ("same", "nested", "casefold", "normalized", "cycle", "wrong_base")
        for case in cases:
            plan = read(PLAN)
            left, right, join = plan["jobs"]
            source = SOURCE
            if case == "cycle":
                left["needs"] = [join["id"]]
            elif case == "wrong_base":
                source = shutil.copytree(SOURCE, self.target / "other")
                (source / "Numbers.json").write_bytes(b'{"left":[4,-2,3],"right":[3,0,8]}\n')
                require(canonical(manifest(source)) != self.plan["root"], case)
            elif case == "same":
                right["write"] = left["write"][:]
                right["deliver"] = ["parts/left/m.txt"]
            elif case in ("nested", "casefold"):
                path = "parts/left/sub/n.txt" if case == "nested" else "parts/LEFT/m.txt"
                right["write"] = right["deliver"] = [path]
            else:
                left["write"] = ["parts/\u00e9/"]
                left["deliver"] = ["parts/\u00e9/n.txt"]
                right["write"] = right["deliver"] = ["parts/e\u0301/m.txt"]
            planfile = write(self.target / f"{case}.json", plan)
            self.run(FLOW, "init", self.target / f"reject-{case}", "--base", source, "--plan", planfile, code=2)
            self.mark(case if case in ("cycle", "wrong_base") else "overlap", case)

    def assigned(self, packet, input_map, stale=None):
        name = packet["id"]
        actor = self.jobs[name]["owner"]
        tree = Path(packet["tree"])
        require(tree.is_absolute() and tree.is_dir(), "expected absolute assignment")
        require(manifest(tree) == input_map, f"input not isolated for {name}")
        require(tree.resolve() not in self.saved, "reused output")
        if stale is not None:
            self.reject("stale", "token from prior round", "claim", name, "--actor", actor, "--on", stale)
        self.flow("claim", name, "--actor", actor, "--on", packet["token"])
        return tree

    def retry(self, name, previous, expected):
        result = self.flow("retry", name, "--actor", self.jobs[name]["owner"],
                           "--note", "前稿の結果を保存し、指摘された箇所を修正します。")
        packet, = result["packets"]
        require(packet["id"] == name and packet["token"] != previous["token"], "bad retry")
        self.intact()
        # A retry starts with the prior draft over the same dependency snapshot.
        prior = Path(previous["tree"])
        contents = expected.copy()
        relative = self.jobs[name]["deliver"][0]
        contents[relative] = sha((prior / relative).read_bytes())
        tree = self.assigned(packet, contents, stale=previous["token"])
        self.dest(tree, name).rename(self.target / f"prior-{name}.txt")
        require(manifest(tree) == expected, "retry changed unassigned files")
        return tree

    def validate(self, info, name, label, tree, fail=False):
        request = Path(info["request"])
        require(request.is_absolute(), "request not absolute")
        packet = read(request)
        require(packet["id"] == name and packet["root"] == self.plan["root"], "wrong request")
        binding = packet.pop("binding")
        require(canonical(packet) == binding, "invalid binding")
        require(canonical(manifest(tree)) == packet["tree"], "wrong sealed tree")
        frozen = request.parent / "tree"
        require(name == "candidate" or frozen.resolve() != tree.resolve(), "unsealed")
        require(manifest(frozen) == manifest(tree), "snapshot mismatch")
        self.preserve(frozen)
        self.preserve(tree)
        proof = self.target / ("proof-" + label)
        if label == "left":
            self.run(LOCAL, request, self.target / "bad-trust", "--trust", "0" * 64, code=2)
            self.mark("tamper", "wrong validator pin")
        self.run(LOCAL, request, proof, "--trust", PIN, parse=False)
        require({p.name for p in proof.iterdir()} == {"report.json", "stdout.txt", "stderr.txt"},
                "unexpected proof output")
        report = read(proof / "report.json")
        raw = read(proof / "stdout.txt")
        require(report["binding"] == raw["binding"] == binding, "receipt detached")
        require(report["validator"] == PIN and report["adapter"] == sha(LOCAL.read_bytes()), "receipt code")
        require(report["checks"] == raw["checks"], "receipt mismatch")
        require(set(report["checks"]) == set(packet["checks"]), "partial checks")
        require(all(item["ok"] is (not fail) for item in report["checks"].values()), "bad outcome")
        require(report["code"] == int(fail), "bad validator code")
        for kind in ("stdout", "stderr"):
            require(report[kind] == sha((proof / (kind + ".txt")).read_bytes()), "receipt hash")
        self.preserve(proof)
        self.intact()
        self.event(job=name, label=label, binding=binding, report=report)
        return proof

    def submit(self, name, tree, label, old=None, fail=False):
        actor = self.jobs[name]["owner"]
        info = self.flow("seal", name, "--actor", actor)
        proof = self.validate(info, name, label, tree, fail=fail)
        collect = ("collect", name, "--actor", actor, "--proof")
        if old is not None:
            self.reject("stale", "proof for previous attempt", *collect, old)
        if label == "left":
            bad = shutil.copytree(proof, self.target / "altered")
            with (bad / "stdout.txt").open("ab") as handle:
                handle.write(b"\n")
            self.reject("tamper", "changed stdout", *collect, bad)
        result = self.flow(*collect, proof)
        require(result["state"] == ("failed" if fail else "review"), "unexpected collection")
        return proof, None if fail else Path(result["form"])

    def review(self, name, form, label, verdict="accept", old=None):
        contents = read(form)
        note = {"left": "演習の左列は 4 − 2 + 3 で、5 と末尾 LF の記録を照合しました。",
                "right": "演習の右列は 3 + 0 + 4 で、7 と末尾 LF の記録を照合しました。",
                "join": "演習の二つの出力 5 と 7 の和は 12 で、総計の記録と一致しました。"}[name]
        if verdict == "return":
            note = "演習の数値 7 は正しい一方、+7 の先頭に余計な正符号があります。符号を外します。"
        contents.update(verdict=verdict, notes={"value": note})
        path = write(self.target / ("review-" + label + ".json"), contents)
        reviewer = self.jobs[name]["reviewer"]
        args = ("review", name, "--actor")
        if name == "left":
            self.reject("self_review", "owner as reviewer", *args, self.jobs[name]["owner"], "--form", path)
        if old is not None:
            self.reject("stale", "prior form", *args, reviewer, "--form", old)
        self.flow(*args, reviewer, "--form", path)
        return path

    def full(self):
        require(FLOW.is_file() and LOCAL.is_file(), "stage flow.py and adapter/local.py first")
        require(self.run(FLOW, "fingerprint", SOURCE)["sha"] == self.plan["root"], "base pin")
        self.invalid()
        self.flow("init", "--base", SOURCE, "--plan", PLAN)
        require(sorted(self.flow("status")["ready"]) == ["left", "right"], "ready set")
        self.reject("blocked", "missing parents", "dispatch", "join")
        self.reject("premature", "unreviewed candidate", "candidate")
        self.reject("premature", "unreviewed application", "integrate")
        packets = {p["id"]: p for p in self.flow("dispatch")["packets"]}
        require(set(packets) == {"left", "right"}, "incorrect parallel dispatch")
        trees = {name: self.assigned(p, self.initial) for name, p in packets.items()}
        require(trees["left"].resolve() != trees["right"].resolve(), "shared tree")
        actor = self.jobs["left"]["owner"]
        for verb, detail in (("progress", "左右の独立した作業場所を確認しました。"),
                             ("pause", "演習として左列の作業だけを一時停止します。"),
                             ("resume", "左列の作業を同じ場所から再開します。")):
            self.flow(verb, "left", "--actor", actor, "--note", detail)
            if verb == "pause":
                require(self.flow("status")["jobs"]["left"]["state"] == "paused", "pause not persisted")
        self.summary["parallel"] = writer_pair(trees, signed=True)
        self.event(parallel=self.summary["parallel"])
        left, right = trees["left"], trees["right"]
        require(not self.dest(left, "right").exists() and not self.dest(right, "left").exists(), "leak")
        require(self.dest(left, "left").read_bytes() == b"5\n", "left result")
        require(self.dest(right, "right").read_bytes() == b"+7\n", "right challenge")
        extra = left / "stray.txt"
        extra.write_bytes(b"outside allowed files\n")
        self.reject("off_path", "undeclared addition", "seal", "left", "--actor", actor)
        extra.rename(self.target / "rejected-stray.txt")
        _, left_form = self.submit("left", left, "left")
        self.review("left", left_form, "left")
        right_proof, right_form = self.submit("right", right, "right")
        self.reject("blocked", "one parent awaiting review", "dispatch", "join")
        returned = self.review("right", right_form, "right", verdict="return")
        self.reject("blocked", "one parent returned", "dispatch", "join")
        right2 = self.retry("right", packets["right"], self.initial)
        self.run(WRITER, "right", right2)
        require(self.dest(right2, "right").read_bytes() == b"7\n", "right correction")
        _, right_form2 = self.submit("right", right2, "right2", old=right_proof)
        self.review("right", right_form2, "right2", old=returned)
        require(self.flow("status")["ready"] == ["join"], "dependency release")
        joined_input = dict(self.initial)
        for name in ("left", "right"):
            joined_input[self.jobs[name]["deliver"][0]] = sha(EXPECTED[name])
        join_packet, = self.flow("dispatch", "join")["packets"]
        join = self.assigned(join_packet, joined_input)
        self.run(WRITER, "join", join, "--fault")
        require(self.dest(join, "join").read_bytes() == b"13\n", "failed total not reproduced")
        # Force a real collision against an accepted parent in this dependent copy.
        parent = self.dest(join, "left")
        parent.write_bytes(b"8\n")
        conflict = shutil.copytree(join, self.target / "rejected-conflict")
        self.reject("conflict", "child rewrites accepted parent 5 to 8",
                    "seal", "join", "--actor", self.jobs["join"]["owner"])
        self.intact()
        require(self.dest(conflict, "left").read_bytes() == b"8\n", "missing counterexample")
        parent.write_bytes(EXPECTED["left"])
        self.submit("join", join, "join", fail=True)
        self.reject("premature", "failed check", "candidate")
        self.flow("verify")
        join2 = self.retry("join", join_packet, joined_input)
        self.run(WRITER, "join", join2)
        require(self.dest(join2, "join").read_bytes() == b"12\n", "sum")
        _, final_form = self.submit("join", join2, "join2")
        self.reject("premature", "last review pending", "candidate")
        self.review("join", final_form, "join2")
        # A second collision challenges the candidate stage, after all reviews.
        # Only the negative control is edited, never the live or frozen originals.
        duplicate = shutil.copytree(self.root, self.target / "diverging-copy")
        self.run(FLOW, "verify", duplicate)
        self.dest(duplicate / left.relative_to(self.root), "left").write_bytes(b"8\n")
        self.run(FLOW, "candidate", duplicate, code=2)
        self.mark("conflict", "accepted work diverges from frozen input before assembly")
        self.intact()
        info = self.flow("candidate")
        candidate_id = info["id"]
        candidate = Path(info["tree"])
        expected = dict(joined_input, **{"total.txt": sha(b"12\n")})
        require(manifest(candidate) == expected, "candidate mismatch")
        proof = self.validate(info, "candidate", "candidate", candidate)
        self.reject("stale", "task evidence for candidate", "retest", candidate_id, "--proof", right_proof)
        self.summary["retest"] = self.flow("retest", candidate_id, "--proof", proof)
        require(self.summary["retest"].get("state") == "tested" and
                self.summary["retest"].get("applied") is False, "candidate not tested or applied")
        self.reject("premature", "application without human approval", "integrate")
        self.summary["candidate"] = {"id": candidate_id, "tree": canonical(expected)}
        restored = []
        for ids, wanted in (((), self.initial), ((candidate_id,), expected)):
            tree = Path(self.flow("restore", *ids)["tree"])
            require(tree.resolve() not in self.saved and tree.resolve() not in restored, "restore reused tree")
            require(manifest(tree) == wanted, "restore content mismatch")
            restored.append(tree.resolve())
        self.summary["verified"] = self.flow("verify")
        self.intact()
        self.mark("recovery", "pause and resume, return, failed check, both retries, base and candidate restores")
        self.mark("positive", "parallel workers, gated dependency, combined result and fresh retest")
        require(set(self.cases) == set(GUARDS), "incomplete coverage")
        self.summary["guard"] = list(GUARDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory for evidence and workspaces")
    parser.add_argument("--sample-only", action="store_true", help="skip the CLI, exercise the arithmetic only")
    args = parser.parse_args()
    target = args.directory.absolute()
    require(not target.resolve().is_relative_to(SOURCE.resolve()), "keep the base immutable")
    target.mkdir(parents=True, exist_ok=False)
    test = Exercise(target, args.sample_only)
    try:
        test.checks()
        if args.sample_only:
            test.sample()
        else:
            test.full()
        test.summary["ok"] = True
    except Exception as exc:
        test.summary.update(ok=False, error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        test.summary.update(finished=timestamp(), events=sha(test.trace.read_bytes()) if test.trace.exists() else None)
        write(target / "report.json", test.summary)
        print(json.dumps(test.summary, sort_keys=True))


if __name__ == "__main__":
    main()
