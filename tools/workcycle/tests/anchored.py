"""Bound review probes and two-table acceptance. All decisions simulated. No inherited workspace."""
from pathlib import Path
import copy,json,hashlib,sys,shutil,tempfile
K=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(K))
from exercise import CLI
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def text(f,d):
    f.write_bytes((d if isinstance(d,str) else json.dumps(d,ensure_ascii=False,indent=2)).encode())
    return f
def at(s,line,src=None):return dict(line=line,quote=s,**({"input":src} if src else {}))
def require(ok): 
    if not ok:raise AssertionError("unexpected gate result")
def suite(root):
    home=K/"examples/scope"; w=CLI(root/"book")
    w.init();w.register("brief-2")
    t=w.lock(home/"ticket.json")
    draft=w.act("run",t,"maker","--artifact",home/"draft.md")
    require(draft["stage"]=="review")
    memo=w("form","passage")
    def fill(form):
        form["checks"]["form"]={"artifact":at("[A:1]",2),"sources":[at("東回廊",2,"A")],"reason":"3行、末尾の対応あり","ok":True}
        form["checks"]["evidence"]={"artifact":at("両回廊とも",3),"sources":[at("西回廊の営業時間は通常どおり",3,"B")],"reason":"西は閉鎖しない。西を通常どおりに訂正","ok":False}
        return form
    fill(memo)
    def assess(ticket,f,v,rc=2):
        return w.act("review",ticket,"audit","--verdict",v,"--note",text(root/"note.json",f),rc=rc)
    inputs=[]
    def refuse(t,n,f,v="accept"):
        before=w("check")["tip"]
        assess(t,f,v)
        msg=w.calls[-1]["reason"]
        require(before==w("check")["tip"])
        inputs.append([n,msg])
    refuse(draft,"OK alone","OK")
    refuse(draft,"verdict conflict",memo)
    refuse(draft,"empty form",w("form","passage"))
    for key in ["run","artifact","inputs","target","order"]:
        refuse(draft,key,{**memo,key:"0"*64},"return")
    for key,wrong in [("ok",1),("reason","  "),("artifact",at("回廊",7)),("artifact",at("異なる引用",3)),("sources",[]),("sources",[at("西回廊",2,"UNKNOWN")]),("sources",[at("西回廊",2,"B")]),("sources",[at("西回廊",True,"B")])]:
        f=copy.deepcopy(memo)
        f["checks"]["evidence"][key]=wrong
        refuse(draft,"field "+key,f,"return")
    refuse(draft,"missing criterion",{**memo,"checks":{"form":memo["checks"]["form"]}},"return")
    refuse(draft,"duplicate key",json.dumps(memo)[:-1]+',"format":"workcycle.findings/1"}',"return")
    # A structurally valid, semantically false note. Show the machine boundary using a separate copy.
    inert=CLI(root/"not-semantic")
    shutil.copytree(w.desk,inert.desk)
    forged=copy.deepcopy(memo)
    forged["checks"]["evidence"].update(ok=True,reason="両方とも閉鎖でよい（意図的な誤読）",sources=[at("東回廊",2,"B")])
    sem=inert.act("review",draft,"audit","--note",text(root/"wrong.json",forged),"--verdict","accept")
    require(sem["stage"]=="approval")
    back=assess(draft,memo,"return",0)
    require(back["stage"]=="rework")
    opts=w("resume","passage")
    require(opts["command"][3]=="@SELECT-ACTOR" and opts["actors"]==["maker","shift"])
    w.act("run",back,"@SELECT-ACTOR","--artifact",home/"draft.md",rc=2)
    changed=text(root/"new.md",(home/"draft.md").read_text(encoding="utf8").replace("両回廊とも","西は通常どおり、東のみ"))
    new=w.act("run",back,"shift","--artifact",changed)
    fresh=w("resume","passage")
    require("review" not in fresh and fresh["previous_review"]=={"event":back["head"],"run":draft["head"]})
    require(fresh["command"][3]=="audit")
    refuse(new,"first attempt note, current --on",memo,"return")
    oldvalid=w("form","passage")
    oldvalid["checks"]={"form":memo["checks"]["form"],"evidence":dict(ok=True,reason="例外は東に限定",artifact=at("西は通常どおり",3),sources=[at("西回廊の営業時間は通常どおり",3,"B"),at("東回廊",2,"B")])}
    w.act("integrate",new,"lead",rc=2)
    accepted=assess(new,oldvalid,"accept",0)
    require(accepted["stage"]=="approval")
    w.act("integrate",accepted,"lead",rc=2)
    signed=w.act("approve",accepted,"lead","--simulate","--note",text(root/"exercise.txt","演習での許可。実務使用不可。"))
    simulated=w.act("integrate",signed,"lead")
    require(simulated["stage"]=="rehearsed")
    w("check","--expect",simulated["head"])
    # A changed ticket with an actual new input and the same output gets a new receipt.
    shutil.copytree(home,root/"separate")
    alt=root/"separate"
    t=json.loads((alt/"ticket.json").read_bytes())
    t["id"]="different";t["target"]["revision"]="r9"
    text(alt/"hours.txt",(alt/"hours.txt").read_text(encoding="utf8")+"4　臨時台帳。\n")
    t=w.lock(text(alt/"ticket.json",t))
    mixed=w.act("run",t,"shift","--artifact",changed)
    refuse(mixed,"accepted review for different job",oldvalid)
    same=w("form","different");same["checks"]=oldvalid["checks"]
    refuse(mixed,"copied old inputs only",{**same,"inputs":oldvalid["inputs"]})
    require(assess(mixed,same,"accept",0)["stage"]=="approval")
    return {"resume":{"multiple":opts["command"],"current":fresh["command"],"previous_review":fresh["previous_review"]},"reject":inputs,"semanticCounterexample":{"intentional":True,"stage":sem["stage"],"reason":forged["checks"]["evidence"]},"final":simulated["stage"],"calls":w.calls}
def balance(root):
    before=sha(K/"cycle.py")
    base=K/"examples/balance"
    checker=K/"adapters/balance-1"
    c=CLI(root/"extension")
    c.init()
    digest="36f794ab365cb76182d87fba581e9a4d1057cdcf2ef8e018b2932d6e4ba35952"
    c("register",checker,"--trust",digest,"--actor","maker")
    raw=(base/"checked.json").read_text(encoding="utf8")
    cases=[
      ("late",(base/"initial.json").read_text(encoding="utf8"),None),
      ("missing",raw.replace(',"P02":0',''),None),
      ("wrong-day",raw.replace("03-14","03-15"),None),
      ("duplicate-source",raw,"D02,P01,2027-03-14,2"),
      ("orphan",raw,"D08,P09,2027-03-12,2"),
      ("negative",raw,"D09,P01,2027-03-15,-1"),
      ("duplicate-report",raw.replace('"P01":24','"P01":18,"P01":24'),None),
      ("control",raw,None)]
    observed=[]
    for name,s,extra in cases:
        folder=root/name
        shutil.copytree(base,folder)
        spec=json.loads((folder/"ticket.json").read_bytes());spec["id"]=name
        if extra:
            with (folder/"dispatch.csv").open("ab") as out:out.write((extra+"\n").encode())
        t=c.lock(text(folder/"ticket.json",spec))
        trial=c.act("run",t,"maker","--artifact",text(folder/"report.json",s),rc=int(name!="control"))
        observed.append(dict(name=name,stage=trial["stage"],checks=trial["subject"]["report"]["checks"]))
        if name=="late":
            require(c.act("run",trial,"shift","--artifact",folder/"checked.json")["stage"]=="review")
    require(sha(K/"cycle.py")==before)
    return {"external":digest,"coreBefore":before,"coreAfter":sha(K/"cycle.py"),"results":observed,"calls":c.calls}
if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf8")
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        print(json.dumps({"mode":"exercise","python":sys.version.split()[0],"platform":sys.platform,"anchored":suite(root),"balance":balance(root)},ensure_ascii=False,indent=2))
