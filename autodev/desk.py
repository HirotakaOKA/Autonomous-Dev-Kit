"""A session uses an unmodified Workcycle book and, optionally, a Fleet state."""
from pathlib import Path
import tempfile

from . import team
from .common import (ADAPTERS, CYCLE, KIT, WC, digest, encode, execute, hash_obj, is_sha, parse,
                     load, need, path_of, read, save, wc, fresh)

PROJECTS = ("loadlens", "azure-relay", "after-blue", "prompt-shelf")
EXAMPLES = {"brief": WC / "examples/scope", "data": WC / "examples/table",
            **{k: KIT / "examples" / k for k in PROJECTS}}


def start(dest, *, example=None, ticket=None, plan=None, base=None, simulate=False, max_active=3):
    need(1 <= max_active <= 8, "max-active must be between 1 and 8")
    need(bool(plan) == bool(base), "supply both --plan and --base")
    need(sum([bool(example), bool(ticket), bool(plan)]) == 1, "choose one input")
    need(not simulate or example == "team", "only the fixed team rehearsal is automated")
    group = example == "team" or bool(plan)
    root = fresh(dest)
    if group:
        ticket = team.init(root, plan=plan, base=base, rehearse=simulate, max_active=max_active)
    elif example:
        ticket = EXAMPLES[example] / "ticket.json"
        # Give the old arithmetic example a bound form without modifying the original kit.
        if example == "data":
            local = root / "contract"
            local.mkdir()
            (local / "values.csv").write_bytes(read(ticket.parent / "values.csv"))
            save(local / "ticket.json", {**load(ticket), "review": "anchored/1"})
            ticket = local / "ticket.json"
    ticket = path_of(ticket)
    spec = load(ticket)
    ref = spec["adapter"]
    need(ref in ADAPTERS and group == (ref == "fleet-result@1"), "unsupported task or adapter")
    if not example:
        need(spec.get("review") == "anchored/1", "use an anchored/1 ticket for live work")
    adapter, trust = ADAPTERS[ref]
    check = execute(CYCLE, "inspect", adapter)
    need(check["digest"] == trust and check["ref"] == ref, "untrusted adapter")
    mode = "exercise" if example else "live"
    wc(root, "init", "kit", "--mode", mode, "--workers", "maker,shift",
       "--reviewers", "audit", "--owners", "lead")
    wc(root, "register", adapter, "--trust", trust, "--actor", "maker")
    locked = wc(root, "lock", ticket, "--actor", "maker")
    need(locked["ref"] == ref, "different adapter was locked")
    return snapshot(root)


def snapshot(root, expect=None):
    root = path_of(root)
    state = wc(root, "check")
    need(state["consistent"] and len(state["records"]) == 1, "expected one kit ticket")
    item = state["records"][0]
    ticket = wc(root, "show", item["id"], "ticket")
    detail = wc(root, "resume", item["id"])
    ref = ticket["adapter"]
    need(ref in ADAPTERS and detail["ref"] == ref, "unknown checker")
    # The engine verifies registered code bytes and the manifest against this pinned digest.
    history = load(root / "ledger/history.json", 512 << 20)
    registrations = [e for e in history["events"] if e["kind"] == "register"]
    need(len(registrations) == 1 and registrations[0]["key"] == ref and
         registrations[0]["data"]["digest"] == ADAPTERS[ref][1], "unexpected registration")
    need(detail["head"] == item["head"], "concurrent state change")
    snap = {"format": "adk.snapshot/1", "mode": state["mode"], "workspace": state["workspace"],
            "engine": state["engine"], "tip": state["tip"], "events": state["events"],
            "ticket": hash_obj(ticket), "item": item["id"], "head": item["head"],
            "stage": item["stage"], "adapter": ref, "next": detail["next"],
            "attempt": detail["attempt"], "artifact": detail.get("artifact")}
    if ref == "fleet-result@1":
        snap["fleet"] = team.summary(root, ticket)
        if snap["artifact"]:
            submitted = load(root / "ledger/objects" / snap["artifact"])
            actual = team.handoff(root, snap["fleet"], submitted["candidate"]["id"])
            need(submitted == actual, "Fleet changed or proof does not match")
    wc(root, "check", "--expect", state["tip"])
    mark = hash_obj(snap)
    if expect is not None:
        need(is_sha(expect) and mark == expect, "wrong workspace or stale checkpoint")
    return {"checkpoint": mark, "snapshot": snap}


def submit(root, expect, *, artifact=None, candidate=None, actor="maker"):
    root = path_of(root)
    current = snapshot(root, expect)["snapshot"]
    need(current["next"] == "run", "not at the submission step")
    group = "fleet" in current
    need((group and candidate and artifact is None) or
         (not group and artifact and candidate is None), "expected one matching submission type")
    with tempfile.TemporaryDirectory(prefix="adk-submit-") as tmp:
        path = Path(tmp) / "artifact"
        if group:
            doc = team.handoff(root, current["fleet"], candidate)
            save(path, doc)
        else:
            data = read(artifact)
            data.decode("utf-8")
            if current["mode"] == "live" and current["adapter"] == "observations@1":
                receipt = parse(data)
                need(set(receipt) == {"checkpoint", "observations"} and receipt["checkpoint"] == expect,
                     "observations do not match this attempt")
                data = (encode(receipt["observations"], pretty=True) + b"\n")
            path.write_bytes(data)
        # The CLI uses the item head, so it also rejects a race with another submitted change.
        result = wc(root, "run", current["item"], "--on", current["head"], "--actor", actor,
                    "--artifact", path, codes=(0, 1))
    status = snapshot(root)
    need(status["snapshot"]["head"] == result["head"], "state moved after submission")
    return status


def review(root, expect, actor, note, verdict):
    need(actor == "audit", "use an independent reviewer")
    snap = snapshot(root, expect)["snapshot"]
    need(snap["next"] == "review", "review is not ready")
    with tempfile.TemporaryDirectory(prefix="adk-review-") as tmp:
        form = Path(tmp) / "findings.json"
        value = load(note, 65536)
        need(value["run"] == snap["head"], "review belongs to another attempt")
        save(form, value)
        updated = wc(root, "review", snap["item"], "--actor", actor, "--on", snap["head"],
                     "--verdict", verdict, "--note", form)
    status = snapshot(root)
    need(status["snapshot"]["head"] == updated["head"], "state moved after review")
    return status


def demo(dest, example):
    state = start(dest, example=example, simulate=example == "team")
    if example == "team":
        return submit(dest, state["checkpoint"], candidate="c1")
    base = EXAMPLES[example]
    if example == "data":
        state = submit(dest, state["checkpoint"], artifact=base / "initial.json")
        need(state["snapshot"]["stage"] == "rework", "missing values must not count as zero")
    file = {"data": "checked.json", "brief": "draft.md"}.get(example, "observations.json")
    return submit(dest, state["checkpoint"], artifact=base / file)


def project_snapshot(status):
    # Do not export names, directory paths, ticket text, user evidence or commands through MCP.
    s = status["snapshot"]
    return {"format": "adk.public-summary/1", "checkpoint": status["checkpoint"],
            "mode": s["mode"], "stage": s["stage"], "events": s["events"],
            "attempt": s["attempt"], "jobs": len(s.get("fleet", {}).get("jobs", {})),
            "candidates": len(s.get("fleet", {}).get("candidates", {}))}


def worksheet(root, status):
    """Copy identity fields only. No expected result becomes a measured value."""
    s = status["snapshot"]
    need(s["mode"] == "live" and s["adapter"] == "observations@1" and s["next"] == "run",
         "expected a live observation ticket ready for submission")
    spec = wc(root, "show", s["item"], "ticket")
    ids = spec["inputs"]
    need(hash_obj(spec) == s["ticket"] and set(ids) == {"contract", "candidate"},
         "expected a frozen contract and candidate")
    source = read(root / "ledger/objects" / ids["contract"])
    need(digest(source) == ids["contract"], "contract bytes changed")
    cases = parse(source)
    need(type(cases) is dict and 1 <= len(cases) <= 128 and
         all(type(fields) is dict and fields for fields in cases.values()), "invalid observation fields")
    rows = [{"id": name, "values": {field: None for field in fields}} for name, fields in cases.items()]
    return {"draft": True, "checkpoint": status["checkpoint"],
            "observations": {"format": "observations/1", "target": spec["target"], **ids, "runs": rows}}
