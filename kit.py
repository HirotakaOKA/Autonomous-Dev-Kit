#!/usr/bin/env python3
"""Local-only task and handoff CLI. No model calls, Git operations or approvals."""
import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from autodev import desk, team
from autodev.common import (ADAPTERS, CORES, CYCLE, encode, execute, need, path_of,
                            pin, save, wc)

EXAMPLES = [*desk.EXAMPLES, "team"]


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_subparsers(dest="action", required=True)
    cmd.add_parser("doctor", help="check core and adapter hashes")
    for name, help_text in [
        ("start", "lock a ticket in a new working directory"),
        ("demo", "run synthetic inputs up to a review"),
        ("status", "check a trusted ledger and display its current checkpoint"),
        ("resume", "match an independent checkpoint before continuing"),
        ("submit", "check the selected local artifact or tested Fleet candidate"),
        ("dispatch", "create isolated directories for the next ready jobs"),
        ("validate", "run a specifically trusted validator on a frozen Fleet input"),
        ("form", "write a fresh review form without accepting it"),
        ("worksheet", "prepare a blank observation sheet bound to the current live attempt"),
        ("review", "record an independent review, without owner approval"),
        ("export", "write the restricted MCP summary"),
    ]:
        a = cmd.add_parser(name, help=help_text)
        a.add_argument("root", type=Path)
        if name == "start":
            choose = a.add_mutually_exclusive_group(required=True)
            choose.add_argument("--example", choices=EXAMPLES)
            choose.add_argument("--ticket", type=Path)
            choose.add_argument("--plan", type=Path)
            a.add_argument("--base", type=Path)
        if name == "demo":
            a.add_argument("--example", choices=EXAMPLES, default="data")
        if name in ("dispatch", "start"):
            a.add_argument("--max-active", type=int, default=3 if name == "start" else None)
        if name not in ("start", "demo", "status"):
            a.add_argument("--expect", required=True, help="independently saved checkpoint SHA-256")
        if name == "submit":
            what = a.add_mutually_exclusive_group(required=True)
            what.add_argument("--artifact", type=Path)
            what.add_argument("--candidate")
            a.add_argument("--actor", choices=["maker", "shift"], default="maker")
        if name == "validate":
            part = a.add_mutually_exclusive_group(required=True)
            part.add_argument("--job")
            part.add_argument("--candidate")
            a.add_argument("--trust", required=True, help="SHA-256 of a separately reviewed validator")
            a.add_argument("--seconds", type=int, default=60)
        if name == "review":
            a.add_argument("--actor", required=True)
            a.add_argument("--verdict", choices=("return", "accept"), required=True)
            a.add_argument("--note", type=Path, required=True)
        if name in ("export", "form", "worksheet", "validate"):
            a.add_argument("--out", type=Path, required=True)
    return p.parse_args()


def run(a):
    op = a.action
    if op == "doctor":
        team.pin_sample()
        for file, sha in CORES.items():
            pin(file, sha)
        for ref, (folder, sha) in ADAPTERS.items():
            info = execute(CYCLE, "inspect", folder)
            need(info["digest"] == sha and info["ref"] == ref, "adapter differs: " + ref)
        return {"core": "Workcycle 2.0.1", "fleet": "fleet/1", "adapters": sorted(ADAPTERS)}
    root = path_of(a.root)
    if op == "demo":
        return desk.demo(root, a.example)
    if op == "start":
        return desk.start(root, example=a.example, ticket=a.ticket, plan=a.plan,
                          base=a.base, max_active=a.max_active)
    if op == "submit":
        return desk.submit(root, a.expect, artifact=a.artifact, candidate=a.candidate, actor=a.actor)
    if op == "review":
        return desk.review(root, a.expect, a.actor, a.note, a.verdict)
    status = desk.snapshot(root, getattr(a, "expect", None))
    s = status["snapshot"]
    if op == "dispatch":
        need("fleet" in s and s["next"] == "run", "no pending Fleet work")
        budget = s["fleet"]["max_active"]
        limit = a.max_active if a.max_active is not None else budget
        need(1 <= limit <= budget, "use the initial limit or a smaller number")
        jobs = team.dispatch(root, limit, s["fleet"]["tip"])
        return {**desk.snapshot(root), "packets": jobs}
    if op in ("form", "export", "worksheet", "validate"):
        out = path_of(a.out)
        need(not any(out.is_relative_to(root / d) for d in ("fleet", "contract", "ledger", "simulation")),
             "keep outputs outside the records")
        if op == "validate":
            need("fleet" in s and s["next"] == "run", "no open Fleet work")
            proof = team.validate(root, s["fleet"], job=a.job, candidate=a.candidate,
                                  trust=a.trust, out=out, seconds=a.seconds)
            return {**desk.snapshot(root, a.expect), **proof}
        if op == "export":
            obj = desk.project_snapshot(status)
        elif op == "worksheet":
            obj = desk.worksheet(root, status)
        else:
            need(s["stage"] == "review", "review is not ready")
            obj = wc(root, "form", s["item"])
            need(obj["run"] == s["head"], "stale review form")
        desk.snapshot(root, a.expect)
        return {"sha256": save(out, obj), "file": str(out), "checkpoint": status["checkpoint"]}
    return status


def main():
    try:
        result = run(arguments())
        sys.stdout.buffer.write(encode(result, pretty=True) + b"\n")
        return int(result.get("passed") is False or result.get("snapshot", {}).get("stage") in ("rework", "stopped"))
    except (ValueError, TypeError, KeyError, OSError, IndexError, AttributeError,
            RecursionError, OverflowError, subprocess.TimeoutExpired) as exc:
        print("refused:", str(exc)[:360], file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
