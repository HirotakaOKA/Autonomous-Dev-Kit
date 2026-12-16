#!/usr/bin/env python3
"""Finite read-only MCP server. UTF-8 JSON-RPC on stdio, one object per line."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from autodev.common import encode, parse
from autodev.reader import Library

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LIMIT = 64 * 1024


def error(ident, code, message):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


class Connection:
    def __init__(self, library):
        self.library = library
        self.state = "new"

    def process(self, q):
        if (type(q) is not dict or q.get("jsonrpc") != "2.0" or type(q.get("method")) is not str or
                ("id" in q and type(q["id"]) not in (int, str))):
            return error(None, -32600, "Invalid request")
        method, params = q["method"], q.get("params", {})
        if "id" not in q:
            if method == "notifications/initialized" and self.state == "negotiated" and type(params) is dict:
                self.state = "ready"
            return None
        ident = q["id"]

        def ok(result):
            return {"jsonrpc": "2.0", "id": ident, "result": result}

        bad_params = error(ident, -32602, "Invalid params")
        if type(params) is not dict or type(params.get("_meta", {})) is not dict:
            return bad_params
        params = {k: v for k, v in params.items() if k != "_meta"}
        if method == "ping":
            return ok({})
        if method == "initialize":
            version = params.get("protocolVersion")
            if (self.state != "new" or type(version) is not str or
                    type(params.get("capabilities")) is not dict or type(params.get("clientInfo")) is not dict):
                return bad_params
            self.state = "negotiated"
            return ok({"protocolVersion": version if version in PROTOCOLS else PROTOCOLS[0],
                       "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": "autonomous-dev-kit", "version": "1.0.0"}})
        if self.state != "ready":
            return error(ident, -32002, "Not initialized")
        if method == "tools/list":
            if params and params != {"cursor": None}:
                return bad_params
            return ok({"tools": self.library.list_tools()})
        if method == "tools/call":
            if (set(params) - {"name", "arguments"} or type(params.get("name")) is not str or
                    params.get("name") not in {v["name"] for v in self.library.list_tools()}):
                return bad_params
            try:
                output = self.library.call(params["name"], params.get("arguments", {}))
                body = output if type(output) is str else encode(output).decode("utf-8")
                return ok({"content": [{"type": "text", "text": body}], "isError": False})
            except (KeyError, TypeError, ValueError):
                return ok({"content": [{"type": "text", "text": "Argument outside the permitted set."}],
                           "isError": True})
        return error(ident, -32601, "Method not found")


def serve(connection):
    stream = sys.stdin.buffer
    while True:
        line = stream.readline(LIMIT + 1)
        if not line:
            break
        if len(line) > LIMIT:
            while line and not line.endswith(b"\n"):
                line = stream.readline(LIMIT + 1)
            answer = error(None, -32600, "Request too large")
        else:
            try:
                obj = parse(line.decode("utf-8"))
                answer = connection.process(obj)
                if answer is not None:
                    encode(answer)
            except (KeyError, UnicodeError, ValueError, TypeError, OverflowError, RecursionError):
                answer = error(None, -32700, "Parse error")
        if answer is not None:
            sys.stdout.buffer.write(encode(answer) + b"\n")
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    try:
        serve(Connection(Library(args.summary, args.sha256)))
    except (OSError, ValueError, KeyError, TypeError, RecursionError, AttributeError):
        print("refused: check the local guide catalog and summary digest", file=sys.stderr)
        sys.exit(2)
