import copy
import hashlib
import json
from support import KIT, PY, Trial, load, write


class Observations(Trial):
    def test_perturb_every_observation(self):
        total = 0
        for project in ("loadlens", "prompt-shelf", "azure-relay", "after-blue"):
            base = KIT / "examples" / project
            parts = {k: (base / (k + ".json")).read_bytes().decode() for k in ("contract", "candidate")}
            rules = json.loads(parts["contract"])
            fixture = load(base / "observations.json")
            for row in fixture["runs"]:
                total += 1
                for field, correct in list(row["values"].items()):
                    op, threshold = rules[row["id"]][field]
                    row["values"][field] = (threshold + 1 if op == "max" else
                                            threshold - 1 if op == "min" else None)
                    question = {"binding": "a" * 64, "target": fixture["target"], "inputs": parts,
                                "artifact": json.dumps(fixture)}
                    ans = json.loads(self.invoke(*PY, KIT / "adapters/observations/check.py",
                                                 data=json.dumps(question).encode()).stdout)
                    self.assertEqual([test["ok"] for test in ans["checks"]], [True, True, False],
                                     (project, row["id"], field))
                    row["values"][field] = correct
        self.assertEqual(total, 50)

    def test_worksheet_binds_target_without_copying_answers(self):
        fixture = KIT / "examples/azure-relay"
        state = self.session("start", "--ticket", fixture / "ticket.json")
        path = self.tmp / "blank.json"
        self.guarded("worksheet", state, "--out", path)
        self.guarded("worksheet", state, "--out", path, rc=2)
        draft = load(path)
        self.assertTrue(draft["draft"])
        self.assertTrue(all(v is None for row in draft["observations"]["runs"] for v in row["values"].values()))
        self.guarded("submit", state, "--artifact", path, rc=2)
        self.assertEqual(state, self.session("status"))
        del draft["draft"]
        measured = load(fixture / "observations.json")
        for row, example in zip(draft["observations"]["runs"], measured["runs"], strict=True):
            self.assertEqual(row["id"], example["id"])
            self.assertEqual(set(row["values"]), set(example["values"]))
            row["values"] = example["values"]
        self.assertEqual(draft["observations"], measured)
        result = self.guarded("submit", state, "--artifact", write(path, draft))
        self.assertEqual(result["snapshot"]["stage"], "review")
        self.guarded("worksheet", result, "--out", self.tmp / "old.json", rc=2)

    def test_all_examples_and_controls(self):
        controls = {"loadlens": ("enter", "sequence", ["select", "commit", "enter"]),
                    "prompt-shelf": ("attachmentSwap", "appends", 1),
                    "after-blue": ("jointGood", "value", 2100),
                    "azure-relay": ("portrait", "minHitPx", 43)}
        for project, (case, field, invalid) in controls.items():
            with self.subTest(project=project):
                dest = self.tmp / project
                good = self.kit("demo", dest, "--example", project)
                self.assertEqual(good["snapshot"]["stage"], "review")
                wrong = load(KIT / "examples" / project / "observations.json")
                row = next(r for r in wrong["runs"] if r["id"] == case)
                row["values"][field] = invalid
                start = self.kit("start", self.tmp / ("wrong-" + project), "--example", project)
                result = self.kit("submit", self.tmp / ("wrong-" + project), "--expect",
                                  start["checkpoint"], "--artifact", write(self.tmp / "wrong.json", wrong), rc=1)
                self.assertEqual(result["snapshot"]["stage"], "rework")

    def test_replay_and_receipt_shape(self):
        fixture = KIT / "examples/prompt-shelf"
        state = self.session("start", "--ticket", fixture / "ticket.json")
        values = load(fixture / "observations.json")
        self.guarded("submit", state, "--artifact", fixture / "observations.json", rc=2)
        envelope = {"checkpoint": state["checkpoint"], "observations": values}
        path = self.tmp / "submitted"
        original = values["candidate"]
        values["candidate"] = "f" * 64
        fail = self.guarded("submit", state, "--artifact", write(path, envelope), rc=1)
        self.assertEqual(fail["snapshot"]["stage"], "rework")
        self.guarded("submit", fail, "--artifact", path, rc=2)
        values["candidate"] = original
        envelope["checkpoint"] = fail["checkpoint"]
        ok = self.guarded("submit", fail, "--artifact", write(path, envelope))
        self.assertEqual(ok["snapshot"]["stage"], "review")
        ledger = self.root / "ledger/objects" / ok["snapshot"]["artifact"]
        self.assertEqual(load(ledger), values)

    def test_malformed_cases_are_not_success(self):
        example = KIT / "examples/azure-relay"
        parts = {k: (example / (k + ".json")).read_bytes().decode() for k in ("contract", "candidate")}
        fixture = load(example / "observations.json")
        def check(value):
            question = {"binding": "a" * 64, "target": fixture["target"], "inputs": parts,
                        "artifact": value if type(value) is str else json.dumps(value)}
            ans = json.loads(self.invoke(*PY, KIT / "adapters/observations/check.py",
                                         data=json.dumps(question).encode()).stdout)
            self.assertEqual(ans["binding"], question["binding"])
            return all(test["ok"] for test in ans["checks"])
        self.assertTrue(check(fixture))
        for mutate in (
            lambda v: v.update(extra="skip"),
            lambda v: v.update(contract="b" * 64),
            lambda v: v["target"].update(revision="previous"),
            lambda v: v["runs"].append(v["runs"][0]),
            lambda v: v["runs"].pop(),
            lambda v: v["runs"][0]["values"].update(minHitPx=True),
            lambda v: v["runs"][0]["values"].update(overflow=2),
            lambda v: v["runs"][0]["values"].update(extra=0),
            lambda v: v["runs"][2]["values"].update(notice=1),
            lambda v: v["runs"][4]["values"].update(externalRequests=False),
        ):
            candidate = copy.deepcopy(fixture)
            mutate(candidate)
            self.assertFalse(check(candidate))
        for raw in ('{"a":1,"a":2}', "null", "NaN", "[1]", "{}", "not JSON"):
            self.assertFalse(check(raw))

    def test_edited_candidate_changes_expected_hash(self):
        example = KIT / "examples/loadlens"
        for name in ("candidate", "contract", "ticket"):
            (self.tmp / (name + ".json")).write_bytes((example / (name + ".json")).read_bytes())
        changed = self.tmp / "candidate.json"
        changed.write_bytes(changed.read_bytes() + b"\n")
        state = self.session("start", "--ticket", self.tmp / "ticket.json")
        old = load(example / "observations.json")
        self.assertNotEqual(old["candidate"], hashlib.sha256(changed.read_bytes()).hexdigest())
        path = write(self.tmp / "old.json", {"checkpoint": state["checkpoint"], "observations": old})
        bad = self.guarded("submit", state, "--artifact", path, rc=1)
        self.assertEqual(bad["snapshot"]["stage"], "rework")
