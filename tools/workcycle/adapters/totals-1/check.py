"""Exact counts for a two-column CSV with a single non-negative integer metric."""
import csv
import io
import json
import math
import sys

q=json.load(sys.stdin.buffer)
assert q["format"]=="workcycle.request/1"
ok=exact=False
msg="列名、空欄、整数値、報告形式を確認"
try:
    rows=list(csv.reader(io.StringIO(q["inputs"]["rows"]),strict=True))
    values=[v.strip() for k,v in rows[1:]]
    table=[int(s) for s in values if s and s.isascii() and s.isdigit()]
    def fields(pairs):
        if len(dict(pairs))!=len(pairs): raise ValueError("duplicate field")
        return dict(pairs)
    r=json.loads(q["artifact"],object_pairs_hook=fields)
    count=len(table)
    missing=values.count("")
    if rows[0]==["区","利用者数"] and count+missing==len(values) and isinstance(r,dict) and set(r)=={"observed","missing","sum","mean"}:
        ok=(type(r["observed"])==type(r["missing"])==int and (r["observed"],r["missing"])==(count,missing))
        mean=r["mean"]
        match=(type(mean) in (int,float) and math.isclose(mean,sum(table)/count,rel_tol=0,abs_tol=1e-9)) if count else mean is None
        exact=type(r["sum"]) is int and r["sum"]==sum(table) and match
        msg=f"観測 {count}、欠測 {missing}、合計 {sum(table)}。全欠測時の平均は null"
except (ValueError,KeyError,OverflowError,csv.Error,IndexError):
    pass
print(json.dumps({"format":"workcycle.result/1","binding":q["binding"],"checks":[
    {"id":"population","ok":ok,"detail":msg},
    {"id":"aggregate","ok":exact,"detail":msg}]}))
