"""Write a single assigned arithmetic result. The test can pair two such workers."""
import argparse
import json
import os
from pathlib import Path
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", choices=("left", "right", "join"))
    parser.add_argument("tree", type=Path, help="fresh tree from this job's dispatch")
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--signed", action="store_true", help="exercise a format return")
    flags.add_argument("--fault", action="store_true", help="exercise a calculation failure")
    parser.add_argument("--barrier", action="store_true", help="wait for the test on stdin")
    args = parser.parse_args()
    tree = args.tree.resolve(strict=True)
    if args.job == "join":
        value = sum(int((tree / "parts" / key / "n.txt").read_bytes()) for key in ("left", "right"))
        target = tree / "total.txt"
    else:
        values = json.loads((tree / "Numbers.json").read_bytes())
        value = sum(values[args.job])
        target = tree / "parts" / args.job / "n.txt"
    if args.fault:
        value += 1
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.resolve().parent != target.parent:
        raise ValueError("linked destination")
    encoded = format(value, "+d" if args.signed else "d").encode("ascii")
    with target.open("xb") as out:
        start = time.monotonic_ns()
        out.write(encoded)
        out.flush()
        if args.barrier:
            print(json.dumps({"job": args.job, "pid": os.getpid(), "started": start}), flush=True)
            if sys.stdin.readline() != "finish\n":
                raise ValueError("barrier interrupted")
        out.write(b"\n")
        out.flush()
        end = time.monotonic_ns()
    print(json.dumps({"job": args.job, "pid": os.getpid(), "started": start, "finished": end}))


if __name__ == "__main__":
    main()
