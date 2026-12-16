"""Optional, local, content-addressed transport for sealed Fleet work.

Only the trusted adjacent flow.py is run. Never run a script from a bundle.
The expected journal tip must be supplied independently of the transferred data.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unicodedata

FLOW = Path(__file__).resolve().parents[1] / "flow.py"
HEX = "[a-f0-9]{64}"
TAG = "[a-f0-9]{16}"
FORMAT = "fleet.bundle/1"


def require(condition, why):
    if not condition:
        raise ValueError(why)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def encode(obj):
    return json.dumps(obj, allow_nan=False, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def key(obj):
    return digest(encode(obj))


def match(pattern, value):
    require(type(value) is str and re.fullmatch(pattern, value), "invalid name or digest")
    return value


def plain(path, directory=False):
    st = path.lstat()
    require(not getattr(st, "st_file_attributes", 0) & 1024 and
            (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode) and st.st_nlink == 1),
            f"not a plain local entry: {path}")


def directory(raw, fresh=False):
    path = raw.absolute()
    for parent in reversed(path.parents):
        plain(parent, True)
    if fresh:
        require(not os.path.lexists(path), "destination already exists")
    else:
        plain(path, True)
    return path.resolve()


def relative(name):
    require(isinstance(name, str) and name == unicodedata.normalize("NFC", name)
            and not re.search(r'[\\:*?"<>|\x00-\x1f]', name), "unsafe relative path")
    for part in name.split("/"):
        require(part and not part.endswith((".", " ")) and part.casefold() not in (".git", ".hg", ".svn")
                and not re.fullmatch(r"(?i)(nul|prn|con|aux|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(\..*)?", part),
                "unsafe relative component")
    return name


def inside(root, name):
    path = root
    for element in relative(name).split("/"):
        plain(path, True)
        path /= element
    return path


def read(path, limit=256 << 20):
    plain(path)
    require(path.stat().st_size <= limit, "oversize input")
    return path.read_bytes()


def load(path, limit=32 << 20):
    raw = read(path, limit)
    value = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    require(raw == encode(value) + b"\n", "noncanonical record")
    return value


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)


def baseline(root):
    plain(root, True)
    table = {}
    for path in root.rglob("*"):
        name = relative(path.relative_to(root).as_posix())
        if path.is_dir():
            plain(path, True)
        else:
            table[name] = digest(read(path))
    return table


def layout(plan, journal, tip, base):
    """Only derive paths from the authenticated journal, never from an archive listing."""
    head = journal[0]
    chain = key(head)
    for event in journal[1:]:
        require(event["previous"] == chain, "broken journal")
        chain = key(event)
    require(chain == tip, "wrong or stale tip")
    require(head["tool"] == digest(read(FLOW)), "wrong core")
    require(head["plan"] == key(plan) and head["source"] == key(base) == plan["root"], "wrong plan or base")
    records, trees, scratch = {}, {"base": base}, []
    drafts, accepted, candidates, waiting = {}, {}, {}, set()

    def receipt(path):
        for name in ("report.json", "stdout.txt", "stderr.txt"):
            records[path + "/" + name] = None

    def overlay(files, change):
        for name, values in change.items():
            old, new = values
            require(files.get(relative(name)) == old and old != new, "inconsistent patch")
            files[name] = match(HEX, new)

    def assemble(parents):
        files = base.copy()
        for job, review in parents.items():
            decision, changes = accepted[job]
            require(decision == review, "wrong predecessor")
            overlay(files, changes)
        return files

    for e in journal[1:]:
        job, op, data = e["id"], e["verb"], e["data"]
        match("[A-Za-z][A-Za-z0-9_-]{0,47}", job)
        if op in ("dispatch", "retry"):
            require(job not in waiting and data["round"] in (1, 2, 3), "unfinished assignment")
            folder = match(f'work/{job}/r{data["round"]}-{TAG}', data["folder"])
            draft = assemble(data["predecessors"])
            require(key(draft) == data["input"], "wrong assignment inputs")
            drafts[job] = {"folder": folder, "tree": draft}
            waiting.add(job)
            records[folder + "/ticket.json"] = data["token"]
            scratch.append(folder + "/scratch")
        elif op == "seal":
            waiting.remove(job)
            draft = drafts[job]
            folder = draft["folder"]
            draft["change"] = data["change"]
            overlay(draft["tree"], data["change"])
            require(key(draft["tree"]) == data["sealed"], "wrong seal")
            for sub in ("/tree", "/frozen/tree"):
                trees[folder + sub] = draft["tree"]
            records[folder + "/frozen/request.json"] = data["request"]
        elif op == "collect":
            proof = match("test-" + TAG + "/receipt", data["proof"])
            path = drafts[job]["folder"] + "/" + proof
            receipt(path)
            if data["state"] == "review":
                records[path.rsplit("/", 1)[0] + "/form.json"] = None
        elif op == "review":
            review = match(r"decision-" + TAG + r"\.json", data["decision"])
            records[drafts[job]["folder"] + "/" + review] = data["review"]
            if data["state"] == "accepted":
                accepted[job] = (data["review"], drafts[job]["change"])
        elif op == "candidate":
            folder = match(f"candidates/{job}-{TAG}", data["folder"])
            candidates[job] = folder
            records[folder + "/request.json"] = data["token"]
            files = assemble(data["reviews"])
            require(key(files) == data["tree"], "wrong candidate")
            trees[folder + "/tree"] = files
        elif op == "retest":
            receipt(candidates[job] + "/" + match("test-" + TAG, data["proof"]))
        elif op == "restore":
            match(TAG, data["directory"])
            files = base if job == "baseline" else trees[candidates[job] + "/tree"]
            require(data["tree"] == key(files), "wrong recovery point")
        else:
            require(op in ("claim", "progress", "pause", "resume"), "unknown journal operation")
    require(not waiting, "finish or seal active assignments before transport")
    return records, trees, scratch


def check_records(root, paths):
    for path, signed in paths.items():
        if signed is not None or path.endswith("/form.json"):
            obj = load(inside(root, path))
            require(signed is None or key(obj) == signed, "record differs from journal")


def verify(root, tip):
    p = subprocess.run([sys.executable, "-IB", str(FLOW), "verify", str(root), "--expect", tip],
                       capture_output=True, timeout=300)
    require(p.returncode == 0, p.stderr.decode("utf8", errors="replace")[:500])
    proof = json.loads(p.stdout)
    require(proof["tip"] == tip and proof["verified"] is True and proof["applied"] is False,
            "unverified state")
    return proof


def transport(args, source, out, base):
    packing = args.verb == "pack"
    if packing:
        plan, journal = load(source / "plan.json"), load(source / "journal.json")
    else:
        require({p.name for p in source.iterdir()} == {"index.json", "objects"}, "unexpected bundle entry")
        plain(source / "objects", True)
        index = load(source / "index.json", 128 << 20)
        require(set(index) == {"format", "plan", "journal", "records"} and index["format"] == FORMAT,
                "unsupported bundle")
        plan, journal = index["plan"], index["journal"]
    files = baseline(base)
    known = {h: base / name for name, h in files.items()}
    paths, trees, scratch = layout(plan, journal, args.expect, files)
    if packing:
        # Validate parents before delegating to the core. Do not traverse scratch,
        # private notes, recovery copies, old caches, or unreferenced orphan files.
        records = {name: digest(read(inside(source, name), 32 << 20)) for name in sorted(paths)}
        for prefix in trees:
            plain(inside(source, prefix), True)
        check_records(source, paths)
        result = verify(source, args.expect)
    else:
        records = index["records"]
        require(type(records) is dict and set(records) == set(paths), "untrusted record set")
        for h in records.values():
            match(HEX, h)

    # Work copies, sealed copies and candidate copies reference the same bytes.
    content = {h: source / name for name, h in records.items()}
    for prefix, tree in trees.items():
        for name, h in tree.items():
            if h not in known:
                content.setdefault(h, source / prefix / name)
    needed = set(content) - set(known)
    store = (out if packing else source) / "objects"
    if packing:
        store.mkdir()
        for h in sorted(needed):
            raw = read(content[h])
            require(digest(raw) == h, "source changed during transfer")
            save(store / h, raw)
        index = dict(format=FORMAT, plan=plan, journal=journal, records=records)
        save(out / "index.json", encode(index) + b"\n")
        require(verify(source, args.expect) == result, "source no longer stable")
    else:
        require({p.name for p in store.iterdir()} == needed, "missing or extra objects")
        for h in needed:
            require(digest(read(store / h)) == h, "object hash mismatch")
            known[h] = store / h

        def materialize(name, h):
            data = read(known[h])
            require(digest(data) == h, "input changed during transfer")
            save(out / relative(name), data)

        save(out / "writer", b"0")
        save(out / "plan.json", encode(plan) + b"\n")
        save(out / "journal.json", encode(journal) + b"\n")
        for name in scratch:
            (out / relative(name)).mkdir(parents=True)
        for name, h in records.items():
            materialize(name, h)
        for prefix, tree in trees.items():
            for name, h in tree.items():
                materialize(prefix + "/" + name, h)
        check_records(out, paths)
        result = verify(out, args.expect)
    return dict(result, format=FORMAT, base=key(files), objects=len(needed), records=len(records),
                index=digest(read((out if packing else source) / "index.json", 128 << 20)))


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    subs = cli.add_subparsers(dest="verb", required=True)
    for verb in ("pack", "unpack"):
        sub = subs.add_parser(verb, allow_abbrev=False)
        sub.add_argument("source", type=Path)
        sub.add_argument("output", type=Path)
        sub.add_argument("--expect", required=True, help="known external journal tip")
        if verb == "unpack":
            sub.add_argument("--base", required=True, type=Path)
    a = cli.parse_args()
    match(HEX, a.expect)
    source, output = directory(a.source), directory(a.output, fresh=True)
    base = directory(a.base) if a.verb == "unpack" else source / "base"
    require(all(not output.is_relative_to(p) for p in (source, base)), "output inside input")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".transfer-") as staging:
        temp = Path(staging) / "ready"
        temp.mkdir()
        result = transport(a, source, temp, base)
        require(not os.path.lexists(output), "destination in use")
        temp.rename(output)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError,
            OverflowError, RecursionError, subprocess.SubprocessError) as exc:
        print("refused:", str(exc)[:500], file=sys.stderr)
        sys.exit(2)
