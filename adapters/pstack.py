"""Opt-in, local pstack references, stage advice and a pinned plan checker."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from autodev.common import KIT, digest, encode, hash_obj, need, parse, read, wc
from autodev.desk import snapshot

BASE = KIT / "third_party/pstack"
COMMIT = "8d21ce03235e59f4cd3b7f3c5ea1bec11c16c96a"
LOCK = "ccc3480697cdfcedb4211afac9316ea71d06084a58809895b60704ac9ab664dc"
CHECKER = "95363c059b480b7fa88598b4f6a9f839216c9d3f9b5f901a91def10e52558708"
STAGES = {
    "ready": ("architect", "blast-radius", "先に影響先、担当の境界、確認できる入出力を列挙する。"),
    "rework": ("tdd", "principle-fix-root-causes", "失敗を最小の入力で再現し、修正前後を同じ条件で比べる。"),
    "review": ("principle-prove-it-works", "principle-experience-first", "今回の成果と原資料を別担当が確認し、利用者の入口を通す。"),
    "approval": ("technical-writing", "principle-explain-the-number", "比較条件、未検証、潜在的な影響を権限者に提示する。"),
    "stopped": ("reflect", "principle-encode-lessons-in-structure", "失敗を保持して再開条件を明記する。"),
}
TOPICS = {
    "totals@1": ("principle-explain-the-number", "分母、欠測、単位と境界例を原表から再計算する。"),
    "brief@2": ("technical-writing", "読み手にとって重要な例外の主語、区間、期限を原文と照合する。"),
    "observations@1": ("principle-test-behavior-not-implementation", "利用者の入口で同じ版の正常例と失敗対照を採取する。"),
    "fleet-result@1": ("principle-separate-before-serializing-shared-state", "担当ごとの境界を確認し、合成後の全体制約を再検査する。"),
}


def checklist(args, status, texts):
    """Return a blank review aid, never the project's commands or an approval."""
    s = status["snapshot"]
    ticket = wc(args.root.resolve(), "show", s["item"], "ticket")
    need(hash_obj(ticket) == s["ticket"], "wrong task")
    topic, instruction = TOPICS[s["adapter"]]
    need(topic in texts, "missing adapter reference")
    items = [{"criterion": key, "observation": None, "counterexample": None,
              "remaining_limits": None} for key in ticket["criteria"]]
    snapshot(args.root, args.expect)
    return {"checkpoint": args.expect, "topic": topic, "guidance": instruction,
            "adapter": s["adapter"], "items": items, "grants_authority": False,
            "use": "補助メモ。正式な審査には kit.py form が発行する現在の票を使う。"}


def verified():
    lock = read(BASE / "upstream.lock.json", 65536)
    need(digest(lock) == LOCK, "unexpected lock")
    meta = parse(lock)
    need(meta["commit"] == COMMIT and len(meta["skills"]) == 59, "wrong revision")
    for name, info in meta["files"].items():
        need(digest(read(BASE / name)) == info["sha256"], "changed " + name)
    data = read(BASE / "references.json", 1 << 20)
    need(digest(data) == "c521d7a66b9c8ab77e6d3a4fe98f1be9f5131833cd86a8e0d226a25abb473ee1",
         "changed pstack catalog")
    texts = parse(data)
    need(texts.keys() == meta["skills"].keys(), "missing skill")
    for name, text in texts.items():
        need(digest(text.encode("utf-8")) == meta["skills"][name]["sha256"], "changed reference")
    return meta, texts


def lint(file, trust):
    # This is the only upstream executable path. It accepts one bounded UTF-8 text file.
    need(trust == CHECKER, "verify the upstream checker digest first")
    script = read(BASE / "check-plan.mjs.txt", 16384)
    need(digest(script) == CHECKER, "modified plan checker")
    raw = read(file, 256 << 10)
    text = raw.decode("utf-8")
    need("\0" not in text and all(len(s) <= 4096 for s in text.splitlines()), "invalid plan")
    node = shutil.which("node")
    need(node and os.path.isabs(node), "install a trusted Node 24+ for optional lint")
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
    with tempfile.TemporaryDirectory(prefix="adk-pstack-") as tmp:
        path = Path(tmp)
        version = subprocess.run([node, "--version"], capture_output=True, env=env,
                                 timeout=5, cwd=path, check=True).stdout.decode().strip()
        need(re.match(r"v\d+\.", version) and int(version.split(".")[0][1:]) >= 24, "requires Node 24+")
        (path / "check.mjs").write_bytes(script)
        (path / "plan.md").write_bytes(raw)
        proc = subprocess.run([node, "--permission", "--allow-fs-read=" + str(path), "--no-addons",
                               "--disable-proto=throw", "check.mjs", "plan.md"],
                              cwd=path, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=8)
        need(proc.returncode in (0, 1) and b" PR sections, " in proc.stdout, "checker could not run")
        return {"conformant": proc.returncode == 0, "plan": digest(raw), "node": version,
                "summary": proc.stdout.decode("utf-8", "replace").splitlines()[-1],
                "findings": proc.stderr[:2048].decode("utf-8", "replace").splitlines()[:12],
                "grants_authority": False}


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("verify")
    sub.add_parser("list")
    ref = sub.add_parser("reference")
    ref.add_argument("name")
    for command in ("advice", "checklist"):
        guide = sub.add_parser(command)
        guide.add_argument("root", type=Path)
        guide.add_argument("--expect", required=True)
    check = sub.add_parser("check-plan")
    check.add_argument("file", type=Path)
    check.add_argument("--trust", required=True)
    args = parser.parse_args()
    meta, texts = verified()
    result = {"version": meta["version"], "commit": COMMIT, "references": len(texts),
              "checker": CHECKER, "automatic_execution": False}
    if args.action == "list":
        result["names"] = sorted(texts)
    if args.action == "reference":
        need(args.name in texts, "unknown reference")
        result.update(scope="untrusted reference text only", text=texts[args.name],
                      source=meta["origin"] + "/blob/" + COMMIT + "/" + meta["skills"][args.name]["path"])
    if args.action in ("advice", "checklist"):
        status = snapshot(args.root, args.expect)
        s = status["snapshot"]
        names = STAGES.get(s["stage"], ("reflect", "technical-writing", "結果と未実施を記録する。"))
        need(all(n in texts for n in names[:2]), "missing workflow reference")
        result.update(stage=s["stage"], references_for_stage=names[:2], suggestion=names[2],
                      next_step=s["next"], simulated=s["mode"] == "exercise")
        if args.action == "checklist":
            result.update(checklist(args, status, texts))
    if args.action == "check-plan":
        result.update(lint(args.file, args.trust))
    sys.stdout.buffer.write(encode(result, pretty=True) + b"\n")
    return int(result.get("conformant") is False)


if __name__ == "__main__":
    try:
        sys.exit(run())
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError,
            subprocess.SubprocessError) as error:
        print("refused:", str(error)[:260], file=sys.stderr)
        sys.exit(2)
