"""Guided local exercise with a simulated reviewer and owner. Never accepts an existing workspace."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile

KIT=Path(__file__).resolve().parent
TRUST={
 "brief-1":"0dbfc895025aaf54ad25af81f5f54e58faa172ead77826b3863cb5c7c7122991",
 "brief-2":"85c42008fdcb34b139bebcf480ec1f3ca5a60ecd4a883c711540224f0ced58b7",
 "totals-1":"2470a6c30d316f591aec9818373c5e566ce3b11f3a70648663a041ea750b52b7",
}

class CLI:
    def __init__(self,desk):
        self.desk=Path(desk).resolve()
        self.calls=[]

    def command(self,*args):
        return [sys.executable,"-IB",str(KIT/"cycle.py"),"--root",str(self.desk),*map(str,args)]

    def __call__(self,*args,rc=0):
        s=subprocess.run(self.command(*args),capture_output=True,stdin=subprocess.DEVNULL)
        text=s.stdout.decode("utf8")
        reason=s.stderr.decode("utf8").strip()
        if s.returncode!=rc:
            raise RuntimeError(f"{args[0]} expected {rc}, got {s.returncode}: {reason} {text[:360]}")
        if args[0]=="show" and args[-1] not in ("ticket","event"):value=text
        else:value=json.loads(text) if text else {}
        self.calls.append({"command":args[0],"rc":rc,"reason":reason,
            **({k:value[k] for k in ("id","stage","head") if k in value} if isinstance(value,dict) else {})})
        return value

    def init(self,mode="exercise"):
        return self("init","practice","--mode",mode,"--workers","maker,shift","--reviewers","audit","--owners","lead")

    def register(self,folder):
        return self("register",KIT/"adapters"/folder,"--trust",TRUST[folder],"--actor","maker")

    def lock(self,ticket):
        return self("lock",ticket,"--actor","maker")

    def act(self,command,item,actor,*more,rc=0):
        return self(command,item["id"],"--on",item["head"],"--actor",actor,*more,rc=rc)

def practice(desk):
    runner=CLI(desk)
    runner.init()
    runner.register("totals-1")
    files=KIT/"examples"/"table"
    with tempfile.TemporaryDirectory() as d:
        note=Path(d)/"exercise.txt"
        note.write_text("演習用の模擬判定。空欄を除き0を数える。8 + 0 + 4 = 12、3観測の平均は4。",encoding="utf8")
        t=runner.lock(files/"ticket.json")
        t=runner.act("run",t,"maker","--artifact",files/"initial.json",rc=1)
        t=runner.act("run",t,"shift","--artifact",files/"checked.json")
        t=runner.act("review",t,"audit","--verdict","accept","--note",note)
        t=runner.act("approve",t,"lead","--note",note,"--simulate")
        t=runner.act("integrate",t,"lead")
        result=Path(d)/"output.json"
        runner("export","weekly","--on",t["head"],"--output",result)
        if result.read_bytes()!=(files/"checked.json").read_bytes() or t["stage"]!="rehearsed":
            raise RuntimeError("exercise verification failed")
    check=runner("check","--expect",t["head"])
    return {"simulated":["review","approve","integrate"],"calls":runner.calls,"final":check}

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Simulated practice only. Choose an empty output directory.")
    p.add_argument("output",type=Path)
    a=p.parse_args()
    sys.stdout.reconfigure(encoding="utf8")
    print(json.dumps(practice(a.output),indent=2,ensure_ascii=False))
