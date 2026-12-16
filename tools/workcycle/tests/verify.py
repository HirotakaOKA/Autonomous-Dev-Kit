"""Acceptance harness. All decisions simulated. Each action is a fresh CLI process."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

KIT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(KIT))
from exercise import CLI, TRUST, practice

BASE=KIT/"examples"/"brief"
TABLE=KIT/"examples"/"table"
def write(p,d):
    p.write_bytes((d if isinstance(d,str) else json.dumps(d,ensure_ascii=False,indent=2)).encode("utf8"))
    return p

def read(p):
    return json.loads(p.read_bytes())

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def ensure(c,msg):
    if not c:raise AssertionError(msg)

def main(root):
    records=[]
    def log(name,c,**kw):
        records.append({"scenario":name,"observed":kw,"calls":list(c.calls)})
        c.calls.clear()
    note=write(root/"note.md","模擬の独立点検・演習用。証跡の不一致では採用しない。")
    sample=root/"sample"
    shutil.copytree(BASE,sample)
    def task(key,limit=2,adapter="brief@1",name=None,rev=None):
        d=read(BASE/"ticket.json")
        d.update(id=key,limit=limit,adapter=adapter)
        if name:d["target"]["name"]=name
        if rev:d["target"]["revision"]=rev
        return write(sample/(key+".json"),d)
    def run(c,t,artifact=BASE/"draft.md",rc=0):
        return c.act("run",t,"maker","--artifact",artifact,rc=rc)
    def review(c,t,v="accept",rc=0):
        return c.act("review",t,"audit","--verdict",v,"--note",note,rc=rc)
    # Exercise rehearsal and restart from a moved workspace.
    launch=practice(root/"one")
    records.append({"scenario":"B01/B04/B05 weekly","output":launch})
    other=CLI(root/"moved")
    shutil.copytree(root/"one",other.desk)
    receipt=launch["final"]["tip"]
    other("check","--expect",receipt)
    other("check","--expect","0"*64,rc=2)
    item=other("resume","weekly")
    other("export","weekly","--on",receipt,"--output",root/"copy")
    ensure((root/"copy").read_bytes()==(TABLE/"checked.json").read_bytes(),"export differs")
    other("export","weekly","--on",receipt,"--output",root/"copy",rc=2)
    other("init","duplicate","--workers","m","--reviewers","r","--owners","o",rc=2)
    log("B01 relocation and no overwrite",other,stage=item["stage"],sha=digest(root/"copy"))

    c=CLI(root/"desk")
    c("init","overlap","--workers","m","--reviewers","M","--owners","o",rc=2)
    c.init()
    c("register",KIT/"adapters"/"brief-1","--actor","maker","--trust",TRUST["brief-2"],rc=2)
    c.register("brief-1")
    c.register("brief-2")
    c("register",KIT/"adapters"/"brief-1","--actor","maker","--trust",TRUST["brief-1"],rc=2)
    malformed=read(task("illegal"))
    malformed["inputs"]["B"]="../note.md"
    c("lock",write(sample/"bad.json",malformed),"--actor","maker",rc=2)
    c("lock",task("maxLimit",limit=3),"--actor","maker",rc=2)
    c("lock",task("unknown",adapter="absent@1"),"--actor","maker",rc=2)
    log("B02/B05 registration and order rejection",c)
    old=c.lock(task("base"))
    # Fixed references survive in-place change of original sources.
    original=c("show","base","input:A")
    write(sample/"notice.txt","replaced after lock")
    ensure(c("show","base","input:A")==original,"input drift")
    shutil.copyfile(BASE/"notice.txt",sample/"notice.txt")
    c("lock",task("base",rev="rev3"),"--actor","maker",rc=2)
    c("review","base","--on",old["head"],"--actor","audit","--note",note,"--verdict","accept",rc=2)
    ok=run(c,old)
    oldbind=ok["subject"]["report"]["binding"]
    run(c,old,rc=2)
    c.act("review",ok,"maker","--note",note,"--verdict","accept",rc=2)
    c.act("approve",ok,"lead","--note",note,"--simulate",rc=2)
    c.act("integrate",ok,"lead",rc=2)
    returned=review(c,ok,"return")
    passed=run(c,returned)
    ensure(passed["subject"]["report"]["binding"]!=oldbind,"old evidence")
    review(c,ok,rc=2)
    pending=review(c,passed)
    c.act("integrate",pending,"lead",rc=2)
    c.act("approve",pending,"audit","--note",note,"--simulate",rc=2)
    c.act("approve",pending,"lead","--note",note,rc=2)
    c("export","base","--on",pending["head"],"--output",root/"impossible",rc=2)
    good=c.act("approve",pending,"lead","--note",note,"--simulate")
    c.act("integrate",pending,"lead",rc=2)
    merged=c.act("integrate",good,"lead")
    ensure(merged["stage"]=="rehearsed","wrong authority")
    log("B02/B04 stale evidence, manual gates, roles and positive rehearsal",c,first=oldbind,next=passed["subject"]["report"]["binding"])
    for id,target,rev in [("newTask",None,None),("newRev",None,"2026-12-r3"),("elsewhere","別の分室",None)]:
        t=c.lock(task(id,name=target,rev=rev))
        new=run(c,t)
        ensure(new["subject"]["report"]["binding"]!=oldbind,"cross-bound report")
        review(c,{**new,"head":ok["head"]},rc=2)
        c.act("integrate",{**new,"head":good["head"]},"lead",rc=2)
        # Simulate a copied success even after recomputing its outer event hash.
        home=root/("bad-"+id)
        shutil.copytree(c.desk,home)
        history=read(home/"history.json")
        e=history["events"][-1];e["data"]["report"]=ok["subject"]["report"]
        pre=e.pop("hash")
        e["hash"]=hashlib.sha256(json.dumps(e,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        write(home/"history.json",history)
        wrong=CLI(home);wrong("check",rc=2)
        ensure("wrong evidence binding" in wrong.calls[-1]["reason"],"did not validate inner binding")
        log("B02 injected PASS "+id,wrong,expected=new["subject"]["report"]["binding"],received=oldbind)
        review(c,new)
    log("B02 fresh runs and decisions",c)
    for bound in [0,1,2]:
        t=c.lock(task("bounded"+str(bound),limit=bound,adapter="brief@2"))
        for i in range(bound+1):
            t=run(c,t,rc=1)
            ensure(t["stage"]==("stopped" if i==bound else "rework"),"limit mismatch")
        run(c,t,rc=2)
    t=c.lock(task("stopNow"))
    stopped=c.act("stop",t,"maker","--note",note)
    run(c,stopped,rc=2)
    log("B04 budgets 0, 1, 2 and explicit stop",c)
    # Run two writers against the same observed state.
    t=c.lock(task("race"))
    args=c.command("run","race","--on",t["head"],"--actor","maker","--artifact",BASE/"draft.md")
    procs=[subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE) for _ in range(2)]
    errors=[p.communicate()[1].decode().strip() for p in procs]
    codes=sorted(p.returncode for p in procs)
    ensure(codes==[0,2] and c("resume","race")["attempt"]==1,"two winners")
    log("B02 concurrent update",c,codes=codes,diagnostics=errors)
    # Tamper with copied records and stored artifacts only.
    for kind in ("state","object","event","project"):
        dest=root/("edited-"+kind);shutil.copytree(c.desk,dest)
        f=dest/"history.json"
        obj=read(f)
        if kind=="object":write(dest/"objects"/ok["artifact"],"not the same bytes")
        if kind=="state":obj["state"]["tasks"]["base"]["stage"]="integrated";write(f,obj)
        if kind=="event":obj["events"][-1]["actor"]="shift";write(f,obj)
        if kind=="project":m=read(dest/"project.json");m["mode"]="live";write(dest/"project.json",m)
        wrong=CLI(dest);wrong("check",rc=2)
        log("B02 tamper "+kind,wrong)
    c("check")
    log("B02 undamaged control",c)

    # Broken response types are not success and consume an attempt.
    for i,reply in enumerate(['{}','{"format":"workcycle.result/1","binding":"wrong","checks":[]}',
                              '{"format":"workcycle.result/1","binding":q["binding"],"checks":[{"id":"form","ok":1,"detail":"x"},{"id":"evidence","ok":True,"detail":"x"}]}']):
        folder=root/("broken"+str(i));folder.mkdir()
        a=read(KIT/"adapters"/"brief-1"/"manifest.json");a["version"]=10+i
        write(folder/"manifest.json",a)
        write(folder/"check.py","import json,sys\nq=json.load(sys.stdin.buffer)\nprint(json.dumps("+reply+"))\n")
        info=c("inspect",folder)
        c("register",folder,"--trust",info["digest"],"--actor","maker")
        item=c.lock(task("malformed"+str(i),adapter=info["ref"]))
        bad=run(c,item,rc=1)
        reason=bad["subject"]["report"]["checks"][0]["detail"]
        ensure("adapter protocol" in reason and bad["attempt"]==1 and bad["stage"]=="rework","protocol failure")
        log("B05 malformed "+str(i),c,reason=reason)

    real=CLI(root/"hold")
    real.init("live")
    real.register("brief-1")
    t=review(real,run(real,real.lock(task("onlyNegative"))))
    real.act("approve",t,"lead","--note",note,"--simulate",rc=2)
    real.act("approve",t,"lead","--note",note,rc=2)
    real.act("integrate",t,"lead",rc=2)
    ensure(real("resume",t["id"])["stage"]=="approval","real authority")
    log("B04 live mode, fixture AI labels only, no approval",real)

    # Demonstrate a separate practice decision and rollback, restricted to future locks.
    k=CLI(root/"practice")
    k.init()
    k.register("brief-1")
    k.register("brief-2")
    first=k.lock(task("intake",adapter="brief@default"))
    seen=run(k,first)
    failure=review(k,seen,"return")
    prop=k("propose","lineRule","--on",failure["head"],"--actor","maker","--candidate","brief@2","--note",note,"--expected","invalid")
    k.act("decide",prop,"lead","--decision","adopt","--simulate","--note",note,rc=2)
    lines=["- 通常土曜。 [A:2]","- 特例。 [B:1]","- ポスト。 [B:2]"]
    examples=[
        {"kind":"unseen","expected":False,"why":"中間行に記号がない","text":"\n".join(lines).replace(" [B:1]","")},
        {"kind":"normal","expected":True,"why":"3行の末尾に出典","text":"\n".join(lines)},
        {"kind":"exception","expected":True,"why":"見出しに出典は不要","text":"# 12月\n"+"\n".join(lines)}
    ]
    k.act("compare",prop,"maker","--cases",write(root/"short.json",examples[:2]),rc=2)
    measure=k.act("compare",prop,"maker","--cases",write(root/"cases.json",examples))
    ensure(measure["improved"] and measure["gains"]==2,"comparison")
    adopt=k.act("decide",measure,"lead","--decision","adopt","--note",note,"--simulate")
    second=k.lock(task("afterAdoption",adapter="brief@default"))
    ensure(second["ref"]=="brief@2","default did not advance")
    run(k,second,rc=1)
    k.act("decide",adopt,"lead","--decision","withdraw","--note",note,"--simulate")
    third=k.lock(task("afterWithdrawal",adapter="brief@default"))
    ensure(third["ref"]=="brief@1" and k("resume","afterAdoption")["ref"]=="brief@2" and k("resume","intake")["ref"]=="brief@1","rollback affected active work")
    run(k,third)
    # A losing trial must not be selected by the machine even in exercise mode.
    decline=k("propose","loss","--on",failure["head"],"--actor","maker","--candidate","brief@2","--note",note,"--expected","invalid")
    losing=[*examples,{"kind":"normal","expected":True,"why":"意図的な基準不一致","text":"- 日時 [A:1]\n- 窓口 [B:1]\n- ここだけ無記号"}]
    weak=k.act("compare",decline,"maker","--cases",write(root/"loss.json",losing))
    ensure(not weak["improved"] and weak["harm"]==1,"degradation not seen")
    k.act("decide",weak,"lead","--decision","adopt","--note",note,"--simulate",rc=2)
    k.act("decide",weak,"lead","--decision","reject","--note",note,"--simulate")
    k("check")
    log("B06 rehearsal only, fixed controls, adoption, withdrawal and negative control",k,refs=[r["ref"] for r in (first,second,third)],harm=weak["harm"])
    return {"python":sys.version.split()[0],"platform":sys.platform,"core":digest(KIT/"cycle.py"),"outcomes":records}

if __name__=="__main__":
    if not __debug__:raise RuntimeError("run without -O")
    sys.stdout.reconfigure(encoding="utf8")
    with tempfile.TemporaryDirectory(prefix="workcycle-") as folder:
        print(json.dumps(main(Path(folder)),indent=2,ensure_ascii=False))
