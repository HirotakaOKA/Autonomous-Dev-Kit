"""Two-table dispatch balance. All documents are fictional. No file access or side effects."""
import csv, datetime, io, json, re, sys
q=json.load(sys.stdin.buffer)
def require(ok,why):
    if not ok:raise ValueError(why)
def table(text,header):
    rows=csv.reader(io.StringIO(text,newline=""),strict=True)
    require(next(rows,None)==header.split(),"header")
    keys=set()
    for i,row in enumerate(rows,2):
        require(len(row)==len(header.split()),"columns at "+str(i))
        key=row[0]
        require(re.fullmatch("[A-Z][0-9]{2,5}",key) and key not in keys,"duplicated or invalid key at "+str(i))
        keys.add(key)
        yield row
    require(keys,"empty input")
def qty(s):
    require(re.fullmatch("[1-9][0-9]{0,6}",s),"non-positive quantity")
    return int(s)
def date(s):
    d=datetime.date.fromisoformat(s)
    require(d.isoformat()==s,"date syntax")
    return d
def due():
    require(q["format"]=="workcycle.request/1" and q["adapter"]=="balance@1","contract")
    require(set(q["inputs"])=={"orders","dispatch"} and q["target"]["name"]=="未出庫表","scope")
    cutoff=date(q["target"]["revision"])
    balances={k:qty(n) for k,n in table(q["inputs"]["orders"],"order units")}
    for line,key,day,n in table(q["inputs"]["dispatch"],"id order date units"):
        require(key in balances,"unknown order")
        count=qty(n)
        if date(day)<=cutoff:
            balances[key]-=count
            require(balances[key]>=0,"over-dispatch")
    return balances
def pairs(rows):
    require(len(dict(rows))==len(rows),"duplicate output")
    return dict(rows)
a=b=False;info="unusable";msg="集計を保留"
try:
    want=due()
    a=True
    info="伝票 "+str(len(want))+" 件、確定明細のキーを全件照合"
    got=json.loads(q["artifact"],object_pairs_hook=pairs)
    require(type(got) is dict and set(got)=={"asof","units"} and got["asof"]==q["target"]["revision"],"cutoff")
    actual=got["units"]
    require(type(actual) is dict and set(actual)==set(want) and all(type(v) is int for v in actual.values()),"output keys/types")
    b=actual==want
    msg="締日時点で全伝票一致" if b else "未出庫数の相違 "+str([k for k,v in want.items() if actual[k]!=v][:10])
except (TypeError,KeyError,ValueError,csv.Error) as err:
    if a:msg="成果不整合 "+str(err)[:130]
    else:info="入力不整合 "+str(err)[:130]
print(json.dumps({"format":"workcycle.result/1","binding":q["binding"],"checks":[
    dict(id="population",ok=a,detail=info),dict(id="remaining",ok=b,detail=msg)]}))
