"""Verify the retained bytes. Optional comparisons read local files without running them."""
import argparse
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from autodev.common import KIT, digest, encode, need, parse, path_of, pin, read

LOCK = "439650ddb65b3b5f6751091190304c7de063c7ba30ff820193d2c7682e98df9b"
PSTACK_LOCK = "ccc3480697cdfcedb4211afac9316ea71d06084a58809895b60704ac9ab664dc"


def compare(folder, name, rows):
    base = path_of(folder)
    prefix = "tools/" + name + "/"
    selected = {k[len(prefix):]: v for k, v in rows.items() if k.startswith(prefix)}
    for relative, sha in selected.items():
        pin(base / relative, sha)
    return len(selected)


def pstack(folder):
    path = path_of(folder)
    local = KIT / "third_party/pstack"
    lock = read(local / "upstream.lock.json")
    need(digest(lock) == PSTACK_LOCK, "unexpected pstack manifest")
    meta = parse(lock)
    skills = parse(read(local / "references.json"))
    need(len(skills) == 59 and skills.keys() == meta["skills"].keys(), "unexpected skill count")
    for name, info in [*meta["skills"].items(), *meta["files"].items()]:
        upstream = read(path / info["path"])
        retained = skills[name].encode() if name in skills else read(local / name)
        blob = b"blob " + str(len(retained)).encode() + b"\0" + retained
        need(upstream == retained and digest(retained) == info["sha256"] and
             hashlib.sha1(blob).hexdigest() == info["blob"], "pstack source differs: " + name)
    return {"same_bytes": len(meta["skills"]) + len(meta["files"]), "expected_commit": meta["commit"]}


def check():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workcycle", type=Path, help="extracted workcycle folder containing cycle.py")
    cli.add_argument("--fleet", type=Path, help="extracted Fleet folder containing flow.py")
    cli.add_argument("--pstack", type=Path, help="local checkout of the specified upstream revision")
    cli.add_argument("--archives", type=Path, help="folder with all listed original archives")
    args = cli.parse_args()
    data = read(KIT / "sources.lock.json")
    need(digest(data) == LOCK, "unexpected source manifest")
    spec = parse(data)
    rows = spec["files"]
    need(len(rows) == 65, "incomplete manifest")
    result = {}
    for name in ("workcycle", "fleet"):
        result[name] = compare(KIT / "tools" / name, name, rows)
        if getattr(args, name):
            result[name + "_reference"] = compare(getattr(args, name), name, rows)
    if args.pstack:
        result["pstack_reference"] = pstack(args.pstack)
    if args.archives:
        for name, sha in spec["archives"].items():
            path = path_of(args.archives / name)
            need(path.is_file() and path.stat().st_nlink == 1, "expected a regular archive")
            with path.open("rb") as f:
                need(hashlib.file_digest(f, "sha256").hexdigest() == sha, "archive differs: " + name)
        result["archives"] = len(spec["archives"])
    return result


if __name__ == "__main__":
    try:
        sys.stdout.buffer.write(encode(check(), pretty=True) + b"\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit("refused: " + str(error)[:180])
