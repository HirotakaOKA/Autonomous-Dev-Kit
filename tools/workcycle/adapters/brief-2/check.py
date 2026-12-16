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
bad=[i for i,(line,row) in enumerate(zip(lines,refs),1)
     if not re.search(pattern+r"$",line) or not all(pair in sources for pair in row)]
ok=not bad and bool(lines)
note=("不備のある箇条書き "+str(bad)[:2000] if not ok else "全行に照合可能な末尾記号あり。意味は独立レビューへ")
response={"format":"workcycle.result/1","binding":q["binding"],"checks":[
    {"id":"form","ok":form,"detail":f"{len(lines)} / 3"},
    {"id":"evidence","ok":ok,"detail":note}]}
print(json.dumps(response))
