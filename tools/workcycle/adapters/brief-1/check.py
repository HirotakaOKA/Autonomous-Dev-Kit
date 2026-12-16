"""Check citation markers. Only an independent reader can check meaning."""
import json
import re
import sys

q=json.load(sys.stdin.buffer)
assert q["format"]=="workcycle.request/1"
lines=[s.rstrip() for s in q["artifact"].splitlines() if s.startswith("- ")]
sources={(k,m.group(1)) for k,text in q["inputs"].items() for s in text.splitlines()
         if (m:=re.match(r"^(\d+)\s",s))}
pattern=r"\[([A-Za-z][A-Za-z0-9_-]*):([0-9]+)\]"
refs=[re.findall(pattern,line) for line in lines]
form=len(lines)==3 and all(s[2:].strip() for s in lines)
flat=[pair for row in refs for pair in row]
ok=len(flat)>=2 and all(pair in sources for pair in flat)
note=f"既知の参照記号 {len(flat)} 件を照合。全行の充足と意味は目視で確認"
response={"format":"workcycle.result/1","binding":q["binding"],"checks":[
    {"id":"form","ok":form,"detail":f"{len(lines)} / 3"},
    {"id":"evidence","ok":ok,"detail":note}]}
print(json.dumps(response))
