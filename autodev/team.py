"""Bind one independently verified Fleet run to one Workcycle task."""
import shutil

from .common import (CORES, FLEET, FLOW, RUNNER, digest, execute, flow, hash_obj,
                     is_sha, load, need, path_of, pin, read, save)

SAMPLE_VALIDATOR = "1f1714768a9f06319dd192b07cc2a064b44c82611fdf4678ce946b592e61898c"
SAMPLE = {
    "test/guard.py": "1c23784d31fb2a15b1e3aaa53ce2a0225fc8efb4c8062b3a2613759b7407e31c",
    "sample/plan.json": "2589a0efba30c9d1de56ae9ee49b03f459e62c9f70d6145c36fb92c5f7e2846d",
    "sample/writer.py": "32a0faccbaacd4995a86b418763e871f195a140ff2858c7095f7cbdeb2e60574",
    "sample/base/Check.py": SAMPLE_VALIDATOR,
    "sample/base/Numbers.json": "b49ee55092267077ff05496a682bd5bba518be1ddfd1a98c9ad9305bb327f93e",
}
ACTIVE = {"assigned", "running", "paused", "checking", "review"}


def pin_sample():
    for name, sha in SAMPLE.items():
        pin(FLEET / name, sha)


def baseline(root, limit):
    need(type(limit) is int and 1 <= limit <= 8, "invalid assignment limit")
    run, *events = load(root / "fleet/journal.json", 64 << 20)
    # Raw Fleet clients can also write. Replay their assignments, including completed ones.
    active = set()
    for event in events:
        verb, ident = event["verb"], event["id"]
        if verb in ("dispatch", "retry"):
            active.add(ident)
            need(len(active) <= limit, "assignment budget exceeded in Fleet history")
        elif verb == "review" or (verb == "collect" and event["data"]["state"] == "failed"):
            active.discard(ident)
    plan = load(root / "fleet/plan.json")
    need(run["tool"] == CORES[FLOW] and run["adapter"] == CORES[RUNNER], "untrusted Fleet tools")
    need(run["plan"] == hash_obj(plan) and run["source"] == plan["root"], "plan mismatch")
    return {"max_active": limit, "identity": {"name": plan["name"], "root": plan["root"],
                         "plan": run["plan"], "run": run["run"], "adapter": run["adapter"]},
            "assignments": {job["id"]: {k: job[k] for k in ("owner", "reviewer")}
                            for job in plan["jobs"]}, "final": plan["final"]}


def init(root, *, plan=None, base=None, rehearse=False, max_active=3):
    pin(RUNNER, CORES[RUNNER])
    pin(FLOW, CORES[FLOW])
    if rehearse:
        need(plan is None and base is None, "rehearsal accepts only the supplied sample")
        pin_sample()
        result = execute(FLEET / "test/guard.py", root / "simulation", timeout=240)
        need(result["ok"] and result["exercise_only"] and result["verified"]["verified"], "demo failed")
        # Keep the original, including its negative controls. No prior trial is reused.
        shutil.copytree(root / "simulation/state", root / "fleet")
        flow(root, "verify", "--expect", result["verified"]["tip"])
    else:
        plan = path_of(plan or FLEET / "sample/plan.json")
        base = path_of(base or FLEET / "sample/base")
        need(not root.is_relative_to(base), "choose a desk outside the input tree")
        data = load(plan)
        workers = {job["owner"].casefold() for job in data["jobs"]}
        reviewers = {job["reviewer"].casefold() for job in data["jobs"]}
        need(not (workers & reviewers or {"maker", "shift", "audit", "lead"} & (workers | reviewers)),
             "keep job owners, reviewers and aggregate roles separate")
        flow(root, "init", "--base", base, "--plan", plan)
    origin = baseline(root, max_active)
    record = root / "contract"
    record.mkdir()
    save(record / "baseline.json", origin)
    ticket = {
        "id": "assembly", "title": "各担当の審査と統合後の再試験を照合する",
        "target": {"name": origin["identity"]["name"], "revision": origin["identity"]["root"]},
        "inputs": {"baseline": "baseline.json"}, "adapter": "fleet-result@1",
        "review": "anchored/1", "limit": 2,
        "criteria": {"identity": "同じ基準、計画、実行であり、適用は行っていない。",
                     "independent": "各担当と点検者は別で、全ての審査が済んでいる。",
                     "retest": "合成した同じ候補が全体試験を通り、最終条件を満たす。"}}
    save(record / "ticket.json", ticket)
    if not rehearse:
        dispatch(root, max_active, flow(root, "verify")["tip"])
    return record / "ticket.json"


def dispatch(root, max_active, expected):
    status = flow(root, "status", "--expect", expected)
    active = sum(job["state"] in ACTIVE for job in status["jobs"].values())
    packets = []
    for name in status["ready"][:max(0, max_active - active)]:
        if name in status["ready"]:
            result = flow(root, "dispatch", name, "--expect", status["tip"])
            packets.extend(result["packets"])
            status = flow(root, "status", "--expect", result["tip"])
    return packets


def verified(root):
    check = flow(root, "verify")
    state = flow(root, "status", "--expect", check["tip"])
    need(check["verified"] and not state["applied"], "Fleet verification failed")
    saved = load(root / "contract/baseline.json")
    origin = baseline(root, saved["max_active"])
    need(origin == saved, "wrong Fleet run")
    active = sum(job["state"] in ACTIVE for job in state["jobs"].values())
    need(active <= origin["max_active"], "assignment budget exceeded")
    return origin, state


def summary(root, ticket):
    origin, state = verified(root)
    need(ticket["inputs"]["baseline"] == digest(read(root / "contract/baseline.json")),
         "Fleet baseline changed")
    active = {}
    for job, data in state["jobs"].items():
        if data["state"] in ("assigned", "running", "paused"):
            tree = root / "fleet" / data["folder"] / "tree"
            active[job] = execute(FLOW, "fingerprint", tree)["sha"]
    flow(root, "status", "--expect", state["tip"])
    return {"identity": origin["identity"], "tip": state["tip"], "events": state["events"],
            "max_active": origin["max_active"],
            "working": active,
            "ready": state["ready"], "jobs": {k: v["state"] for k, v in state["jobs"].items()},
            "candidates": {k: {"state": v["state"], "tree": v["tree"]}
                           for k, v in state["candidates"].items()}}


def handoff(root, snapshot, candidate):
    origin, state = verified(root)
    need(state["tip"] == snapshot["tip"] and snapshot["identity"] == origin["identity"],
         "stale Fleet work")
    need(candidate in state["candidates"] and candidate == "c" + str(len(state["candidates"])),
         "use the latest integrated candidate")
    c = state["candidates"][candidate]
    need(c["state"] == "tested", "untested or failed candidate")
    need(all(v["state"] == "accepted" for v in state["jobs"].values()), "unfinished jobs")
    jobs = {name: {**origin["assignments"][name], **{k: job[k] for k in ("review", "evidence", "state")}}
            for name, job in state["jobs"].items()}
    return {"format": "fleet-result/1", "identity": origin["identity"], "jobs": jobs,
            "tip": state["tip"], "applied": False,
            "candidate": {"id": candidate, **{k: c[k] for k in ("tree", "evidence", "state", "reviews")}}}


def validate(root, frozen, *, job, candidate, trust, out, seconds):
    """Run a reviewed validator on a sealed request. Never collect or approve the proof."""
    need(is_sha(trust) and 1 <= seconds <= 300, "check validator pin and timeout")
    state = flow(root, "status", "--expect", frozen["tip"])
    if job:
        need(frozen["jobs"].get(job) == "checking", "seal the assigned job before validating")
        info = flow(root, "where", job, "--expect", frozen["tip"])
        request = path_of(info["request"])
        need(info["trust"] == trust, "unexpected validator")
    else:
        need(candidate in state["candidates"] and state["candidates"][candidate]["state"] == "candidate",
             "candidate is missing or already tested")
        request = path_of(root / "fleet" / state["candidates"][candidate]["folder"] / "request.json")
    need(request.is_relative_to(root / "fleet"), "request outside the verified run")
    report = execute(RUNNER, request, out, "--trust", trust, "--timeout", seconds, timeout=seconds + 30)
    need(report == load(out / "report.json") and report["binding"] == load(request)["binding"]
         and report["validator"] == trust and report["adapter"] == CORES[RUNNER], "unbound proof")
    return {"proof": str(out), "passed": report["code"] == 0 and
            all(row["ok"] is True for row in report["checks"].values()), "code": report["code"],
            "sha256": digest(read(out / "report.json"))}
