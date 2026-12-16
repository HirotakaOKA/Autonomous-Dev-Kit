#!/usr/bin/env python3
"""Workcycle 1. Local append-only decisions with content-addressed inputs. Standard library only."""
import argparse
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid

VERSION = "2.0.1"
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
SHA = re.compile(r"[0-9a-f]{64}")
LIMIT = 8 * 1024 * 1024

class Invalid(Exception):
    pass

def need(cond, why):
    if not cond:
        raise Invalid(why)

def shape(d, keys, what="object"):
    need(type(d) is dict and set(d) == set(keys.split()), "invalid " + what)

def label(s):
    need(type(s) is str and ID.fullmatch(s), "invalid identifier")
    return s

def sentence(s, limit=2400):
    need(type(s) is str and 0 < len(s.strip()) <= limit and "\0" not in s, "invalid text")
    return s

def unique(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), "duplicate JSON field")
    return obj

def decode(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=lambda s: need(False, "invalid number"))

def pack(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf8')

def ident(obj):
    return hashlib.sha256(pack(obj)).hexdigest()

def data(path, limit=LIMIT):
    need(not path.is_symlink() and path.is_file(), "regular file required: " + path.name)
    need(path.stat().st_size <= limit, "file exceeds limit")
    s = path.read_bytes().decode("utf8")
    need("\0" not in s, "UTF-8 text only")
    return s

def local(base, name):
    need(type(name) is str and name and not any(c in name for c in ":\\\0"), "bad relative path")
    parts = name.split("/")
    need(all(p not in ("", ".", "..") for p in parts), "bad relative path")
    p = base
    for part in parts:
        p = p / part
        need(not p.is_symlink(), "linked input")
    return p

def atomic(p, raw):
    fd, temp = tempfile.mkstemp(prefix=".pending-", dir=p.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, p)
        if os.name == "posix":
            d = os.open(p.parent, os.O_RDONLY)
            try:
                os.fsync(d)
            finally:
                os.close(d)
    finally:
        Path(temp).unlink(missing_ok=True)

@contextlib.contextmanager
def exclusive(base):
    # Advisory OS locks are released by the OS even if the writer dies.
    p = local(base, "writer.lock")
    with p.open("a+b") as f:
        f.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield

def engine():
    return {"version":VERSION,"sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}

def validate_project(m):
    shape(m, "format project workspace mode workers reviewers owners engine", "project")
    need(m["engine"]==engine(),"use the exact saved CLI version and bytes")
    need(m["format"] == "workcycle.project/1" and m["mode"] in ("live","exercise"), "project version/mode")
    label(m["project"])
    need(re.fullmatch(r"[0-9a-f]{32}", m["workspace"]), "invalid workspace")
    names = []
    for k in ("workers","reviewers","owners"):
        need(type(m[k]) is list and m[k], "empty roles")
        names.extend(label(a).casefold() for a in m[k])
    need(len(names) == len(set(names)), "roles must be disjoint")

def specification(d):
    shape(d, "format name version checks description", "adapter manifest")
    need(d["format"] == "workcycle.adapter/1", "adapter protocol")
    label(d["name"]); sentence(d["description"])
    need(type(d["version"]) is int and 0 < d["version"] < 100000, "version must be a positive integer")
    checks = d["checks"]
    need(type(checks) is list and 0 < len(checks) <= 64, "invalid check list")
    need(len({label(k) for k in checks}) == len(checks), "duplicate check")
    return d["name"] + "@" + str(d["version"])

def inspect_adapter(folder):
    d = decode(data(local(folder,"manifest.json"), 65536))
    program = data(local(folder,"check.py"), 262144)
    need(program.strip(), "empty adapter")
    compile(program, "check.py", "exec")
    sig = hashlib.sha256(program.encode()).hexdigest()
    return {"ref":specification(d), "manifest":d, "code":sig,
            "digest":ident([d,sig])}, program

def ticket(d, registry):
    extra = " review" if type(d) is dict and "review" in d else ""
    shape(d, "id title target adapter limit inputs criteria"+extra, "work order")
    if extra:need(d["review"]=="anchored/1","unknown review protocol")
    label(d["id"]); sentence(d["title"])
    shape(d["target"], "name revision", "target")
    for s in d["target"].values():
        sentence(s,240)
    need(type(d["limit"]) is int and 0 <= d["limit"] <= 2, "limit must be 0..2")
    need(d["adapter"] in registry, "unregistered adapter version")
    c = d["criteria"]
    need(type(c) is dict and set(c)==set(registry[d["adapter"]]["manifest"]["checks"]), "checks differ from fixed criteria")
    for text in c.values():
        sentence(text)
    inp = d["inputs"]
    need(type(inp) is dict and 0 < len(inp) <= 32, "one to 32 inputs")
    for k in inp:
        label(k)

def validate_report(report, binding, codes):
    shape(report, "format binding checks", "adapter result")
    need(report["format"] == "workcycle.result/1", "result version")
    need(report["binding"] == binding, "wrong evidence binding")
    rows = report["checks"]
    need(type(rows) is list and len(rows)==len(codes), "incomplete result")
    for r in rows:
        shape(r, "id ok detail", "check result")
        need(type(r["ok"]) is bool, "expected a boolean")
        sentence(r["detail"])
    need(sorted(r["id"] for r in rows)==sorted(codes), "unexpected check ids")
    return all(r["ok"] for r in rows)

def empty():
    return {"registry":{}, "defaults":{}, "tasks":{}, "studies":{}}

def init(args):
    d = {"format":"workcycle.project/1","project":label(args.project),"mode":args.mode,
         "engine":engine(),"workspace":uuid.uuid4().hex,**{k:getattr(args,k).split(",") for k in ("workers","reviewers","owners")}}
    validate_project(d)
    base = args.root
    need(not base.is_symlink() and (not base.exists() or base.is_dir() and not any(base.iterdir())), "use an empty directory")
    base.mkdir(parents=True,exist_ok=True)
    (base/"objects").mkdir()
    (base/"writer.lock").write_bytes(b"\0")
    atomic(base/"project.json",pack(d)+b"\n")
    atomic(base/"history.json",pack({"format":"workcycle.history/1","genesis":ident(d),"events":[],"state":empty()})+b"\n")
    return d

class Book:
    def __init__(self, root):
        self.root=root
        need(root.is_dir() and not root.is_symlink(), "unknown project directory")
        self.project=decode(data(local(root,"project.json"), 65536))
        validate_project(self.project)
        self.base=ident(self.project)
        self.objects=local(root,"objects")
        need(self.objects.is_dir(), "missing object store")
        need(local(root,'writer.lock').is_file(),'missing lock file')
        self.path=local(root,"history.json")
        h=decode(data(self.path,64*LIMIT))
        shape(h,"format genesis events state","history")
        need(h["format"]=="workcycle.history/1" and h["genesis"]==self.base,"manifest changed")
        self.state=empty()
        self.log=[]
        self.by_hash={}
        self.cache={}
        self.pending={}
        need(type(h["events"]) is list,"history format")
        for event in h["events"]:
            self.append(event)
        need(pack(self.state)==pack(h["state"]),"history and snapshot disagree")

    def text(self, sha):
        need(type(sha) is str and SHA.fullmatch(sha), "invalid object reference")
        if sha in self.pending:
            return self.pending[sha]
        if sha not in self.cache:
            s=data(self.objects/sha)
            need(hashlib.sha256(s.encode()).hexdigest()==sha,"modified object "+sha[:12])
            self.cache[sha]=s
        return self.cache[sha]

    def put(self, text):
        need(type(text) is str and "\0" not in text and len(text.encode())<=LIMIT, "text exceeds limit")
        h=hashlib.sha256(text.encode()).hexdigest()
        if (self.objects/h).exists():
            need(self.text(h)==text, "object collision")
        else:
            self.pending[h]=text
        return h

    def event(self, kind, key, actor, previous, body):
        stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")
        x={"seq":len(self.log)+1,"previous":self.tip(),"kind":kind,"key":key,"actor":actor,
           "at":stamp,"on":previous,"data":body}
        x["hash"]=ident(x)
        self.append(x)
        for k,s in self.pending.items():
            atomic(self.objects/k,s.encode())
        raw=pack({"format":"workcycle.history/1","genesis":self.base,"events":self.log,"state":self.state})
        need(len(raw)<64*LIMIT,"archive workspace and start another")
        atomic(self.path,raw+b"\n")
        return self.summary(key) if kind!='register' else {"registered":body["ref"],"binding":x["hash"]}

    def tip(self):
        return self.log[-1]["hash"] if self.log else self.base

    def role(self, actor, group):
        need(actor in self.project[group],"actor is not in "+group)

    def adapter(self, ref):
        need(ref in self.state["registry"], "unknown adapter")
        return self.state["registry"][ref]

    def current(self,key,on,stages):
        entry=self.item(key)
        need(entry["head"]==on,"stale event or wrong target")
        need(entry["stage"] in stages,"cannot proceed from "+entry["stage"])
        return entry

    def item(self,key):
        raw=self.state["tasks"].get(key) or self.state["studies"].get(key)
        need(raw, "unknown id")
        return raw

    def task(self,key):
        need(key in self.state["tasks"],"work order required")
        return self.state["tasks"][key]

    def order(self,t):
        return self.by_hash[t["order"]]["data"]["ticket"]

    def append(self,e):
        shape(e,"seq previous kind key actor at on data hash","event")
        h=e["hash"]
        need(type(e["seq"]) is int and e["seq"]==len(self.log)+1 and e["previous"]==self.tip(),"broken sequence")
        need(ident({k:v for k,v in e.items() if k!="hash"})==h, "event digest mismatch")
        datetime.datetime.fromisoformat(e["at"])
        op=e["kind"];actor=label(e["actor"]);k=e["key"];d=e["data"];on=e["on"]
        if op=="register":
            self.role(actor,"workers")
            shape(d,"ref manifest code digest","adapter registration")
            ref=specification(d["manifest"])
            need(on is None and ref==k==d["ref"] and ref not in self.state["registry"],"adapter version already registered or differs")
            need(ident([d["manifest"],d["code"]])==d["digest"] and self.text(d["code"]).strip(),"adapter digest")
            self.state["registry"][ref]=d
            self.state["defaults"].setdefault(d["manifest"]["name"],ref)
        elif op=="lock":
            self.role(actor,"workers")
            shape(d,"ticket pinned","locked order")
            t=d["ticket"];ticket(t,self.state["registry"])
            need(on is None and t["id"]==k and k not in self.state["tasks"] and k not in self.state["studies"],"duplicate work id")
            need(d["pinned"]==self.adapter(t["adapter"])["digest"],"different adapter")
            for blob in t["inputs"].values():
                self.text(blob)
            self.state["tasks"][k]={"order":h,"stage":"ready","attempt":0,"head":h,"ref":t["adapter"],"workers":[actor]}
        elif op in ("propose","compare","decide"):
            self.study(e)
        else:
            self.change(e)
        self.log.append(e)
        self.by_hash[h]=e

    def decision(self,e):
        self.role(e["actor"],"owners")
        m=e["data"]
        expected="exercise" if self.project["mode"]=="exercise" else "operator-confirmed"
        need(m["authority"]==expected,"wrong authority")
        need(self.text(m["note"]).strip(),"decision needs a record")

    def rework(self,t):
        t["stage"]="rework" if t["attempt"]<=self.order(t)["limit"] else "stopped"

    def form(self, t):
        spec=self.order(t)
        need(spec.get("review")=="anchored/1","ticket uses free-text review")
        need(t["stage"]=="review","only a current successful trial can be reviewed")
        return {"format":"workcycle.findings/1","order":t["order"],"run":t["latest"],
                "inputs":spec["inputs"],"artifact":t["artifact"],"target":spec["target"],
                "checks":{k:{"ok":None,"reason":"","artifact":{"line":0,"quote":""},
                         "sources":[{"input":"","line":0,"quote":""}]} for k in spec["criteria"]}}

    def findings(self,t,verdict,raw):
        form=self.form(t)
        note=decode(raw)
        need(type(note) is dict and set(form)==set(note),"use form ID for a bound review")
        for field in form:
            if field!="checks":need(note[field]==form[field],"review differs: "+field)
        checks=note["checks"]
        need(type(checks) is dict and set(checks)==set(form["checks"]),"one finding per criterion")
        texts={}
        def quote(ref,sha,allow_missing=False):
            i,q=ref["line"],ref["quote"]
            need(type(i) is int,"line must be a one-based integer")
            if allow_missing and i==0 and q=="":return
            sentence(q,1200)
            if sha not in texts:texts[sha]=self.text(sha).splitlines()
            lines=texts[sha]
            need(1<=i<=len(lines) and q in lines[i-1],"quote and physical line differ")
        passed=True
        for row in checks.values():
            shape(row,"ok reason artifact sources","finding")
            need(type(row["ok"]) is bool,"supply a boolean finding")
            sentence(row["reason"])
            passed = passed and row["ok"]
            refs=row["sources"]
            need(type(refs) is list and 1<=len(refs)<=32,"each finding needs source references")
            for ref in refs:
                shape(ref,"input line quote","source reference")
                name=ref["input"]
                need(type(name) is str and name in form["inputs"],"unknown input")
                quote(ref,form["inputs"][name])
            mark=row["artifact"]
            shape(mark,"line quote","artifact reference")
            quote(mark,t["artifact"],not row["ok"])
        need((verdict=="accept")==passed,"verdict must agree with all findings")

    def change(self,e):
        op,k,actor,h,d,on=(e[n]for n in ("kind","key","actor","hash","data","on"))
        t=self.task(k); spec=self.order(t)
        if op=="run":
            self.role(actor,"workers")
            self.current(k,on,["ready","rework"])
            shape(d,"artifact elapsed_ms report","execution")
            self.text(d["artifact"])
            binding=self.binding(t,actor,on,d["artifact"])
            ok=self.validate_trial(d,binding,t["ref"])
            t.update(attempt=t["attempt"]+1,latest=h,artifact=d["artifact"])
            if actor not in t["workers"]:t["workers"].append(actor)
            if ok:t["stage"]="review"
            else:self.rework(t)
        elif op=="review":
            self.role(actor,"reviewers")
            self.current(k,on,["review"])
            shape(d,"verdict note","review")
            need(actor not in t["workers"] and t["latest"]==on,"review must be separate")
            need(d["verdict"] in ("accept","return") and self.text(d["note"]).strip(),"review needs findings")
            if spec.get("review")=="anchored/1":
                self.findings(t,d["verdict"],self.text(d["note"]))
            t.update(review=h)
            if d["verdict"]=="return":self.rework(t)
            else:t["stage"]="approval"
        elif op=="stop":
            need(actor in self.project["workers"]+self.project["owners"]+self.project["reviewers"],"unknown actor")
            self.current(k,on,["ready","rework","review","approval","approved"])
            shape(d,"note","stop")
            need(self.text(d["note"]).strip(),"reason required")
            t["stage"]="stopped"
        elif op=="approve":
            self.current(k,on,["approval"])
            shape(d,"authority note","approval")
            self.decision(e);t.update(approval=h,stage="approved")
        elif op=="integrate":
            self.role(actor,"owners")
            self.current(k,on,["approved"])
            shape(d,"target artifact evidence","integration")
            need(t["approval"]==on and d=={"target":spec["target"],"artifact":t["artifact"],"evidence":t["latest"]},"integration target differs")
            t["stage"]="rehearsed" if self.project["mode"]=="exercise" else "integrated"
        else:
            raise Invalid("unknown transition")
        t["head"]=h

    def binding(self,t,actor,on,artifact):
        return ident([self.base,t["order"],t["attempt"]+1,actor,on,artifact,self.adapter(t["ref"])["digest"]])

    def validate_trial(self,d,bind,ref):
        need(type(d["elapsed_ms"]) is int and d["elapsed_ms"]>=0,"invalid elapsed time")
        return validate_report(d["report"],bind,self.adapter(ref)["manifest"]["checks"])

    def case_binding(self,head,actor,case,ref,artifact):
        return ident([self.base,head,actor,case,self.adapter(ref)["digest"],artifact])

    def study(self,e):
        op,k,actor,h,d,on=(e[n]for n in ("kind","key","actor","hash","data","on"))
        if op=="propose":
            self.role(actor,"workers")
            shape(d,"note candidate expected","proposal")
            need(type(d["expected"]) is bool and self.text(d["note"]).strip(),"proposal must state a reason")
            need(on in self.by_hash and label(k) not in self.state["tasks"] and k not in self.state["studies"],"unknown cause or duplicate id")
            origin=self.by_hash[on]
            if origin["kind"]=="review":
                need(origin["data"]["verdict"]=="return","review was not a failure")
                run=self.by_hash[origin["on"]]
            else:
                need(origin["kind"]=="run" and not all(x["ok"] for x in origin["data"]["report"]["checks"]),"not a failure")
                run=origin
            t=self.task(run["key"])
            before=t["ref"];after=d["candidate"]
            m,n=(self.adapter(v)["manifest"] for v in (before,after))
            need(before!=after and m["name"]==n["name"] and m["checks"]==n["checks"],"candidate must use the same criteria")
            self.state["studies"][k]={"head":h,"cause":on,"task":run["key"],"artifact":run["data"]["artifact"],
                "proposal":h,"before":before,"after":after,"stage":"candidate","expected":d["expected"]}
            return
        need(k in self.state["studies"],"unknown proposal")
        s=self.state["studies"][k]
        before,after=s["before"],s["after"]
        if op=="compare":
            self.role(actor,"workers")
            self.current(k,on,["candidate"])
            shape(d,"cases","study")
            rows=d["cases"]
            need(type(rows) is list and 4<=len(rows)<=64,"4 to 64 cases required")
            need({r["kind"] for r in rows}=={"origin","unseen","normal","exception"},"four case classes required")
            obs=[];seen=set()
            for i,r in enumerate(rows):
                shape(r,"kind expected why artifact old new","case")
                item=r["artifact"]
                need(item not in seen and self.text(item).strip(),"duplicate or empty case")
                seen.add(item)
                sentence(r["why"])
                need(type(r["expected"]) is bool,"expected must be boolean")
                if i==0:
                    need(r["kind"]=="origin" and item==s["artifact"] and r["expected"]==s["expected"],"source differs")
                else:
                    need(r["kind"]!="origin" and (r["kind"] not in ("normal","exception") or r["expected"]),"wrong case type")
                correct=[]
                for col,ref in (("old",before),("new",after)):
                    v=r[col];shape(v,"elapsed_ms report","comparison result")
                    actual=self.validate_trial(v,self.case_binding(on,actor,i,ref,item),ref)
                    correct.append(actual==r["expected"])
                obs.append(correct)
            gains=sum(not a and b for a,b in obs)
            harm=sum(a and not b for a,b in obs)
            improves=(not obs[0][0] and obs[0][1] and all(b for a,b in obs)
                and any(r["kind"]=="unseen" and not a and b for r,(a,b) in zip(rows,obs)))
            s.update(comparison=h,stage="measured",improved=improves,gains=gains,harm=harm)
        else:
            self.current(k,on,["measured","adopted"])
            shape(d,"authority note decision","knowledge decision")
            self.decision(e)
            action=d["decision"]
            name=self.adapter(before)["manifest"]["name"]
            current=self.state["defaults"][name]
            if action=="adopt":
                need(s["stage"]=="measured" and s["improved"] and current==before,"no evidence for adoption or baseline moved")
                self.state["defaults"][name]=after
                s["stage"]="adopted"
            elif action=="withdraw":
                need(s["stage"]=="adopted" and current==after,"not the current adopted adapter")
                self.state["defaults"][name]=before
                s["stage"]="withdrawn"
            else:
                need(action=="reject" and s["stage"]=="measured","bad decision")
                s["stage"]="rejected"
        s["head"]=h

    def invoke(self, t, ref, bind, artifact):
        # This process boundary is for the protocol. Never trust an unreviewed adapter.
        spec=self.order(t)
        a=self.adapter(ref)
        request={"format":"workcycle.request/1","binding":bind,"adapter":ref,"target":spec["target"],
                 "criteria":spec["criteria"],"inputs":{k:self.text(v) for k,v in spec["inputs"].items()},
                 "artifact":self.text(artifact)}
        env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR") if k in os.environ}
        start=time.monotonic()
        with tempfile.TemporaryDirectory(prefix="cycle-") as tmp:
            script=Path(tmp)/"check.py"
            script.write_bytes(self.text(a["code"]).encode())
            try:
                proc=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(script)],input=pack(request),cwd=tmp,env=env,
                                    capture_output=True,timeout=15)
                need(proc.returncode==0 and len(proc.stdout)<131072,"checker did not return a bounded response")
                out=decode(proc.stdout.decode("utf8"))
                validate_report(out,bind,a["manifest"]["checks"])
            except (subprocess.TimeoutExpired,ValueError,Invalid,TypeError,KeyError,AttributeError) as err:
                reason=str(err) if isinstance(err,Invalid) else type(err).__name__
                raise Invalid("adapter protocol: "+reason) from None
        return {"elapsed_ms":round((time.monotonic()-start)*1000),"report":out}

    def operate(self,a):
        cmd=a.cmd;actor=a.actor;key=getattr(a,"id",None);on=getattr(a,"on",None)
        if cmd=="register":
            obj,code=inspect_adapter(a.folder)
            need(a.trust==obj["digest"],"review this exact adapter before registration")
            self.put(code)
            return self.event(cmd,obj["ref"],actor,None,obj)
        if cmd=="lock":
            obj=decode(data(a.ticket))
            ticket_object=obj.get("inputs")
            need(type(ticket_object) is dict,"missing input names")
            ref=obj.get("adapter")
            if isinstance(ref,str) and ref.endswith("@default"):
                name=ref[:-8];need(name in self.state["defaults"],"no default version")
                obj["adapter"]=self.state["defaults"][name]
            ticket(obj,self.state["registry"])
            obj["inputs"]={k:self.put(data(local(a.ticket.parent,v))) for k,v in ticket_object.items()}
            return self.event(cmd,obj["id"],actor,None,{"ticket":obj,"pinned":self.adapter(obj["adapter"])["digest"]})
        if cmd=="run":
            self.role(actor,"workers")
            t=self.current(key,on,["ready","rework"])
            self.task(key)
            artifact=self.put(data(a.artifact))
            bind=self.binding(t,actor,on,artifact)
            try: d=self.invoke(t,t["ref"],bind,artifact)
            except Invalid as err:
                # A checker failure consumes a try and can never give permission.
                d={"elapsed_ms":0,"report":{"format":"workcycle.result/1","binding":bind,
                   "checks":[{"id":c,"ok":False,"detail":str(err)} for c in self.order(t)["criteria"]]}}
            d["artifact"]=artifact
        elif cmd in ("stop","review","propose","approve","decide"):
            d={"note":self.put(sentence(data(a.note),65536))}
            if cmd=="review":d["verdict"]=a.verdict
            if cmd=="propose":d.update(candidate=a.candidate,expected=a.expected=="valid")
            if cmd in ("approve","decide"):
                self.role(actor,"owners")
                states=["approval"] if cmd=="approve" else ["measured","adopted"]
                s=self.current(key,on,states)
                if cmd=="decide":d["decision"]=a.decision
                if self.project["mode"]=="exercise":
                    need(a.simulate,"exercise requires --simulate")
                    d["authority"]="exercise"
                else:
                    need(not a.simulate and sys.stdin.isatty(),"live decisions require an owner at a terminal")
                    verb=getattr(a,"decision","approve")
                    token=verb.upper()+" "+key+" "+on
                    print(json.dumps(self.summary(key),ensure_ascii=False),file=sys.stderr)
                    print("Read the underlying record and evidence first. Type exactly: "+token,file=sys.stderr)
                    need(input()==token,"no confirmation")
                    d["authority"]="operator-confirmed"
        elif cmd=="compare":
            self.role(actor,"workers")
            s=self.current(key,on,["candidate"])
            extra=decode(data(a.cases))
            need(type(extra) is list and 3<=len(extra)<=63,"expected 3 to 63 controls")
            first={"kind":"origin","expected":s["expected"],"why":"recorded failure","text":self.text(s["artifact"])}
            d={"cases":[]}
            for i,row in enumerate([first]+extra):
                shape(row,"kind expected why text","sample")
                artifact=self.put(row["text"])
                rec={k:row[k] for k in ("kind","expected","why")};rec["artifact"]=artifact
                for col,ref in (("old",s["before"]),("new",s["after"])):
                    bind=self.case_binding(on,actor,i,ref,artifact)
                    rec[col]=self.invoke(self.task(s["task"]),ref,bind,artifact)
                d["cases"].append(rec)
        elif cmd=="integrate":
            t=self.current(key,on,["approved"])
            d={"target":self.order(t)["target"],"artifact":t["artifact"],"evidence":t["latest"]}
        else: raise Invalid("unknown command")
        return self.event(cmd,key,actor,on,d)

    def summary(self,key):
        t=self.item(key)
        target=self.order(t if key in self.state["tasks"] else self.task(t["task"]))
        tasks={"ready":"run","rework":"run","review":"review","approval":"approve","approved":"integrate",
               "candidate":"compare","measured":"decide","adopted":"decide"}
        nextcmd=tasks.get(t["stage"])
        t=t.copy()
        if "review" in t and self.by_hash[t["review"]]["on"]!=t.get("latest"):
            prior=t.pop("review")
            t["previous_review"]={"event":prior,"run":self.by_hash[prior]["on"]}
        return {"id":key,"mode":self.project["mode"],"project":self.project["project"],"target":target["target"],
           "criteria":target["criteria"],**t,"next":nextcmd,
           "subject":self.by_hash[t["head"]]["data"] if t["stage"] in ("review","rework","stopped","approval") else None}

    def status(self):
        return {"engine":self.project["engine"],"workspace":self.project['workspace'],"format":self.project["format"],"mode":self.project["mode"],"project":self.project["project"],
                "events":len(self.log),"tip":self.tip(),"defaults":self.state["defaults"],
                "records":[{"id":k,"stage":s["stage"],"head":s["head"]} for col in ("tasks","studies") for k,s in self.state[col].items()]}

    def read(self,a):
        if a.cmd=="status": return self.status()
        if a.cmd=="form":return self.form(self.task(a.id))
        if a.cmd=="check":
            need(a.expect is None or a.expect==self.tip(),"history differs from the independent receipt")
            return {"consistent":True,"objects":len(self.cache),**self.status()}
        if a.cmd=="resume":
            summary=self.summary(a.id)
            if summary["next"]:
                cmd=summary["next"]
                actor="reviewers" if cmd=="review" else "owners" if cmd in ("approve","integrate","decide") else "workers"
                if cmd=="review" and self.order(self.task(a.id)).get("review")=="anchored/1":
                    summary["review_form"]=["form",a.id]
                summary["actors"]=self.project[actor]
                who=summary["actors"][0] if len(summary["actors"])==1 else "@SELECT-ACTOR"
                summary["command"]=[cmd,a.id,"--actor",who,"--on",summary["head"]]
                summary["required"]=dict(run=["--artifact"],review=["--verdict","--note"],approve=["--note"],
                                         decide=["--decision","--note"],integrate=[],compare=["--cases"])[cmd]
                if self.project["mode"]=="exercise" and cmd in ("approve","decide"):
                    summary["required"].append("--simulate")
            return summary
        if a.cmd=="log":
            if a.id:self.item(a.id)
            return [e for e in self.log if a.id is None or e["key"]==a.id]
        if a.cmd=="show":
            if a.field=="object":
                need(a.id in self.cache,"reference not found in history")
                return self.cache[a.id]
            if a.field=="event":
                need(a.id in self.by_hash,"unknown event")
                return self.by_hash[a.id]
            t=self.item(a.id)
            if a.field=="ticket":return self.order(self.task(a.id))
            if a.field.startswith("input:"):return self.text(self.order(self.task(a.id))["inputs"][a.field[6:]])
            if a.field=="artifact":return self.text(t["artifact"])
            if a.field=="last-note":
                for e in reversed(self.log):
                    if e["key"]==a.id and "note" in e["data"]:return self.text(e["data"]["note"])
                raise Invalid("no note")
            raise Invalid("field must be ticket, input:NAME, artifact, last-note, object or event")
        if a.cmd=="export":
            t=self.current(a.id,a.on,["integrated","rehearsed"])
            with a.output.open("xb") as f:
                f.write(self.text(t["artifact"]).encode())
            return {"exported":t["artifact"],"mode":self.project["mode"],"stage":t["stage"]}
        raise Invalid("unknown read operation")


def arguments():
    parser=argparse.ArgumentParser(description="Workcycle — local evidence, review and explicit decisions",allow_abbrev=False)
    parser.add_argument("--root",type=Path,help="workspace, outside this kit")
    parser.add_argument("--version",action="version",version=VERSION)
    commands=parser.add_subparsers(dest="cmd",required=True)
    def new(name):
        return commands.add_parser(name,allow_abbrev=False)
    p=new("init")
    p.add_argument("project")
    for k in ("workers","reviewers","owners"):
        p.add_argument("--"+k,required=True,help="comma-separated labels")
    p.add_argument("--mode",choices=["live","exercise"],default="live")
    new("inspect").add_argument("folder",type=Path)
    for cmd in ("status","check","resume","log","show","export","form"):
        p=new(cmd)
        if cmd=="check":p.add_argument("--expect",help="expected full tip, stored separately at handoff")
        if cmd=="log":p.add_argument("id",nargs="?")
        elif cmd in ("resume","show","export","form"):p.add_argument("id")
        if cmd=="show":p.add_argument("field")
        if cmd=="export":
            p.add_argument("--on",required=True)
            p.add_argument("--output",required=True,type=Path)
    for cmd in ("register","lock","run","review","stop","approve","integrate","propose","compare","decide"):
        p=new(cmd)
        p.add_argument("--actor",required=True)
        if cmd=="register":
            p.add_argument("folder",type=Path)
            p.add_argument("--trust",required=True)
        elif cmd=="lock":p.add_argument("ticket",type=Path)
        else:
            p.add_argument("id")
            p.add_argument("--on",required=True,help="full event hash from resume or log")
        if cmd=="run":p.add_argument("--artifact",type=Path,required=True)
        if cmd in ("review","stop","approve","propose","decide"):p.add_argument("--note",required=True,type=Path)
        if cmd=="review":p.add_argument("--verdict",choices=["accept","return"],required=True)
        if cmd in ("approve","decide"):p.add_argument("--simulate",action="store_true")
        if cmd=="propose":
            p.add_argument("--candidate",required=True)
            p.add_argument("--expected",choices=["valid","invalid"],required=True)
        if cmd=="compare":p.add_argument("--cases",required=True,type=Path)
        if cmd=="decide":p.add_argument("--decision",choices=["adopt","reject","withdraw"],required=True)
    args=parser.parse_args()
    if args.cmd!="inspect" and args.root is None:parser.error("--root is required before this command")
    return args

def dispatch(a):
    if a.cmd=="inspect":return inspect_adapter(a.folder)[0]
    if a.cmd=="init":return init(a)
    if a.cmd in ("status","check","resume","log","show","export","form"):
        return Book(a.root).read(a)
    need(a.root.is_dir() and not a.root.is_symlink() and local(a.root,"writer.lock").is_file(),"missing workspace or lock file")
    with exclusive(a.root):
        return Book(a.root).operate(a)

def main():
    sys.stdout.reconfigure(encoding="utf-8",newline="\n")
    sys.stderr.reconfigure(encoding="utf-8",errors="replace")
    args=arguments()
    try:
        out=dispatch(args)
        if type(out) is str:sys.stdout.write(out)
        else:print(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False))
        return int(args.cmd=="run" and out["stage"]!="review")
    except Invalid as err:
        print("refused:",err,file=sys.stderr)
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError,SyntaxError,OSError,EOFError) as err:
        print("refused: check data, files or concurrent writer ("+type(err).__name__+")",file=sys.stderr)
    return 2

if __name__=="__main__":
    raise SystemExit(main())
