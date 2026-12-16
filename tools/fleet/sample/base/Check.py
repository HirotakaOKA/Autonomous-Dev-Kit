"""Pinned, read-only arithmetic check. Reviewers separately check presentation."""
import json
import sys
from pathlib import Path

base, job, binding = sys.argv[1:]
tree = Path(base)
parts = json.loads((tree / "Numbers.json").read_bytes())
# Deliberately check the number rather than the required written form at
# the two leaves. A sample return illustrates the purpose of the review.
files = {"left": "parts/left/n.txt", "right": "parts/right/n.txt", "join": "total.txt"}
wanted = {key: sum(values) for key, values in parts.items()}
wanted["join"] = sum(wanted.values())
selected = ("left", "right", "join") if job in ("join", "candidate") else (job,)
observed = {}
try:
    for key in selected:
        raw = (tree / files[key]).read_bytes()
        observed[key] = int(raw.decode("ascii"))
    passed = all(observed[key] == wanted[key] for key in selected)
    if job == "candidate":
        passed &= all((tree / files[key]).read_bytes() == b"%d\n" % wanted[key] for key in selected)
except (OSError, ValueError):
    passed = False

label = "total" if job == "candidate" else "value"
description = "数列の和と一致しました。" if passed else "数列の和又は最終表記が一致しません。"
print(json.dumps({"binding": binding, "checks": {label: {
    "ok": passed, "detail": description + str(observed)
}}}))
sys.exit(0 if passed else 1)
