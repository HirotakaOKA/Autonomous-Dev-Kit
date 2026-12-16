"""Two synthetic clearance trials. Reviews are simulated, no application or approval.
Run with python3 -IB joint.py FLEET_DIR NEW_DIRECTORY. Python 3.10+.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

# The same trusted test runs against each branch and against the assembled tree.
CHECK = """import json, sys
from pathlib import Path
tree, job, binding = sys.argv[1:]
floor, beam = (int((Path(tree) / file).read_bytes()) for file in ("floor.mm", "beam.mm"))
space = beam - floor
ok = space >= 2200
detail = f"梁下端 {beam} mm と床面 {floor} mm の差は {space} mm。判定下限は 2200 mm。"
print(json.dumps({"binding":binding, "checks":{"gap":{"ok":ok,"detail":detail}}}))
sys.exit(0 if ok else 1)
""".encode("utf8")
LIMIT = {"gap": "梁下端から床面を引いた高さが 2200 mm 以上あること。"}
JOBS = [dict(id=k, owner="author_"+k, reviewer="reader_"+k, needs=[],
             write=[k+".mm"], deliver=[k+".mm"], intent=goal, accept=LIMIT)
        for k, goal in (("floor", "仕上げ床をかさ上げする。"), ("beam", "梁の下端を下げる。"))]


def require(condition, reason):
    if not condition:
        raise RuntimeError(str(reason))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, obj):
    with path.open("xb") as f:
        f.write((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf8"))
    return path


def heights(tree):
    return tuple(int((Path(tree) / f).read_bytes()) for f in ("floor.mm", "beam.mm"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fleet", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    root, fleet = args.output.absolute(), args.fleet.resolve(strict=True)
    cli, runner = fleet / "flow.py", fleet / "adapter/local.py"
    root.mkdir(parents=True, exist_ok=False)
    logs = root / "events.jsonl"

    def call(*argv, refuse=False):
        cmd = [str(a) for a in argv]
        r = subprocess.run([sys.executable, "-IB", *cmd], cwd=root, timeout=30, capture_output=True)
        err = r.stderr.decode("utf8", errors="replace").strip()
        with logs.open("ab") as f:
            event = dict(argv=cmd, code=r.returncode, stderr=err, stdout=r.stdout.decode("utf8"))
            f.write(json.dumps(event).encode("ascii") + b"\n")
        require(r.returncode == (2 if refuse else 0), (cmd, err))
        return err if refuse else json.loads(r.stdout)

    base = root / "base"
    base.mkdir()
    (base / "Check.py").write_bytes(CHECK)
    (base / "floor.mm").write_bytes(b"0\n")
    (base / "beam.mm").write_bytes(b"2700\n")
    baseline = call(cli, "fingerprint", base)["sha"]
    plan = save(root / "plan.json", dict(format="fleet/1", root=baseline, name="Clearance",
                                         validator="Check.py", final=LIMIT, jobs=JOBS))
    summary = dict(simulated_reviews=True, baseline_mm=2700, minimum_mm=2200, base=baseline,
                   plan=digest(plan.read_bytes()), validator=digest(CHECK), applied=False,
                   tools={path.name: digest(path.read_bytes()) for path in (cli, runner, Path(__file__))})

    def trial(name, beam, expected):
        folder = root / name
        state = folder / "state"
        folder.mkdir()
        result = {"single_mm": {}, "delta_mm": {"floor": 300, "beam": beam - 2700}}

        def flow(verb, *options, **flags):
            return call(cli, verb, state, *options, **flags)

        def prove(job, sealed, gap, ok=True):
            proof = folder / ("proof-" + job)
            receipt = call(runner, sealed["request"], proof, "--trust", digest(CHECK))
            check = receipt["checks"]["gap"]
            require(check["ok"] is ok and receipt["code"] == int(not ok)
                    and f"差は {gap} mm。" in check["detail"], receipt)
            return proof

        flow("init", "--base", base, "--plan", plan)
        packets = {a["id"]: a for a in flow("dispatch")["packets"]}
        require(set(packets) == {"floor", "beam"}, "dispatch")
        for job, pair in zip(JOBS, ((300, 2700), (0, beam))):
            key = job["id"]
            ticket = packets[key]
            tree = Path(ticket["tree"])
            actor = ("--actor", job["owner"], "--on", ticket["token"])
            flow("claim", key, *actor)
            require(heights(tree) == (0, 2700), "branch contains another change")
            value = pair[0] if key == "floor" else pair[1]
            (tree / job["write"][0]).write_bytes(f"{value}\n".encode("ascii"))
            require(heights(tree) == pair, key)
            gap = pair[1] - pair[0]
            proof = prove(key, flow("seal", key, *actor), gap)
            review = flow("collect", key, *actor, "--proof", proof)
            require(review["state"] == "review", review)
            form = json.loads(Path(review["form"]).read_bytes())
            form.update(verdict="accept", notes={"gap": f"演習の模擬点検で {gap} mm を確認。下限 2200 mm を満たす。"})
            path = save(folder / (key + "-review.json"), form)
            accepted = flow("review", key, "--actor", job["reviewer"], "--form", path)
            require(accepted["state"] == "accepted", accepted)
            result["single_mm"][key] = gap
        item = flow("candidate")
        require(item["id"] == "c1" and heights(item["tree"]) == (300, beam), "joint heights")
        passed = expected == "tested"
        proof = prove("candidate", item, beam - 300, passed)
        outcome = flow("retest", "c1", "--proof", proof)
        require(outcome["state"] == expected and outcome["applied"] is False, outcome)
        result.update(combined_mm=beam-300, retest=outcome)
        if passed:
            restored = flow("restore", "c1")
            require(restored["sha"] == item["sha"] and restored["tree"] != item["tree"]
                    and heights(restored["tree"]) == (300, beam), "wrong restored candidate")
            result["restore_c1"] = "ok"
        else:
            why = flow("restore", "c1", refuse=True)
            require("tested candidate" in why and flow("status")["tip"] == outcome["tip"], why)
            result["restore_c1"] = why
        original = flow("restore")
        require(original["sha"] == baseline and heights(original["tree"]) == (0, 2700), "base")
        result["restore_base_mm"] = 2700
        result["verify"] = flow("verify")
        require(result["verify"]["verified"] and not result["verify"]["applied"], "audit")
        return result

    summary["conflict"] = trial("conflict", 2400, "failed")
    summary["control"] = trial("control", 2550, "tested")
    prior = call(cli, "verify", root / "conflict/state")
    require(prior == summary["conflict"]["verify"], "first trial changed")
    require(call(cli, "fingerprint", base)["sha"] == baseline, "base changed")
    summary.update(ok=True, events_sha256=digest(logs.read_bytes()))
    save(root / "report.json", summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
