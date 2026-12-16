"""Print a local config snippet. Never activate it or write settings."""
import argparse
import json
import os
from pathlib import Path
import shlex
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def render(mode):
    path = Path(sys.executable).absolute()
    if any(any(ord(char) < 32 or ord(char) == 127 for char in str(p)) for p in (path, ROOT)):
        raise ValueError("invalid character in local path")
    if mode == "mcp":
        example = (ROOT / "config/codex.example.toml").read_text("utf-8")
        mcp = "[mcp_servers.autodev]"
        text = mcp + example.split(mcp, 1)[1]
        text = text.replace('"python3"', json.dumps(str(path), ensure_ascii=False)).replace(
            '"/ABSOLUTE/PATH/TO/KIT/tools/mcp.py"', json.dumps(str(ROOT / "tools/mcp.py"), ensure_ascii=False))
        spec = tomllib.loads(text)["mcp_servers"]["autodev"]
        if spec["enabled"] is not False or spec["args"] != ["-IB", str(ROOT / "tools/mcp.py")]:
            raise ValueError("verify local example before use")
        return text.rstrip()
    if os.name != "posix":
        raise ValueError("hook command example needs a POSIX shell")
    doc = json.loads((ROOT / "config/hooks.example.json").read_bytes())
    doc["hooks"]["SessionStart"][0]["hooks"][0]["command"] = shlex.join(
        [str(path), "-IB", str(ROOT / "hooks/session_start.py")])
    return json.dumps(doc, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("mcp", "hook"))
    try:
        sys.stdout.buffer.write((render(parser.parse_args().mode) + "\n").encode("utf-8"))
    except (KeyError, ValueError, IndexError, OSError) as error:
        sys.exit("refused: " + str(error)[:120])
