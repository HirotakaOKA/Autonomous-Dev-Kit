#!/usr/bin/env python3
"""Run the independent, non-game Fleet regression against a trusted CLI.

python3 -IB regression.py PATH/flow.py EMPTY_DIRECTORY
Uses only Python 3.10+ standard library. Leaves fixtures, receipts and
results.json under EMPTY_DIRECTORY. The fixture creates its own receipts
and runs its text checker. It does not exercise a production adapter.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time

CHECKER = """import json, sys
from pathlib import Path
src,job,binding=sys.argv[1:]
ok=(Path(src)/'note.txt').read_text(encoding='utf-8')=='ready'
reason='Current text matches the fixture.' if ok else 'Current text differs from the fixture.'
print(json.dumps(dict(binding=binding,checks=dict(check=dict(ok=ok,detail=reason)))))
sys.exit(0 if ok else 1)
"""
ACCEPT = {"check": "The current note reads ready."}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def read_json(p):
    return json.loads(p.read_bytes())


def save_json(p, data):
    with p.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")


def job(identifier, owner, scope, deliver=None, **kw):
    obj = dict(id=identifier, owner=owner, reviewer="audit", write=[scope],
               deliver=deliver or [scope], needs=[], intent="Update the assigned text.", accept=ACCEPT)
    obj.update(kw)
    return obj


class Probe:
    def __init__(self, cli, out):
        self.cli, self.out = cli, out
        self.state = out / "state"
        self.src = out / "source"
        self.steps = []

    def check(self, label, condition):
        self.steps.append(dict(name=label, kind="invariant", ok=bool(condition)))
        if not condition:
            raise ValueError(label)

    def run(self, label, verb, *args, refuse=None, state=None):
        """Check actual exit status and reason. An arbitrary exception is not a valid refusal."""
        if verb == "fingerprint":
            paths = [self.src]
        else:
            paths = [state or self.state]
        command = [sys.executable, "-IB", str(self.cli), verb, *map(str, paths + list(args))]
        cp = subprocess.run(command, cwd=self.out, capture_output=True, timeout=45)
        expected = 2 if refuse else 0
        message = cp.stderr.decode("utf-8", errors="replace").strip()
        ok = cp.returncode == expected and (
            message.startswith("refused:") and refuse in message if refuse else not message)
        record = dict(name=label, kind=verb, code=cp.returncode, expected=expected,
                      ok=bool(ok), stdout_sha256=digest(cp.stdout))
        if refuse:
            record.update(expected_reason=refuse, reason=message[:250])
        self.steps.append(record)
        if not ok:
            raise ValueError(f"{label} returned {cp.returncode}, expected {expected}. {message[:250]}")
        if not refuse:
            return json.loads(cp.stdout)

    def action(self, label, verb, token, *args, **kw):
        actor = "audit" if verb == "review" else "maker"
        return self.run(label, verb, "draft", "--actor", actor, "--on", token, *args, **kw)

    def plans(self):
        directory = self.src / "Folder"
        directory.mkdir(parents=True)
        (self.src / "Check.py").write_text(CHECKER, encoding="utf-8")
        (directory / "existing").write_text("baseline", encoding="utf-8")
        root = self.run("fingerprint source", "fingerprint")["sha"]
        plan = dict(format="fleet/1", name="Smoke", root=root, validator="Check.py", final=ACCEPT)

        def init(name, jobs, reason=None, state=None):
            path = self.out / (name + ".json")
            save_json(path, {**plan, "jobs": jobs})
            target = state or self.out / name
            self.run(name, "init", "--base", self.src, "--plan", path, "--adapter",
                     Path(__file__).resolve(), state=target, refuse=reason)
            if reason:
                self.check(name + " leaves no state directory", not target.exists())
            return target

        a = job("alpha", "Ed", "a")
        init("owner-case", [a, job("beta", "ed", "b")], "case alias")
        init("reviewer-case", [a, job("beta", "Jane", "b", reviewer="Audit")], "case alias")
        init("self-review", [job("alpha", "Ed", "a", reviewer="ed")], "self_review")
        init("overlap", [a, job("beta", "Jane", "A/b")], "overlap")
        init("cycle", [{**a, "needs": ["alpha"]}], "cycle")
        for key, paths, message in (
            ("case", ["Folder/B", "Folder/b"], "case alias"),
            ("parent-case", ["Folder/B/file", "Folder/b/other"], "case alias"),
            ("prefix", ["Folder/B", "Folder/B/c"], "impossible file"),
            ("below-file", ["Folder/existing/sub"], "impossible file"),
        ):
            init("delivery-" + key, [job("alpha", "Ed", "Folder/", paths)], message)
        same = init("owner-same", [a, job("beta", "Ed", "b")])
        packets = self.run("one worker at a time", "dispatch", state=same)["packets"]
        self.check("only one task dispatched", [p["id"] for p in packets] == ["alpha"])
        valid = init("mixed", [job("alpha", "Ed", "Folder/", ["Folder/existing", "Folder/B"])])
        mixed = self.run("existing and new dispatch", "dispatch", state=valid)["packets"][0]
        self.run("mixed claim", "claim", "alpha", "--actor", "Ed", "--on", mixed["token"], state=valid)
        for n in ["existing", "B"]:
            (Path(mixed["tree"]) / "Folder" / n).write_text("updated", encoding="utf-8")
        sealed = self.run("mixed seal", "seal", "alpha", "--actor", "Ed", "--on", mixed["token"], state=valid)
        self.check("mixed output accepted", set(sealed["outputs"]) == {"Folder/existing", "Folder/B"})
        init("plan", [job("draft", "maker", "note.txt")], state=self.state)

    def proof(self, name, sealed, *, number=False, good=True):
        """Use a synthetic receipt around a real run of the fixture's own checker."""
        output = self.out / name
        output.mkdir()
        request = Path(sealed["request"])
        task = read_json(request)
        tree = request.parent / "tree"
        checker = tree / "Check.py"
        self.check(name + " pinned checker", checker.read_bytes() == (self.src / "Check.py").read_bytes())
        start = time.monotonic()
        cp = subprocess.run([sys.executable, "-IB", str(checker), str(tree), task["id"], task["binding"]],
                            cwd=output, capture_output=True, timeout=30)
        elapsed = round((time.monotonic() - start) * 1000)
        self.check(name + " checker status", cp.returncode == (0 if good else 1))
        data = json.loads(cp.stdout)
        stdout = cp.stdout
        if number:
            stdout = stdout.replace(b'"ok": true', b'"ok": 1')
            self.check("numeric fixture differs", stdout != cp.stdout)
        (output / "stdout.txt").write_bytes(stdout)
        (output / "stderr.txt").write_bytes(cp.stderr)
        save_json(output / "report.json", dict(
            format="fleet.report/1", binding=task["binding"], adapter=digest(Path(__file__).read_bytes()),
            validator=digest(checker.read_bytes()), code=cp.returncode, checks=data["checks"],
            stdout=digest(stdout), stderr=digest(cp.stderr), elapsed_ms=elapsed))
        return output

    def form(self, label, result, verdict):
        vote = self.out / (label + ".json")
        save_json(vote, {**read_json(Path(result["form"])), "verdict": verdict,
                         "notes": {"check": "Synthetic review transition for the current text only."}})
        return vote

    def rounds(self):
        first = self.run("draft dispatch", "dispatch")["packets"][0]
        old = first["token"]
        self.action("claim one", "claim", old)
        work = Path(first["tree"])
        (work / "note.txt").write_text("ready", encoding="utf-8")
        self.action("pause one", "pause", old, "--note", "interrupted")
        self.action("paused cannot seal", "seal", old, refuse="not running")
        self.action("resume one", "resume", old, "--note", "text intact")
        partial = work.parent / "frozen"
        partial.mkdir()
        (partial / "fragment").write_bytes(b"partial")
        q1 = self.action("seal after interrupted freeze", "seal", old)
        self.check("interrupted copy retained",
                   [x.read_bytes() for x in work.parent.glob("orphan-*/fragment")] == [b"partial"])
        wrong = self.proof("numeric", q1, number=True)
        self.action("numeric true refused", "collect", old, "--proof", wrong, refuse="mismatch with validator")
        p1 = self.proof("proof1", q1)
        result = self.action("collect one", "collect", old, "--proof", p1)
        r1 = self.form("return1", result, "return")
        self.action("return one", "review", old, "--form", r1)
        two = self.action("retry from revision", "retry", old, "--note", "revise current text")["packets"][0]
        current = two["token"]
        note = Path(two["tree"]) / "note.txt"
        self.check("retry carries snapshot", note.read_bytes() == b"ready" and current != old)

        def stale(verb, *args):
            self.action("old token " + verb, verb, old, *args, refuse="stale assignment")

        stale("claim")
        self.action("claim two", "claim", current)
        stale("progress", "--note", "delayed")
        self.action("current progress", "progress", current, "--note", "active")
        stale("pause", "--note", "delayed")
        self.action("pause two", "pause", current, "--note", "valid pause")
        stale("resume", "--note", "delayed")
        self.action("resume two", "resume", current, "--note", "valid resume")
        stale("seal")
        q2 = self.action("seal same text", "seal", current)
        self.check("same content different binding", read_json(Path(q1["request"]))["tree"] ==
                   read_json(Path(q2["request"]))["tree"] and q1["token"] != q2["token"])
        stale("collect", "--proof", p1)
        self.action("prior proof refused", "collect", current, "--proof", p1, refuse="stale proof")
        result = self.action("collect two", "collect", current, "--proof", self.proof("proof2", q2))
        stale("review", "--form", r1)
        self.action("prior review refused", "review", current, "--form", r1, refuse="stale review")
        self.run("no premature candidate", "candidate", refuse="unaudited")
        self.action("return two", "review", current, "--form", self.form("return2", result, "return"))
        stale("retry", "--note", "delayed")
        three = self.action("clean retry", "retry", current, "--clean", "--note", "fresh inputs")["packets"][0]
        fresh = three["token"]
        copy = Path(three["tree"]) / "note.txt"
        self.check("clean retry preserves both prior trees",
                   not copy.exists() and note.read_bytes() == (work / "note.txt").read_bytes() == b"ready")
        self.action("claim three", "claim", fresh)
        copy.write_text("ready", encoding="utf-8")
        q3 = self.action("seal three", "seal", fresh)
        result = self.action("collect three", "collect", fresh, "--proof", self.proof("proof3", q3))
        self.action("review three", "review", fresh, "--form", self.form("accept3", result, "accept"))
        self.run("integration blocked", "integrate", refuse="no approval")
        return copy

    def tail(self, worker):
        candidate = self.run("candidate", "candidate")
        name = candidate["id"]
        tested = self.run("retest", "retest", name, "--proof", self.proof("final", candidate))
        self.check("tested without applying", tested["state"] == "tested" and tested["applied"] is False)
        tip = self.run("verify candidate", "verify")["tip"]
        self.run("matched cursor", "verify", "--expect", tip)
        self.run("empty cursor", "verify", "--expect", "", refuse="invalid SHA-256")
        self.run("wrong cursor", "verify", "--expect", "f" * 64, refuse="stale cursor")

        # Never edit the running fixture's journal. All fault injection is in a new copy.
        branch = self.out / "isolated-tail"
        shutil.copytree(self.state, branch)
        self.run("unmodified copy", "verify", "--expect", tip, state=branch)
        log = branch / "journal.json"
        events = read_json(log)
        data = events[-1]["data"]
        self.check("fixture retest at end", events[-1]["verb"] == "retest")
        data["state"] = "candidate"
        log.write_text(json.dumps(events), encoding="utf-8")
        self.run("invalid final state", "verify", state=branch, refuse="candidate test mismatch")
        file = branch / events[-2]["data"]["folder"] / data["proof"] / "report.json"
        file.write_bytes(b"damaged")
        self.run("invalid state and damaged proof", "verify", state=branch, refuse="candidate test mismatch")
        data["state"] = "tested"
        data["unknown"] = True
        log.write_text(json.dumps(events), encoding="utf-8")
        self.run("extra event field", "verify", state=branch, refuse="unexpected fields")
        data.pop("unknown")
        log.write_text(json.dumps(events), encoding="utf-8")
        self.run("invalid receipt", "verify", state=branch, refuse="Expecting value")
        note = Path(candidate["tree"]) / "note.txt"
        note.write_bytes(b"damaged")
        self.run("candidate copy conflict", "verify", refuse="candidate conflict")
        restored = self.run("restore independent of damaged candidate", "restore", name)
        back = Path(restored["tree"]) / "note.txt"
        self.check("recovered copy separate", restored["sha"] == candidate["sha"] and
                   back.read_bytes() == b"ready" and note.read_bytes() == b"damaged")
        note.rename(self.out / "saved-damage.txt")
        shutil.copyfile(back, note)
        self.run("earlier tip stale after restore", "verify", "--expect", tip, refuse="stale cursor")
        worker.write_bytes(b"accidental later save")
        self.run("worker conflict", "verify", refuse="worker copy changed after seal")
        self.run("restore blocked on worker conflict", "restore", name, refuse="worker copy changed after seal")
        worker.rename(self.out / "saved-edit.txt")
        frozen = worker.parent.parent / "frozen" / "tree" / "note.txt"
        shutil.copyfile(frozen, worker)
        final = self.run("verify after repair", "verify")
        self.check("preserve work and require human decision",
                   final["verified"] is True and final["applied"] is False and
                   (self.out / "saved-edit.txt").read_bytes() == b"accidental later save")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cli", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    cli = args.cli.resolve(strict=True)
    out = args.output.absolute()
    if not cli.is_file():
        p.error("expected a trusted Fleet CLI file")
    out.mkdir(parents=True, exist_ok=True)
    info = out.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024 or any(out.iterdir()):
        p.error("expected a new or empty plain directory")
    probe = Probe(cli, out)
    initial = digest(cli.read_bytes())
    error = None
    try:
        probe.plans()
        worker = probe.rounds()
        probe.tail(worker)
        probe.check("CLI unchanged", digest(cli.read_bytes()) == initial)
    except (ValueError, KeyError, IndexError, OSError, subprocess.SubprocessError) as ex:
        error = str(ex)
    report = dict(format="fleet.guard/1", ok=error is None, error=error, cli_sha256=initial,
                  script_sha256=digest(Path(__file__).read_bytes()), python=sys.version.split()[0],
                  adapter="fixture receipts only", checks=len(probe.steps),
                  refusals=sum(x.get("code") == 2 and x["ok"] for x in probe.steps),
                  steps=probe.steps)
    save_json(out / "results.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "steps"}))
    return int(error is not None)


if __name__ == "__main__":
    sys.exit(main())
