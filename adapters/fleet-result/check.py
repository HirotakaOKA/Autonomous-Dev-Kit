"""Review the redacted Fleet handoff. Never access external paths."""
import json
import re
import sys


def unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate JSON field")
    return dict(pairs)


def parse(data):
    return json.loads(data, object_pairs_hook=unique)


def sha(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def inspect(q):
    origin = parse(q["inputs"]["baseline"])
    result = parse(q["artifact"])
    matched = (set(result) == {"format", "identity", "tip", "jobs", "candidate", "applied"} and
               result["format"] == "fleet-result/1" and result["identity"] == origin["identity"] and
               result["identity"]["root"] == q["target"]["revision"] and
               result["identity"]["name"] == q["target"]["name"] and
               sha(result["tip"]) and result["applied"] is False)
    jobs = result["jobs"]
    expected = origin["assignments"]
    owners = {v["owner"].casefold() for v in expected.values()}
    reviewers = {v["reviewer"].casefold() for v in expected.values()}
    approved = bool(jobs) and not (owners & reviewers) and jobs.keys() == expected.keys()
    for name, job in jobs.items():
        approved = approved and (set(job) == {"owner", "reviewer", "state", "review", "evidence"} and
            job["state"] == "accepted" and sha(job["evidence"]) and sha(job["review"]) and
            all(expected[name][field] == job[field] for field in ("owner", "reviewer")))
    c = result["candidate"]
    tested = (set(c) == {"id", "tree", "evidence", "state", "reviews"} and
              re.fullmatch("c[1-9][0-9]*", c["id"]) is not None and c["state"] == "tested" and
              sha(c["tree"]) and sha(c["evidence"]) and
              c["reviews"] == {name: d["review"] for name, d in jobs.items()})
    return matched, approved, tested


q = parse(sys.stdin.buffer.read())
try:
    rows = inspect(q)
except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
    rows = (False, False, False)
labels = ("基準・計画・実行の一致と未適用", "全担当が分離され審査済み", "同じ審査票を使った統合候補の再試験")
checks = [{"id": name, "ok": ok, "detail": label + ("　適合" if ok else "　不一致")}
          for name, ok, label in zip(("identity", "independent", "retest"), rows, labels)]
print(json.dumps({"format": "workcycle.result/1", "binding": q["binding"], "checks": checks}))
