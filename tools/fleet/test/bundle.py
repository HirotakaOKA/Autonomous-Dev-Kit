"""Independent CLI checks. python3 -IB Fleet/test/bundle.py Fleet NEW_DIRECTORY"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(folder, skip=()):
    return {p.relative_to(folder).as_posix(): sha(p) for p in folder.rglob("*")
            if p.is_file() and not set(p.relative_to(folder).parts).intersection(skip)}


def load(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    path.write_bytes((json.dumps(obj, ensure_ascii=False, separators=(",", ":"),
                                 sort_keys=True) + "\n").encode("utf8"))


def test(fleet, root, passed):
    def run(*args, reject=False):
        cmd = [str(s) for s in args]
        p = subprocess.run([sys.executable, "-IB", *cmd], cwd=root, timeout=80, capture_output=True)
        err = p.stderr.decode("utf8", errors="replace")
        with (root / "events.jsonl").open("ab") as f:
            record = dict(args=cmd, exit=p.returncode, out=p.stdout.decode("utf8"), err=err)
            f.write(json.dumps(record).encode("ascii") + b"\n")
        require(p.returncode == (2 if reject else 0), (cmd, err[-500:]))
        if reject:
            require(err.strip() and "Traceback" not in err, "unexpected refusal")
            return err
        return json.loads(p.stdout)

    core = fleet / "flow.py"
    tool = fleet / "adapter" / "bundle.py"
    base = fleet / "sample" / "base"
    guard = run(fleet / "test" / "guard.py", root / "example")
    require(guard["ok"] and "recovery" in guard["guard"], "sample setup")
    state = root / "example" / "state"
    previous = guard["verified"]["tip"]
    second = run(core, "candidate", state, "--expect", previous)
    tip = second["tip"]
    require(second["id"] == "c2" and tip != previous, "second candidate")
    journal = load(state / "journal.json")
    statuses = {e["data"].get("state") for e in journal[1:]}
    require({"returned", "failed", "tested"}.issubset(statuses), "missing control history")
    secret = b"untracked scratch fixture"
    (next((state / "work").glob("*/*/scratch")) / "draft.tmp").write_bytes(secret)
    (state / "unused.log").write_bytes(secret)
    bundle, restored = root / "bundle", root / "restored"
    packed = run(tool, "pack", "example/state", "bundle", "--expect", tip)
    objects = table(bundle / "objects")
    require(packed["verified"] and packed["tip"] == tip and packed["applied"] is False, "pack")
    require(all(h == name for name, h in objects.items()) and len(objects) == packed["objects"], "store")
    require(not set(table(base).values()).intersection(objects), "duplicated base")
    require(set(objects) == set(table(state, ("scratch", "restore", "plan.json", "journal.json",
                                              "writer", "unused.log")).values()) - set(table(base).values()),
            "store must contain each needed non-base object once")
    require(all(secret not in p.read_bytes() for p in bundle.rglob("*") if p.is_file()), "private scratch")
    passed.extend(["unique_objects", "base_excluded", "scratch_excluded"])
    unpacked = run(tool, "unpack", bundle, restored, "--base", base, "--expect", tip)
    require(packed == unpacked, "round trip statistics")
    require(table(state, ("scratch", "restore", "unused.log")) == table(restored), "lost history")
    require(run(core, "status", state) == run(core, "status", restored), "restored status")
    before = run(core, "verify", restored, "--expect", tip)
    require(before["verified"] and before["tip"] == tip, "restore tip")
    passed.extend(["exact_recovery", "return_and_failed_drafts", "multiple_candidates"])
    require(run(tool, "pack", restored, root / "again", "--expect", tip) == packed
            and table(root / "again") == table(bundle), "repack differs")
    passed.append("stable_repack")

    # Complete c2 using only the known validator from the sample and an isolated copy.
    pending = run(core, "status", restored)["candidates"]["c2"]
    request = restored / pending["folder"] / "request.json"
    require(guard["validator"] == sha(base / "Check.py"), "sample validator pin")
    run(fleet / "adapter" / "local.py", request, root / "resumed", "--trust", guard["validator"])
    result = run(core, "retest", restored, "c2", "--proof", root / "resumed", "--expect", tip)
    require(result["state"] == "tested" and result["applied"] is False, "retest")
    copy = run(core, "restore", restored, "c2", "--expect", result["tip"])
    require(copy["sha"] == second["sha"] and (Path(copy["tree"]) / "total.txt").read_bytes() == b"12\n",
            "new candidate restore")
    require(run(core, "verify", state, "--expect", tip) == before, "source modified")
    passed.extend(["resume_pending_candidate", "source_tip_unchanged"])

    def refuses(case, *args):
        run(tool, *args, reject=True)
        passed.append("reject_" + case)

    target = root / "must-not-exist"
    refuses("missing_tip", "pack", state, target)
    refuses("stale_pack", "pack", state, target, "--expect", previous)
    refuses("stale_unpack", "unpack", bundle, target, "--base", base, "--expect", previous)
    refuses("existing_pack", "pack", state, restored, "--expect", tip)
    refuses("existing_unpack", "unpack", bundle, state, "--base", base, "--expect", tip)
    require(run(core, "verify", state, "--expect", tip) == before, "overwrote existing state")
    wrong = shutil.copytree(base, root / "wrong-base")
    (wrong / "Numbers.json").write_bytes(b"{}\n")
    refuses("wrong_base", "unpack", bundle, target, "--base", wrong, "--expect", tip)

    for what in ("record_escape", "swapped_decisions", "edited_log", "edited_object",
                 "missing_object", "extra_object", "symbolic_link", "hard_link"):
        bad = shutil.copytree(bundle, root / ("bad-" + what))
        index = load(bad / "index.json")
        records = index["records"]
        sample = next((bad / "objects").iterdir())
        if what == "record_escape":
            records["../escape"] = sample.name
        elif what == "swapped_decisions":
            a, b = [path for path in records if "/decision-" in path][:2]
            records[a], records[b] = records[b], records[a]
        elif what == "edited_log":
            index["journal"][-1]["actor"] = "other"
        elif what == "edited_object":
            sample.write_bytes(sample.read_bytes() + b"!")
        elif what == "missing_object":
            sample.rename(root / "missing")
        elif what == "extra_object":
            (bad / "objects" / ("0" * 64)).write_bytes(b"surplus")
        else:
            external = sample.rename(root / ("outside-" + what))
            if what == "symbolic_link":
                sample.symlink_to(external)
            else:
                os.link(external, sample)
        save(bad / "index.json", index)
        refuses(what, "unpack", bad, target, "--base", base, "--expect", tip)
        require(not target.exists() and not (root / "escape").exists(), "unsafe output")

    live = root / "unfinished"
    run(core, "init", live, "--base", base, "--plan", fleet / "sample" / "plan.json")
    open_tip = run(core, "dispatch", live)["tip"]
    refuses("unsealed", "pack", live, target, "--expect", open_tip)
    require(not target.exists(), "wrote an unverified destination")

    # A valid ledger can also record an unsuccessful combined trial.
    joint = run(fleet / "test" / "joint.py", fleet, root / "joint")
    failed_tip = joint["conflict"]["verify"]["tip"]
    run(tool, "pack", "joint/conflict/state", "failed", "--expect", failed_tip)
    run(tool, "unpack", "failed", "failed-copy", "--base", "joint/base", "--expect", failed_tip)
    reason = run(core, "restore", "failed-copy", "c1", reject=True)
    require("tested candidate" in reason and
            run(core, "verify", "failed-copy", "--expect", failed_tip)["verified"], "failed candidate")
    passed.append("reject_restore_failed_candidate")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fleet", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    root = args.output.absolute()
    root.mkdir(parents=True, exist_ok=False)
    result = {"ok": False, "passed": [], "failed": []}
    try:
        test(args.fleet.resolve(strict=True), root, result["passed"])
        result["ok"] = True
    except Exception as exc:
        result["failed"].append(str(exc)[-800:])
    save(root / "report.json", result)
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
