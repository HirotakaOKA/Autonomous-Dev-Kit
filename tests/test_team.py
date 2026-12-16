from pathlib import Path
import hashlib
from support import FLEET, Trial, load, write

BASE = FLEET / "sample/base"
PLAN = FLEET / "sample/plan.json"
PIN = "1f1714768a9f06319dd192b07cc2a064b44c82611fdf4678ce946b592e61898c"


class Parallel(Trial):
    def test_parallel_rehearsal(self):
        done = self.session("demo", "--example", "team")
        snap = done["snapshot"]
        self.assertEqual((snap["stage"], snap["mode"]), ("review", "exercise"))
        self.assertEqual(set(snap["fleet"]["jobs"].values()), {"accepted"})
        self.assertEqual(snap["fleet"]["candidates"]["c1"]["state"], "tested")
        self.assertEqual(self.guarded("resume", done), done)
        self.guarded("form", done, "--out", self.tmp / "review.json")
        self.fleet("candidate", "--expect", snap["fleet"]["tip"])
        self.guarded("resume", done, rc=2)
        self.session("status", rc=2)

    def test_bad_roles_and_budget(self):
        self.session("start", "--example", "team", "--max-active", 12, rc=2)
        self.session("start", "--plan", PLAN, rc=2)
        for key, value in [("owner", "AUDIT"), ("reviewer", "MeI"), ("reviewer", "shift")]:
            data = load(PLAN)
            data["jobs"][0][key] = value
            self.session("start", "--plan", write(self.tmp / "plan.json", data), "--base", BASE, rc=2)
        state = self.session("start", "--example", "team", "--max-active", "1")
        self.guarded("dispatch", state, "--max-active", "2", rc=2)
        self.assertEqual(self.guarded("dispatch", state)["packets"], [])
        self.assertEqual(self.fleet("status")["jobs"]["right"]["state"], "waiting")
        self.fleet("dispatch", "right")
        self.assertIn("budget", self.session("status", rc=2))

    def test_plan_seal_check_review_retest(self):
        # Exercise every public entry point with synthetic data. No external actors or owner decisions.
        self.assertEqual(hashlib.sha256((BASE / "Check.py").read_bytes()).hexdigest(), PIN)
        initial = self.session("start", "--plan", PLAN, "--base", BASE, "--max-active", 1)
        self.assertEqual(initial["snapshot"]["mode"], "live")
        self.guarded("submit", initial, "--candidate", "c1", rc=2)
        self.fleet("dispatch", "join", rc=2)
        for job, value in zip(load(PLAN)["jobs"], (5, 7, 12)):
            name = job["id"]
            info = self.fleet("where", name)
            token = info["token"]
            role = ["--actor", job["owner"], "--on", token]
            self.fleet("claim", name, *role)
            before = self.session("status")
            path = Path(info["tree"]) / job["deliver"][0]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"{value}\n".encode())
            self.guarded("resume", before, rc=2)
            self.fleet("seal", name, *role)
            state = self.session("status")
            proof = self.tmp / ("check-" + name)
            if name == "left":
                self.guarded("validate", state, "--job", name, "--trust", "1" * 64, "--out", proof, rc=2)
                self.assertFalse(proof.exists())
                self.guarded("validate", state, "--job", name, "--trust", PIN, "--seconds", 0,
                             "--out", proof, rc=2)
            ok = self.guarded("validate", state, "--job", name, "--trust", PIN, "--out", proof)
            self.assertTrue(ok["passed"])
            ready = self.fleet("collect", name, *role, "--proof", proof)
            self.assertEqual(ready["state"], "review")
            f = load(Path(ready["form"]))
            f.update(verdict="accept", notes={"value": "再計算した整数と余分のない十進表記及び末尾改行を照合。"})
            approved = write(self.tmp / f"{name}.json", f)
            self.fleet("review", name, *role, "--form", approved, rc=2)
            reviewed = self.fleet("review", name, "--actor", job["reviewer"], "--on", token,
                                  "--form", approved)
            self.assertEqual(reviewed["state"], "accepted")
            self.guarded("dispatch", state, rc=2)
            if name != "join":
                newly = self.guarded("dispatch", self.session("status"))
                self.assertEqual(len(newly["packets"]), 1)
        for index in (1, 2):
            candidate = self.fleet("candidate")["id"]
            state = self.session("status")
            self.guarded("submit", state, "--candidate", candidate, rc=2)
            output = self.tmp / ("full-" + candidate)
            checked = self.guarded("validate", state, "--candidate", candidate, "--trust", PIN,
                                   "--out", output)
            self.assertTrue(checked["passed"])
            if index == 2:
                self.fleet("retest", candidate, "--proof", self.tmp / "full-c1", rc=2)
            status = self.fleet("retest", candidate, "--proof", output)
            self.assertEqual(status["state"], "tested")
        checked = self.session("status")
        self.guarded("submit", checked, "--candidate", "c1", rc=2)
        result = self.guarded("submit", checked, "--candidate", "c2")
        self.assertEqual(result["snapshot"]["stage"], "review")
        self.assertFalse(self.fleet("verify")["applied"])
        self.fleet("integrate", rc=2)

    def test_negative_validator_preserves_proof(self):
        self.session("start", "--example", "team")
        ticket = self.fleet("where", "left")
        args = ["left", "--actor", "mei", "--on", ticket["token"]]
        self.fleet("claim", *args)
        path = Path(ticket["tree"]) / "parts/left/n.txt"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"50\n")
        self.fleet("seal", *args)
        proof = self.tmp / "wrong"
        result = self.guarded("validate", self.session("status"), "--job", "left", "--trust", PIN,
                              "--out", proof, rc=1)
        self.assertFalse(result["passed"])
        self.assertEqual(self.fleet("collect", *args, "--proof", proof)["state"], "failed")
        self.fleet("candidate", rc=2)
        self.assertTrue((proof / "report.json").is_file())

    def test_plan_changed_after_lock(self):
        original = self.session("start", "--example", "team")
        base = self.root / "contract/baseline.json"
        contract = load(base)
        contract["max_active"] = 8
        write(base, contract)
        self.guarded("resume", original, rc=2)
        self.session("status", rc=2)

    def test_dropping_back_below_limit_keeps_previous_overrun_visible(self):
        self.session("start", "--example", "team", "--max-active", 1)
        self.fleet("dispatch", "right")
        ticket = self.fleet("where", "left")
        role = ["left", "--actor", "mei", "--on", ticket["token"]]
        self.fleet("claim", *role)
        output = Path(ticket["tree"]) / "parts/left/n.txt"
        output.parent.mkdir(parents=True)
        output.write_bytes(b"9\n")
        request = self.fleet("seal", *role)["request"]
        evidence = self.tmp / "proof"
        self.command(FLEET / "adapter/local.py", request, evidence, "--trust", PIN)
        self.assertEqual(self.fleet("collect", *role, "--proof", evidence)["state"], "failed")
        self.assertEqual(self.fleet("status")["jobs"]["right"]["state"], "assigned")
        self.assertIn("budget", self.session("status", rc=2))
