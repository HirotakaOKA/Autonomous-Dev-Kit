"""Minimal, trusted example. One UTF-8 request on stdin and one UTF-8 response on stdout."""
import json
import sys

q=json.load(sys.stdin.buffer)
assert q["format"]=="workcycle.request/1"
required={s.strip() for s in q["inputs"]["fields"].splitlines() if s.strip()}
listed={s.strip() for s in q["artifact"].splitlines() if s.strip()}
missing=sorted(required-listed)
answer={
    "format":"workcycle.result/1",
    "binding":q["binding"],
    "checks":[{"id":"required","ok":bool(required) and not missing,
               "detail":f"未記入 {len(missing)} 件。内容は独立して確認"}]
}
sys.stdout.buffer.write(json.dumps(answer,ensure_ascii=False).encode("utf8"))
