"""Check a declared, finite set of observations. Receives data only."""
import hashlib
import json
import re
import sys


def strict(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate key")
    return dict(pairs)


def reject(_):
    raise ValueError("invalid number")


def parse(s):
    return json.loads(s, object_pairs_hook=strict, parse_constant=reject)


def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def canonical(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False, allow_nan=False)


def matches(rule, value):
    if type(rule) is not list or len(rule) != 2:
        return False
    op, expected = rule
    if op == "eq":
        return canonical(value) == canonical(expected)
    if op not in ("min", "max") or type(value) not in (int, float) or type(expected) not in (int, float):
        return False
    canonical([value, expected])
    return value >= expected if op == "min" else value <= expected


def inspect(q):
    inputs = q["inputs"]
    rules, report = parse(inputs["contract"]), parse(q["artifact"])
    if type(rules) is not dict or type(report) is not dict:
        raise ValueError("expected objects")
    names = set(rules)
    if not names or len(names) > 128 or not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", k) for k in names):
        raise ValueError("invalid rule set")
    bound = (set(inputs) == {"contract", "candidate"} and
             set(report) == {"format", "target", "contract", "candidate", "runs"} and
             report["format"] == "observations/1" and report["target"] == q["target"] and
             report["contract"] == digest(inputs["contract"]) and
             report["candidate"] == digest(inputs["candidate"]))
    seen = {}
    runs = report["runs"]
    if not isinstance(runs, list):
        raise ValueError("runs")
    for run in runs:
        if (set(run) != {"id", "values"} or run["id"] in seen or
                not isinstance(run["values"], dict)):
            return bound, False, False
        seen[run["id"]] = run["values"]
    complete = names == seen.keys() and all(isinstance(rules[k], dict) and rules[k] and
                  all(field.strip() for field in rules[k]) and
                  rules[k].keys() == seen[k].keys() for k in names)
    ok = complete and all(matches(rule, seen[k][field]) for k in names for field, rule in rules[k].items())
    return bound, complete, bool(ok)


q = parse(sys.stdin.buffer.read())
try:
    results = inspect(q)
except (TypeError, ValueError, KeyError, AttributeError, RecursionError, OverflowError):
    results = (False, False, False)
labels = ("対象版・候補・条件の一致", "事例と観測欄の過不足なし", "全観測値が規則を満たす")
checks = [{"id": k, "ok": ok, "detail": label + ("　適合" if ok else "　要再検査")}
          for k, ok, label in zip(("subject", "coverage", "behavior"), results, labels)]
print(json.dumps({"format": "workcycle.result/1", "binding": q["binding"], "checks": checks}))
