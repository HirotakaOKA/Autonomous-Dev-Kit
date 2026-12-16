#!/usr/bin/env python3
"""Fleet. Isolated local assignments and immutable candidate copies. Python 3.10+.
No shell, daemon, network, checkout, approval or application to a branch.
Run 'python3 -IB flow.py --help'. Trust and pin the runner separately.
"""
import argparse
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import unicodedata


class Refused(Exception):
    pass


def need(ok, reason):
    if not ok:
        raise Refused(reason)


def shape(obj, keys):
    need(type(obj) is dict and set(obj) == set(keys.split()), "unexpected fields, expected "+keys)


def item(s):
    need(isinstance(s, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", s), "invalid label")
    return s


def line(value, minimum=1):
    need(isinstance(value, str) and minimum <= len(value.strip()) <= 4096 and '\0' not in value, "incomplete note")
    return value


def unique(items):
    obj = dict(items)
    need(len(obj) == len(items), "duplicate JSON key")
    return obj


def unpack(raw):
    return json.loads(raw.decode("utf8"), object_pairs_hook=unique, parse_constant=lambda x: need(False, "non-finite number"))


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def key(obj):
    return sha(encode(obj))


def hexkey(v):
    need(isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v), "invalid SHA-256")
    return v


def timestamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")


def plain(p, directory=False):
    s = p.lstat()
    need((stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink == 1)
         and not (getattr(s, 'st_file_attributes', 0) & 1024), "expected plain local entry "+str(p))
    return p


def read(p, limit=32 << 20):
    need(plain(p).stat().st_size <= limit, "oversize "+str(p))
    return p.read_bytes()


def load(p):
    return unpack(read(p))


def save(p, obj, replace=False):
    target = p.with_name(".next-"+secrets.token_hex(12)) if replace else p
    with target.open("xb") as f:
        f.write(encode(obj)+b"\n")
        f.flush()
        os.fsync(f.fileno())
    if replace:
        os.replace(target, p)


def clean(s, scope=False):
    """Relative, slash delimited. Reject aliases troublesome on Windows too."""
    line(s)
    need(s == unicodedata.normalize("NFC", s) and not re.search(r'[\\:*?"<>|\x00-\x1f]', s), "unsafe path "+s)
    parts = s[:-1].split("/") if scope and s.endswith("/") else s.split("/")
    for part in parts:
        need(part and not part.endswith((".", " ")) and part.casefold() not in ('.git', '.hg', '.svn') and
             not re.fullmatch(r'(?i)(nul|prn|con|aux|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(\..*)?', part),
             "unsafe path "+s)
    return s


def covers(scope, name):
    return name.startswith(scope) if scope.endswith('/') else name == scope


def family(a, b):
    a, b = a.rstrip('/').casefold(), b.rstrip('/').casefold()
    return a == b or a.startswith(b+'/') or b.startswith(a+'/')


def distinct(names):
    by_key = {}
    for name in names:
        original = name.rstrip("/")
        parts = original.split('/')
        for j in range(1, len(parts)+1):
            n = '/'.join(parts[:j])
            need(by_key.setdefault(n.casefold(), n) == n, "case alias "+n)


def tree(root):
    plain(root, True)
    index = {}
    dirs = []
    def walk(p):
        for node in sorted(p.iterdir()):
            name = clean(node.relative_to(root).as_posix())
            if stat.S_ISDIR(node.lstat().st_mode):
                dirs.append(name)
                walk(plain(node, True))
            else:
                index[name] = sha(read(node, 256 << 20))
    walk(root)
    distinct([*index, *dirs])
    return index


def copy_as(src, dest, digest, replace=False):
    content = read(src, 256 << 20)
    need(sha(content) == digest, "source moved "+str(src))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb" if replace else "xb") as f:
        f.write(content)


def copy_root(src, dest, expected):
    ix = tree(src)
    need(key(ix) == expected, "different input or stale tree "+str(src))
    dest.mkdir(parents=True)
    for name, digest in ix.items():
        copy_as(src/name, dest/name, digest)
    need(tree(dest) == ix, "copy mismatch")
    return ix


def checks(d):
    need(type(d) is dict and 0 < len(d) <= 64, "at least one acceptance check required")
    for k, v in d.items():
        item(k)
        line(v)


def validate(plan, baseline):
    shape(plan, "format root name validator final jobs")
    need(plan["format"] == "fleet/1" and plan["root"] == key(baseline), "wrong_base")
    item(plan["name"])
    script = clean(plan["validator"])
    need(script in baseline and script.endswith(".py"), "validator absent")
    checks(plan["final"])
    need(type(plan["jobs"]) is list and 0 < len(plan["jobs"]) <= 128, "job count")
    jobs, scopes, owners, reviewers = {}, [script], set(), set()
    for j in plan["jobs"]:
        shape(j, "id owner reviewer needs write deliver intent accept")
        actor, reviewer, name = map(item, (j["owner"], j["reviewer"], j["id"]))
        need(name.casefold() not in {"candidate", *(x.casefold() for x in jobs)}, "duplicate job")
        clean(name)
        owners.add(actor.casefold())
        reviewers.add(reviewer.casefold())
        need(actor.casefold() != reviewer.casefold(), "self_review")
        line(j["intent"])
        checks(j["accept"])
        for group in ("write","deliver","needs"):
            v = j[group]
            need(type(v) is list and len(v) == len(set(v)) and (v or group == "needs"), "empty or duplicate "+group)
        for path in j["write"]:
            clean(path, True)
            need(not any(family(path, p) for p in scopes), "overlap "+path)
            for b in baseline:
                if family(path,b):
                    need(covers(path,b), "alias or file/directory conflict "+path)
            scopes.append(path)
        for path in j["deliver"]:
            need(any(covers(w,clean(path)) for w in j["write"]), "undeliverable "+path)
        jobs[name] = j
    deliver = [n for j in jobs.values() for n in j["deliver"]]
    distinct([*(a for j in jobs.values() for a in [j["owner"],j["reviewer"]])])
    distinct([*scopes,*baseline,*deliver])
    for name in deliver:
        for other in (*baseline,*deliver):
            need(name==other or not family(name,other),"impossible file or path "+name)
    need(not (owners & reviewers), "self_review: disjoint worker and reviewer pools required")
    order = []
    while len(order) < len(jobs):
        batch = [k for k,j in jobs.items() if k not in order and set(j["needs"]).issubset(order)]
        need(batch, "cycle or unknown dependency")
        order.extend(batch)
    return jobs, order


def changes(j, before, after):
    need(before.keys() <= after.keys(), "removal outside additive contract")
    delta = {}
    for name, h in after.items():
        if before.get(name) == h:
            continue
        need(any(covers(w, name) for w in j["write"]), "off_path "+name)
        delta[name] = [before.get(name), h]
    need(set(j["deliver"]) <= set(delta), "required changed output missing")
    return delta


@contextlib.contextmanager
def single(root):
    """Only orchestration is serialized. The actual work/proof runs outside this lock."""
    p = root/"writer"
    plain(p)
    with p.open('r+b',buffering=0) as f:
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX)
        yield


def init(args):
    src, root = args.base.absolute(), args.root.absolute()
    need(not root.resolve().is_relative_to(src.resolve()), "state inside base")
    files, plan = tree(src), load(args.plan)
    _, order = validate(plan, files)
    runner = args.adapter or Path(__file__).resolve().parent/"adapter"/"local.py"
    adapter = sha(read(runner))
    root.mkdir(parents=True)
    (root/"writer").write_bytes(b"0")
    copy_root(src, root/"base", plan["root"])
    save(root/"plan.json", plan)
    head = {"format":"fleet.journal/1","utc":timestamp(),"adapter":adapter,"source":plan["root"],"plan":key(plan),
            "run":secrets.token_hex(32),"tool":sha(read(Path(__file__))),"order":order}
    save(root/"journal.json", [head])
    return {"order":order,"root":plan["root"],"plan":key(plan),"tip":key(head),"run":head["run"]}


def pack_request(run, plan, name, job, step, prior, result):
    req = {"format":"fleet.request/1","run":run,"id":name,"round":step,
           "root":plan["root"],"plan":key(plan),"input":prior,"tree":result,
           "owner":job["owner"],"validator":plan["validator"],"checks":job["accept"]}
    return {**req,"binding":key(req)}


def report_ok(req, folder, validator, adapter):
    """Receipts do not authenticate people. Check the original successful stdout too."""
    need(set(tree(folder)) == {"report.json","stdout.txt","stderr.txt"}, "unexpected evidence")
    report = load(folder/"report.json")
    shape(report, "format binding adapter validator code checks stdout stderr elapsed_ms")
    need(report["format"]=="fleet.report/1" and report["binding"]==req["binding"], "stale proof")
    need(report["validator"]==validator and report["adapter"]==adapter, "untrusted runner or test")
    stdout = read(folder/"stdout.txt", 1 << 20)
    stderr = read(folder/"stderr.txt", 1 << 20)
    need(sha(stdout)==report["stdout"] and sha(stderr)==report["stderr"], "tamper in output")
    need(type(report["elapsed_ms"]) is int and report["elapsed_ms"]>=0 and
         type(report["code"]) is int, "execution details")
    answers = report["checks"]
    need(type(answers) is dict and answers.keys()==req["checks"].keys(), "incomplete evidence")
    for a in answers.values():
        shape(a, "ok detail")
        line(a["detail"])
        need(type(a["ok"]) is bool, "invalid verdict")
    ok = all(a["ok"] for a in answers.values())
    need((report["code"]==0)==ok, "exit code disagreement")
    if ok:
        need(encode(unpack(stdout))==encode({"binding":req["binding"],"checks":answers}), "mismatch with validator output")
    return ok, key(tree(folder))


class Session:
    def __init__(self, root, expect=None):
        self.root = plain(root.absolute(), True)
        self.log = load(root/"journal.json")
        self.head = h = self.log[0]
        shape(h,"format utc source plan run tool order adapter")
        self.plan = plan = load(root/"plan.json")
        self.base = root.absolute()/"base"
        self.files = tree(self.base)
        self.jobs, self.order = validate(plan, self.files)
        need(h["format"]=="fleet.journal/1" and h["order"]==self.order and
             h["source"]==plan["root"] and h["plan"]==key(plan) and h["tool"]==sha(read(Path(__file__))),
             "journal, plan or engine changed")
        self.tip = key(h)
        self.state = {k:{"state":"waiting","round":0} for k in self.jobs}
        self.candidates, self.previous = {}, []
        for event in self.log[1:]:
            self.reduce(event)
        if expect is not None:
            need(hexkey(expect)==self.tip, "stale cursor")
        self.origin = len(self.log)

    def reduce(self,e):
        shape(e,"utc previous verb id actor data")
        need(e["previous"]==self.tip, "journal chain broken")
        self.tip = key(e)
        op, name, actor, data = (e[k] for k in ("verb","id","actor","data"))
        shape(data, {
            "candidate":"tree folder reviews token", "restore":"tree directory", "retest":"state token evidence proof",
            "dispatch":"round folder input predecessors created reason token","retry":"round folder input predecessors created reason token",
            "claim":"on","progress":"note","pause":"note","resume":"note","seal":"sealed change request",
            "collect":"state evidence proof","review":"state review decision"
        }[op])
        if op in {"candidate","retest","restore"}:
            need(actor=="coordinator","coordinator event")
            if op=="candidate":
                need(all(j["state"]=="accepted" for j in self.state.values()),"incomplete predecessor")
                need(name=="c"+str(len(self.candidates)+1), "candidate order")
                self.candidates[name]={**data,"state":"candidate"}
            if op=="retest":
                c = self.candidates[name]
                need(data["state"] in ("tested","failed") and c["state"]=="candidate" and data["token"]==c["token"], "candidate test mismatch")
                c.update(data)
            return
        s, job = self.state[name], self.jobs[name]
        need(actor==job["reviewer" if op=="review" else "owner"], "wrong actor")
        old = s["state"]
        allowed = {"dispatch":("waiting",),"retry":("failed","returned"),"claim":("assigned",),
                   "progress":("running",),"pause":("running",),"resume":("paused",),
                   "seal":("running",),"collect":("checking",),"review":("review",)}
        need(old in allowed[op], "invalid transition "+old+" to "+op)
        if op in ("dispatch","retry"):
            step = s["round"]+1
            need(step<=3 and data["round"]==step and
                 all(self.state[p]["state"]=="accepted" for p in job["needs"]), "blocked or retry limit")
            if old!="waiting":
                self.previous.append((name,s.copy()))
            s.clear()
            s.update(data,state="assigned",assigned=e["utc"])
        elif op=="claim":
            need(data["on"]==s["token"], "stale assignment")
            s.update(state="running",start=e["utc"])
        elif op in ("pause","progress","resume"):
            s.update(state="paused" if op=="pause" else "running",note=data["note"])
        elif op=="seal":
            s.update(data,state="checking",end=e["utc"])
        elif op=="collect":
            need(data["state"] in ("review","failed"), "bad result")
            s.update(data)
        elif op=="review":
            need(data["state"] in ("accepted","returned"),"bad verdict")
            s.update(data,reviewed=e["utc"])

    def push(self,verb,name,actor,**data):
        e = dict(utc=timestamp(),previous=self.tip,verb=verb,id=name,actor=actor,data=data)
        self.reduce(e)
        self.log.append(e)

    def finish(self):
        if len(self.log)>self.origin:
            save(self.root/"journal.json",self.log,True)

    def ready(self):
        taken = {self.jobs[k]["owner"] for k,s in self.state.items() if s["state"] in {"assigned","running","paused"}}
        group = []
        for name in self.order:
            j = self.jobs[name]
            if self.state[name]["state"]=="waiting" and j["owner"] not in taken and all(
                    self.state[x]["state"]=="accepted" for x in j["needs"]):
                group.append(name)
                taken.add(j["owner"])
        return group

    def dependencies(self,name):
        used = set(self.jobs[name]["needs"]) if name else set(self.order)
        for k in reversed(self.order):
            if k in used:
                used.update(self.jobs[k]["needs"])
        return [k for k in self.order if k in used]

    def input_for(self,name,destination=None):
        before = self.files.copy()
        if destination is not None:
            copy_root(self.base,destination,self.plan["root"])
        included = {}
        for k in self.dependencies(name):
            s = self.state[k]
            need(s["state"]=="accepted","blocked by "+k)
            self.audit(k, s, deep=False)
            included[k]=s["review"]
            change = s["change"]
            src = self.root/s["folder"]/"frozen"/"tree"
            for n,(was,now) in change.items():
                need(before.get(n)==was and (was or not any(family(n,p) for p in before)),
                     "conflict at "+n)
                if destination is not None:
                    copy_as(src/n, destination/n, now, was is not None)
                before[n]=now
        if destination is not None:
            need(before==tree(destination),"conflict on assembled files")
        return before, included

    def packet(self,name,s):
        return dict(format="fleet.assignment/1",run=self.head["run"],root=self.plan["root"],
                    plan=self.head["plan"],job=self.jobs[name],round=s["round"],input=s["input"],
                    predecessor_reviews=s["predecessors"],folder=s["folder"],created=s["created"])

    def workspace(self,name,s):
        path=s["folder"]
        need(re.fullmatch("work/"+name+"/r"+str(s["round"])+r'-[a-f0-9]{16}',path),"assignment path")
        base = self.root
        for p in path.split('/'):
            base=plain(base/p,True)
        need(plain(base/"tree", True) and load(base/"ticket.json")==self.packet(name,s) and
             key(self.packet(name,s))==s["token"], "stale assignment")
        return base

    def dispatch(self,name,retry=False,note=None):
        s,job = self.state[name],self.jobs[name]
        if retry:
            need(s["state"] in ("failed","returned") and s["round"]<3,"retry unavailable")
            need(not any(j["state"] in ("assigned","running","paused") and
                         self.jobs[k]["owner"]==job["owner"] for k,j in self.state.items()), "owner busy")
            self.audit(name,s)
            line(note)
        step = s["round"]+1
        sub="work/"+name+"/r"+str(step)+"-"+secrets.token_hex(8)
        parent=self.root/"work"/name
        for group in (self.root/"work",parent):
            group.mkdir(exist_ok=True)
            plain(group,True)
        folder = self.root/sub
        before, included = self.input_for(name,folder/"tree")
        if retry and getattr(self,"carry",False):
            for n,(was,now) in s["change"].items():
                need(before.get(n)==was,"retry input changed")
                copy_as(self.root/s["folder"]/"frozen"/"tree"/n,folder/"tree"/n,now,was is not None)
        data = dict(round=step,folder=sub,input=key(before),predecessors=included,
                    created=timestamp(),reason=note if retry else "ready")
        ticket = self.packet(name,data)
        save(folder/"ticket.json",ticket)
        (folder/"scratch").mkdir()
        data["token"]=key(ticket)
        self.push("retry" if retry else "dispatch",name,job["owner"],**data)
        return {"id":name,"token":data["token"],"tree":str(folder/"tree"),"owner":job["owner"],
                "instruction":str(folder/"ticket.json"),"requires":job["needs"],"round":step}

    def proof_request(self,name,s):
        return pack_request(self.head["run"],self.plan,name,self.jobs[name],s["round"],s["token"],s["sealed"])

    def form(self,name,s):
        return {"format":"fleet.review/1","id":name,"actor":self.jobs[name]["reviewer"],
                "assignment":s["token"],"request":s["request"],"evidence":s["evidence"],
                "tree":s["sealed"],"verdict":"","notes":{k:"" for k in self.jobs[name]["accept"]}}

    def verdict(self,name,s,d):
        form=self.form(name,s)
        need(dict(d,verdict="",notes=form["notes"])==form and d["verdict"] in ("accept","return"),
             "wrong reviewer or stale review")
        need(set(d["notes"])==set(form["notes"]), "review coverage")
        for note in d["notes"].values():
            line(note,12)
        return "accepted" if d["verdict"]=="accept" else "returned"

    def result(self,req,proof):
        return report_ok(req,proof,self.files[self.plan["validator"]],self.head["adapter"])

    def audit(self,name,s,deep=True):
        phase=s["state"]
        if phase=="waiting":
            return
        base=self.workspace(name,s)
        if phase in ("assigned","running","paused"):
            return
        req = self.proof_request(name,s)
        snap = plain(base/"frozen",True)
        need(load(snap/"request.json")==req and s["request"]==key(req), "wrong request")
        index = tree(snap/"tree")
        need(s["sealed"]==key(index), "frozen conflict "+name)
        need(index==tree(base/"tree"), "conflict: worker copy changed after seal "+name)
        if deep:
            before, parents = self.input_for(name)
            need(key(before)==s["input"] and s["predecessors"]==parents,"wrong parent")
            need(changes(self.jobs[name],before,index)==s["change"],"tampered change")
        else:
            need(all(index[n]==now and any(covers(p,n) for p in self.jobs[name]["write"])
                     for n,(_,now) in s["change"].items()), "invalid split")
        if phase=="checking":
            return
        output=base/clean(s["proof"])
        ok,h=self.result(req,output)
        need(ok==(phase!="failed") and h==s["evidence"],"stale or tampered proof "+name)
        if ok:
            need(load(output.parent/"form.json")==self.form(name,s),"anchor changed")
        if phase in ("accepted","returned"):
            review=load(base/clean(s["decision"]))
            need(self.verdict(name,s,review)==phase and key(review)==s["review"],"review mismatch")

    def seal(self,name,actor):
        s=self.state[name]
        need(s["state"]=="running","not running")
        folder=self.workspace(name,s)
        before,parents=self.input_for(name)
        need(key(before)==s["input"] and parents==s["predecessors"],"stale dependencies")
        results = tree(folder/"tree")
        diff = changes(self.jobs[name],before,results)
        if (folder/"frozen").exists():
            # Retain incomplete copies left if a previous process died before the journal write.
            plain(folder/"frozen", True).rename(folder/("orphan-"+secrets.token_hex(8)))
        frozen=folder/"frozen"
        copy_root(folder/"tree",frozen/"tree",key(results))
        req = self.proof_request(name,dict(s,sealed=key(results)))
        save(frozen/"request.json",req)
        self.push("seal",name,actor,sealed=key(results),change=diff,request=key(req))
        return {"request":str(frozen/"request.json"),"token":key(req),"outputs":sorted(diff),
                "trust":self.files[req["validator"]]}

    def collect(self,name,actor,proof):
        s=self.state[name]
        need(s["state"]=="checking","not checking")
        self.audit(name,s)
        req = self.proof_request(name,s)
        ok,h = self.result(req,proof)
        root=self.workspace(name,s)
        dest=root/("test-"+secrets.token_hex(8))
        copy_root(proof,dest/"receipt",h)
        status="review" if ok else "failed"
        self.push("collect",name,actor,evidence=h,state=status,proof=dest.name+"/receipt")
        result={"state":status,"proof":str(dest/"receipt"),"evidence":h}
        if ok:
            save(dest/"form.json",self.form(name,s))
            result["form"]=str(dest/"form.json")
        return result

    def review(self,name,actor,file):
        s=self.state[name]
        need(s["state"]=="review", "review not ready")
        self.audit(name,s)
        d=load(file)
        status=self.verdict(name,s,d)
        dest="decision-"+secrets.token_hex(8)+".json"
        save(self.workspace(name,s)/dest,d)
        self.push("review",name,actor,state=status,review=key(d),decision=dest)
        return {"state":status,"ready":self.ready(),"review":key(d)}


    def candidate_request(self,n,s):
        return pack_request(self.head["run"],self.plan,"candidate",
                            {"owner":"coordinator","accept":self.plan["final"]},int(n[1:]),key(s["reviews"]),s["tree"])

    def candidate(self):
        need(all(s["state"]=="accepted" for s in self.state.values()),"blocked or unaudited")
        self.verify()
        n="c"+str(len(self.candidates)+1)
        group=self.root/"candidates"
        group.mkdir(exist_ok=True)
        plain(group,True)
        folder=group/(n+"-"+secrets.token_hex(8))
        files,links=self.input_for(None,folder/"tree")
        s={"tree":key(files),"folder":"candidates/"+folder.name,"reviews":links}
        req=self.candidate_request(n,s)
        save(folder/"request.json",req)
        self.push("candidate",n,"coordinator",**s,token=key(req))
        return {"id":n,"tree":str(folder/"tree"),"sha":s["tree"],"request":str(folder/"request.json"),
                "trust":self.files[req["validator"]],"applied":False}

    def confirm(self,n,s):
        need(re.fullmatch("candidates/"+n+r'-[a-f0-9]{16}',s["folder"]), "bad candidate path")
        base=plain(self.root/s["folder"],True)
        files, links=self.input_for(None)
        req=self.candidate_request(n,s)
        need(s["reviews"]==links and s["tree"]==key(files) and s["token"]==key(req) and
             load(base/"request.json")==req and files==tree(base/"tree"), "candidate conflict")
        if s["state"]!="candidate":
            ok,h=self.result(req,base/clean(s["proof"]))
            need(ok==(s["state"]=="tested") and h==s["evidence"], "candidate proof")
        return base

    def verify(self):
        for k,s in [*self.previous,*self.state.items()]:
            self.audit(k,s)
        for n,c in self.candidates.items():
            self.confirm(n,c)
        return {"tip":self.tip,"events":len(self.log),"verified":True,"applied":False}

    def retest(self,n,proof):
        s=self.candidates[n]
        need(s["state"]=="candidate","candidate test already recorded")
        base=self.confirm(n,s)
        req=self.candidate_request(n,s)
        ok,h=self.result(req,proof)
        dest=base/("test-"+secrets.token_hex(8))
        copy_root(proof,dest,h)
        state="tested" if ok else "failed"
        self.push("retest",n,"coordinator",state=state,token=key(req),evidence=h,proof=dest.name)
        return {"id":n,"state":state,"sha":s["tree"],"evidence":h,"applied":False}

    def restore(self,n):
        # A recovery is always new, never overwrites the base, worker, review or candidate.
        group=self.root/"restore"
        group.mkdir(exist_ok=True)
        plain(group,True)
        folder=group/secrets.token_hex(8)
        if n:
            s=self.candidates[n]
            need(s["state"]=="tested","restore requires a tested candidate")
            # Reconstruct from accepted changes even if a disposable candidate copy was damaged.
            files,links=self.input_for(None,folder)
            need(key(files)==s["tree"] and links==s["reviews"],"restore mismatch")
            ok,h=self.result(self.candidate_request(n,s), self.root/s["folder"]/clean(s["proof"]))
            need(ok and h==s["evidence"], "missing retest")
        else:
            files=copy_root(self.base,folder,self.plan["root"])
        self.push("restore",n or "baseline","coordinator",tree=key(files),directory=folder.name)
        return {"tree":str(folder),"sha":key(files),"applied":False}

    def act(self,a):
        op = a.verb
        if op=="status":
            return {"tip":self.tip,"events":len(self.log),"ready":self.ready(),"order":self.order,
                    "jobs":self.state,"candidates":self.candidates,"applied":False}
        if op=="verify":
            return self.verify()
        if op=="dispatch":
            ready=self.ready()
            if a.job:
                need(a.job in ready, "blocked or busy")
                ready=[a.job]
            return {"packets":[self.dispatch(x) for x in ready],"ready":self.ready()}
        if op=="candidate":
            return self.candidate()
        if op=="restore":
            return self.restore(a.job)
        if op=="retest":
            return self.retest(a.job,a.proof)
        if op=="integrate":
            raise Refused("premature: no approval or write-through exists in this tool")
        if op=="where":
            s=self.state[a.job]
            base=self.workspace(a.job,s)
            result={"tree":str(base/"tree"),"state":s["state"],"token":s["token"],
                    "trust":self.files[self.plan["validator"]]}
            if "sealed" in s:
                result["request"]=str(base/"frozen"/"request.json")
            if "proof" in s:
                result["proof"]=str(base/s["proof"])
                if s["state"]!="failed":
                    result["form"]=str((base/s["proof"]).parent/"form.json")
            return result
        name=item(a.job)
        j=self.jobs[name]
        need(a.actor==j["reviewer" if op=="review" else "owner"], "wrong actor or self_review")
        if op!="claim" and getattr(a,"on",None) is not None:
            need(a.on==self.state[name].get("token"), "stale assignment")
        if op=="claim":
            self.workspace(name,self.state[name])
            self.push(op,name,a.actor,on=a.on)
        elif op in ("progress","pause","resume"):
            self.workspace(name,self.state[name])
            self.push(op,name,a.actor,note=line(a.note))
        elif op=="retry":
            self.carry=not a.clean
            return {"packets":[self.dispatch(name,True,line(a.note))]}
        elif op=="seal":
            return self.seal(name,a.actor)
        elif op=="collect":
            return self.collect(name,a.actor,a.proof)
        elif op=="review":
            return self.review(name,a.actor,a.form)
        else:
            raise Refused("unknown command")
        return self.state[name]


def cli():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="verb",required=True)
    sub.add_parser("fingerprint",help="hash a portable content tree").add_argument("base",type=Path)
    q=sub.add_parser("init",help="pin a new plan and make an independent baseline")
    q.add_argument("root",type=Path)
    for opt in ("base","plan","adapter"):
        q.add_argument("--"+opt,type=Path,required=opt!="adapter")
    for op in ("status verify dispatch claim progress pause resume retry seal collect "
               "review candidate retest restore integrate where").split():
        q=sub.add_parser(op)
        q.add_argument("root",type=Path)
        q.add_argument("--expect",help="expected previous journal SHA-256")
        if op not in ("status","verify","candidate","integrate"):
            q.add_argument("job",nargs="?" if op in ("dispatch","restore") else None)
        if op in ("claim","progress","pause","resume","retry","seal","collect","review"):
            q.add_argument("--actor",required=True)
            if op!="claim":
                q.add_argument("--on",help="current assignment token, stable across other workers")
        if op in ("progress","pause","resume","retry"):
            q.add_argument("--note",required=True)
        if op=="retry":
            q.add_argument("--clean",action="store_true",help="start from dependencies only")
        if op=="claim":
            q.add_argument("--on",required=True)
        if op=="review":
            q.add_argument("--form",required=True,type=Path)
        if op in ("collect","retest"):
            q.add_argument("--proof",required=True,type=Path)
    a=p.parse_args()
    if a.verb=="fingerprint":
        return {"sha":key(tree(a.base))}
    if a.verb=="init":
        return init(a)
    with single(plain(a.root,True)):
        sess=Session(a.root,a.expect)
        result=sess.act(a)
        sess.finish()
        return {**result,"tip":sess.tip}


if __name__=="__main__":
    try:
        print(json.dumps(cli(),indent=2,ensure_ascii=False,allow_nan=False))
    except (Refused,ValueError,UnicodeError,TypeError,OSError,KeyError,IndexError,AttributeError,
            OverflowError,RecursionError) as e:
        print("refused:",str(e)[:500],file=sys.stderr)
        sys.exit(2)
