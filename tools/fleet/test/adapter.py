import json, sys, time, pathlib, hashlib, subprocess, os, concurrent.futures, tempfile
from pathlib import Path
sha=lambda b: hashlib.sha256(b).hexdigest()
canon=lambda d: json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
adapter=Path(__file__).resolve().parents[1]/"adapter"/"local.py"
root=Path(tempfile.mkdtemp(prefix="試験 複製 ",dir=Path(sys.argv[1])))
data=root/'request'; data.mkdir()
src=data/'tree'; src.mkdir()
script=src/'module'/'check.py'; script.parent.mkdir()
script.write_text('''
import os,sys,json,time,subprocess
from pathlib import Path
tree,job,binding=sys.argv[1:]
tree=Path(tree)
assert Path.cwd()!=tree and not any(Path.cwd().iterdir()) and (tree/"試験.txt").read_text()=="A"
assert sys.flags.isolated==1 and sys.flags.dont_write_bytecode==1
assert os.environ["LOCAL_PROBE"]=="enabled"
assert subprocess.run([sys.executable,"-IB","-c","import os;assert os.environ['LOCAL_PROBE']=='enabled'"]).returncode==0
x={"ok":True,"detail":"照合一致を確認した。"}
r={"binding":binding,"checks":{"A":x,"B":x.copy()}}
print("検査用行",file=sys.stderr,flush=True)
status=0
if job=="bad":
    r["checks"]["A"]["ok"]=False
    status=7
if job=="minus":
    r["checks"].pop("A")
if job=="plus":
    r["checks"]["C"]=x.copy()
if job=="timeout":
    subprocess.run([sys.executable,"-IB","-c","import time; time.sleep(10)"])
if job=="bogus":
    r["binding"]="0"*64
if job=="string":
    x["ok"]="True"
if job=="limitok":
    x["detail"]="x"*4096
if job=="toolong":
    x["detail"]="x"*4097
if job=="nul":
    x["detail"]="理由"+chr(0)
if job=="detail":
    x["detail"]="  "
if job=="invalid":
    print("{junk")
if job=="duplicate":
    print(json.dumps(r).replace('"ok": true','"ok": false, "ok": true'))
    sys.exit(0)
if job=="wrongcode":
    status=1
if job=="wrongok":
    x["ok"]=False
if job=="overwrite":
    (tree/"試験.txt").write_text("B")
if job=="addfile":
    (tree/"more").write_text("!")
if job=="adddir":
    (tree/"more").mkdir()
if job=="modscript":
    Path(__file__).write_text("# changed")
if job=="changecheck":
    (tree/"module"/"check.py").write_text("# changed")
if job=="hardextra":
    os.link(tree/"試験.txt",tree/"copy")
if job=="huge":
    sys.stderr.write("x"*2000000)
if job=="hugeout":
    sys.stdout.write("x"*2000000)
if job=="largedetail":
    x["detail"]="x"*(1048576-230)
if job=="control":
    print("a"*800,file=sys.stderr)
print(json.dumps(r,ensure_ascii=False))
sys.exit(status)
''')
(src/'試験.txt').write_text("A")
(src/'empty').mkdir()
pinned=sha(script.read_bytes())
def fp():
    return sha(canon({p.relative_to(src).as_posix():sha(p.read_bytes()) for p in src.rglob("*") if p.is_file()}))
base=fp()
def create(job,**changes):
    req=dict(format="fleet.request/1",run="059afc95",id=job,round=1,root="a"*64,plan="b"*64,input="c"*64,tree=base,owner="team",validator="module/check.py",checks={"A":"一つ目の検査","B":"二つ目の検査"})
    req.update(changes)
    req["binding"]=sha(canon(req))
    r=data/(job+".json")
    r.write_bytes(canon(req))
    return r
def call(r,o,pin=pinned,limit="3"):
    return subprocess.run([sys.executable,"-IB",str(adapter),str(r),str(o),"--trust",pin,"--timeout",limit],cwd=root,env=dict(os.environ,LOCAL_PROBE="enabled"),capture_output=True,timeout=5)
log={}
def run(job,expected=125,limit="3"):
    o=root/job
    req=create(job)
    proc=call(req,o,limit=limit)
    assert proc.returncode==0,(job,proc.stderr,proc.stdout)
    assert not proc.stderr
    assert set(p.name for p in o.iterdir())=={"report.json","stdout.txt","stderr.txt"}
    assert all(p.stat().st_size<=1048576 for p in o.iterdir())
    report=json.loads(proc.stdout)
    assert canon(report)==(o/"report.json").read_bytes()
    assert set(report)==set('format binding adapter validator code checks stdout stderr elapsed_ms'.split())
    assert report['format']=='fleet.report/1'
    assert report['adapter']==sha(adapter.read_bytes()) and report['validator']==pinned
    assert report['binding']==json.loads(req.read_bytes())['binding']
    assert report['stdout']==sha((o/"stdout.txt").read_bytes()) and report['stderr']==sha((o/"stderr.txt").read_bytes())
    assert report['code']==expected,(job,report['code'],(o/"stderr.txt").read_bytes()[:120])
    checks=report['checks']
    assert checks.keys()=={"A","B"}
    for k,v in checks.items():
        assert v['ok'] is (expected==0 or (k=='B' and expected==7))
        assert v['detail'].strip()
    assert type(report['elapsed_ms'])==int and report['elapsed_ms']>=0
    if expected==124: assert report['elapsed_ms']<1000
    assert fp()==base
    log[job]=[expected,report['elapsed_ms'],checks["A"]["detail"][:95]]
    print(job,log[job])
for job in ['good','candidate','control','limitok']:
    run(job,0)
run('bad',7)
run('timeout',124,'0.2')
for job in 'minus plus bogus string detail toolong nul invalid duplicate wrongcode wrongok overwrite addfile adddir modscript changecheck hardextra huge hugeout largedetail'.split():
    run(job)
req=create('normal')
def reject(case,request=req,out=None,**options):
    o=out or root/case
    had=os.path.lexists(o)
    p=call(request,o,**options)
    assert p.returncode==2 and not p.stdout and 'Traceback' not in p.stderr.decode(),(case,p)
    if not had: assert not os.path.lexists(o)
    log[case]=[2,p.stderr.decode().splitlines()[0][:100]]
    print(case,log[case])
reject('trust',pin="0"*64)
reject('short',pin="bad")
reject('old',out=root/'good')
reject('inside',out=src/'try')
reject('timeout0',limit="0")
reject('timeoutnan',limit="nan")
edited=create("edited")
edited.write_bytes(edited.read_bytes().replace(b'"round":1',b'"round":2'))
reject("binding",edited)
edited.write_bytes(b'{"run":"a",'+req.read_bytes()[1:])
reject('duplicateinput',edited)
reject('badpath',create("outside",validator="../check.py"))
reject('untrusted',create('untrusted',tree="0"*64))
reject('badfields',create('arbitrary',shell="bad"))
reject('badround',create('roundcheck',round=True))
reject('badchecks',create('empty',checks={}))
reject("checklimit",create("checklimit",checks={f"x{n}":"理由" for n in range(65)}))
reject('badowner' ,create('idcheck',owner="../a"))
reject('badtype',create('shape',owner=[]))
link=root/'redirect'
link.symlink_to(root)
reject("redirect",out=link/"proof")
reject("existinglink",out=link)
link2=root/"requestlink"
link2.symlink_to(req)
reject('reqsymlink',link2)
os.link(req,root/'hardreq')
reject("hardreqinput")
(root/'hardreq').unlink()
shared=src/'share'
shared.symlink_to(script)
reject('symlink')
shared.unlink()
os.link(script,shared)
reject('hardlink')
shared.unlink()
shared.write_text("ok")
(src/"SHARE").write_text("collision")
reject('fold')
shared.unlink(); (src/'SHARE').unlink()
with concurrent.futures.ThreadPoolExecutor(2) as ex:
    procs=list(ex.map(lambda _:call(req,root/'exclusive'),range(2)))
    assert sorted(p.returncode for p in procs)==[0,2],procs
    log['exclusive']=[0,2]
assert not list(root.glob('.local-*'))
assert fp()==base
(root/'summary.json').write_bytes(canon(dict(results=log,sha=sha(adapter.read_bytes()),base=base,validator=pinned)))
print('total',len(log),root)
