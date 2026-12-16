"""Exercise the unmodified Workcycle 2.0.1 and Fleet CLIs in new directories."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import WC, FLEET, PY, env, load


def main(tmp):
    def run(script, *args, plain=False):
        proc = subprocess.run([*PY, str(script), *map(str, args)], env=env(tmp), cwd=tmp,
                              capture_output=True, timeout=600, stdin=subprocess.DEVNULL)
        if proc.returncode != 0:
            raise RuntimeError((script.name, proc.stdout[-320:], proc.stderr[-600:]))
        obj = {} if plain else json.loads(proc.stdout)
        assert obj.get("ok", True), script.name
        print("PASS", script.name, flush=True)
        return obj

    legacy = run(WC / "tests/verify.py")
    assert len(legacy["outcomes"]) == 20
    anchored = run(WC / "tests/anchored.py")
    assert anchored["mode"] == "exercise"
    assert legacy["core"] == anchored["balance"]["coreBefore"] == anchored["balance"]["coreAfter"]
    test = FLEET / "test"
    pair = run(test / "guard.py", tmp / "pairs")
    assert len(pair["cases"]) == 12 and pair["exercise_only"] and pair["verified"]["verified"]
    assert pair["parallel"]["both_partial_files_observed"] and pair["parallel"]["overlap_ns"] > 0
    assert pair["retest"]["state"] == "tested" and not pair["verified"]["applied"]
    joint = run(test / "joint.py", FLEET, tmp / "joint")
    proof = tmp / "adapter"
    proof.mkdir()
    run(test / "adapter.py", proof, plain=True)
    [summary] = proof.glob("*/summary.json")
    regression = run(test / "regression.py", FLEET / "flow.py", tmp / "cli")
    bundle = run(test / "bundle.py", FLEET, tmp / "transfer")
    return {"workcycle": len(legacy["outcomes"]), "anchored_rejections": len(anchored["anchored"]["reject"]),
            "fleet_guards": len(pair["cases"]), "calls": pair["calls"] if type(pair["calls"]) is int else len(pair["calls"]),
            "joint": joint["ok"], "adapter": len(load(summary)["results"]),
            "regression": regression["checks"], "expected_refusals": regression["refusals"],
            "bundle": len(bundle["passed"]), "python": sys.version.split()[0]}


if __name__ == "__main__":
    if not __debug__:
        sys.exit("run with assertions enabled")
    with tempfile.TemporaryDirectory(prefix="adk compat ") as work:
        print(json.dumps(main(Path(work).resolve()), sort_keys=True))
