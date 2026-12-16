import hashlib
import json
from support import KIT, PY, Trial, load, write

SERVER = KIT / "tools/mcp.py"


def request(i, method, **params):
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if i is not None:
        msg["id"] = i
    return msg


HELLO = request(1, "initialize", protocolVersion="2025-11-25", capabilities={},
                clientInfo={"name": "offline-test", "version": "1"})
READY = request(None, "notifications/initialized")


def call(i, name, **kwargs):
    return request(i, "tools/call", name=name, arguments=kwargs)


def body(response):
    return response["result"]["content"][0]["text"]


class ReadOnly(Trial):
    def rpc(self, *messages, args=()):
        lines = (item if type(item) is bytes else json.dumps(item).encode() for item in messages)
        data = b"\n".join(lines) + b"\n"
        result = self.invoke(*PY, SERVER, *args, data=data)
        self.assertEqual(result.stderr, b"")
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_lifecycle_and_documents(self):
        a = self.rpc(request(0, "tools/list"), HELLO, request(2, "tools/list"), READY,
                     request(3, "ping"), request(4, "tools/list"), call(5, "catalog"),
                     call(6, "summary"), call(7, "lesson", id="url-only"))
        self.assertEqual(a[0]["error"]["code"], -32002)
        self.assertEqual(a[1]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(a[2]["error"]["code"], -32002)
        self.assertEqual(a[3]["result"], {})
        tools = a[4]["result"]["tools"]
        self.assertEqual({t["name"] for t in tools}, {"catalog", "lesson", "guide", "summary"})
        self.assertTrue(all(t["annotations"]["readOnlyHint"] and not t["annotations"]["openWorldHint"]
                            for t in tools))
        catalog = json.loads(body(a[5]))
        self.assertEqual(len(catalog["guides"]), 7)
        self.assertNotIn("url-only", catalog["lessons"])
        self.assertEqual(json.loads(body(a[6])), {"available": False})
        self.assertEqual(json.loads(body(a[7]))["superseded_by"], "draft-identity")
        docs = self.rpc(HELLO, READY, *(call(i, "guide", id=k)
                        for i, k in enumerate(catalog["guides"], start=10)))
        self.assertTrue(all(body(row).startswith("# ") for row in docs[1:]))
        for lesson in load(KIT / "knowledge/catalog.json"):
            self.assertTrue((KIT / lesson["evidence"]).is_file())
        self.assertFalse(list(self.tmp.iterdir()))

    def test_bad_requests_and_scope(self):
        secret = self.tmp / "do-not-read"
        secret.write_bytes(b"not in any guide")
        cases = [
            call(2, "guide", id="../outside"), call(3, "guide", id=str(secret)),
            call(4, "lesson", id="file:///untrusted"), call(5, "guide", id="start", path=str(secret)),
            call(6, "summary", file=str(secret)), call(7, "catalog", command="ignored"),
            call(8, "guide", id=[]), call(9, "lesson", id="unknown")]
        rows = self.rpc(HELLO, READY, *cases, call(10, "exec"), request(11, "resources/read", uri=str(secret)),
                        request(12, "tools/call", name=[]), request(13, "tools/list", cursor="bad"),
                        b'{"id":1,"id":2}', b"q" * 70000, call(14, "summary"))
        self.assertTrue(all(r["result"]["isError"] for r in rows[1:9]))
        self.assertEqual([r["error"]["code"] for r in rows[9:15]],
                         [-32602, -32601, -32602, -32602, -32700, -32600])
        self.assertFalse(rows[-1]["result"]["isError"])
        self.assertNotIn("not in any guide", json.dumps(rows))
        self.assertNotIn(str(secret), json.dumps(rows, ensure_ascii=False))
        self.assertEqual(secret.read_bytes(), b"not in any guide")

    def test_summary_requires_exact_independent_digest(self):
        receipt = self.session("demo")
        path = self.tmp / "summary.json"
        tag = self.guarded("export", receipt, "--out", path)["sha256"]
        opts = ["--summary", path, "--sha256", tag]
        result = self.rpc(HELLO, READY, call(2, "summary"), args=opts)
        doc = json.loads(body(result[-1]))
        self.assertEqual(doc, {"available": True, "frozen": True, **load(path)})
        self.assertEqual(doc["checkpoint"], receipt["checkpoint"])
        self.assertNotIn("weekly", json.dumps(doc))
        self.invoke(*PY, SERVER, "--summary", path, rc=2)
        self.invoke(*PY, SERVER, "--sha256", tag, rc=2)
        for extra in ({"path": "unexpected"}, {"mode": "unknown"}, {"events": True}, {"jobs": -1}):
            wrong = write(self.tmp / "wrong.json", {**load(path), **extra})
            self.invoke(*PY, SERVER, "--summary", wrong, "--sha256",
                        hashlib.sha256(wrong.read_bytes()).hexdigest(), rc=2)
        path.write_bytes(path.read_bytes() + b" ")
        self.invoke(*PY, SERVER, *opts, rc=2)

    def test_linked_summary_denied(self):
        receipt = self.session("demo")
        path = self.tmp / "summary.json"
        tag = self.guarded("export", receipt, "--out", path)["sha256"]
        linked = self.tmp / "link"
        try:
            linked.symlink_to(path)
        except OSError:
            self.skipTest("cannot symlink here")
        self.invoke(*PY, SERVER, "--summary", linked, "--sha256", tag, rc=2)
