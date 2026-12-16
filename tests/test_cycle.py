import hashlib
import shutil
from support import Trial, KIT, WC, load, write

DATA = WC / "examples/table"
BRIEF = WC / "examples/scope"


class LocalCycle(Trial):
    def test_empty_target_and_rework(self):
        self.assertEqual(self.kit("doctor")["core"], "Workcycle 2.0.1")
        self.root.mkdir()
        a = self.session("start", "--example", "data")
        self.assertEqual(a["snapshot"]["stage"], "ready")
        self.session("start", "--example", "data", rc=2)
        self.guarded("form", a, "--out", self.tmp / "early", rc=2)
        b = self.guarded("submit", a, "--artifact", DATA / "initial.json", rc=1)
        self.assertEqual(b["snapshot"]["stage"], "rework")
        self.guarded("resume", a, rc=2)
        self.guarded("submit", a, "--artifact", DATA / "checked.json", rc=2)
        self.assertEqual(self.guarded("resume", b, rc=1), b)
        c = self.guarded("submit", b, "--artifact", DATA / "checked.json", "--actor", "shift")
        self.assertEqual(c["snapshot"]["attempt"], 2)
        self.assertEqual(c["snapshot"]["stage"], "review")
        self.assertEqual(self.guarded("resume", c), c)
        wrong = self.tmp / "different"
        other = self.kit("demo", wrong)
        self.assertNotEqual(other["checkpoint"], c["checkpoint"])
        self.kit("resume", wrong, "--expect", c["checkpoint"], rc=2)
        self.guarded("submit", c, "--artifact", DATA / "checked.json", rc=2)

    def test_stopping_limit(self):
        a = self.session("start", "--example", "data")
        for _ in range(3):
            a = self.guarded("submit", a, "--artifact", DATA / "initial.json", rc=1)
        self.assertEqual(a["snapshot"]["stage"], "stopped")
        self.guarded("submit", a, "--artifact", DATA / "checked.json", rc=2)

    def test_anchored_return_and_stale_note(self):
        a = self.session("demo", "--example", "brief")
        self.assertEqual(a["snapshot"]["stage"], "review")
        blank = self.tmp / "blank.json"
        self.guarded("form", a, "--out", blank)
        self.guarded("form", a, "--out", blank, rc=2)
        note = self.tmp / "findings.json"
        form = load(blank)
        form["checks"] = {
            "form": {"ok": True, "reason": "箇条書きと参照記号を照合。",
                     "artifact": {"line": 2, "quote": "[A:1]"},
                     "sources": [{"input": "A", "line": 2, "quote": "毎日"}]},
            "evidence": {"ok": False, "reason": "西回廊は通常営業。両回廊の閉鎖とする範囲が誤り。",
                         "artifact": {"line": 3, "quote": "両回廊とも"},
                         "sources": [{"input": "B", "line": 3, "quote": "西回廊の営業時間は通常どおり"}]}}
        write(note, form)
        args = ["--verdict", "return", "--note", note, "--actor"]
        self.guarded("review", a, *args, "maker", rc=2)
        self.command(WC / "cycle.py", "--root", self.root / "ledger", "review", "passage",
                     "--on", a["snapshot"]["head"], *args, "maker", rc=2)
        form["checks"]["evidence"]["sources"][0]["line"] = 2
        write(note, form)
        self.guarded("review", a, *args, "audit", rc=2)
        form["checks"]["evidence"]["sources"][0]["line"] = 3
        write(note, form)
        b = self.guarded("review", a, *args, "audit", rc=1)
        c = self.guarded("submit", b, "--artifact", BRIEF / "revised.md")
        self.guarded("review", c, *args, "audit", rc=2)
        self.guarded("form", c, "--out", self.tmp / "fresh.json")
        fresh = load(self.tmp / "fresh.json")
        fresh["checks"] = form["checks"]
        fresh["checks"]["evidence"].update(ok=True, reason="東だけ閉鎖。西は通常営業。",
                                             artifact={"line": 3, "quote": "西回廊は通常どおり"})
        write(note, fresh)
        done = self.guarded("review", c, "--actor", "audit", "--note", note, "--verdict", "accept")
        self.assertEqual(done["snapshot"]["stage"], "approval")
        self.assertEqual(done["snapshot"]["mode"], "exercise")
        self.guarded("review", done, *args, "audit", rc=2)

    def test_corruption_and_different_engine(self):
        state = self.session("demo")
        ledger = self.root / "ledger"
        obj = ledger / "objects" / state["snapshot"]["artifact"]
        original = obj.read_bytes()
        obj.write_bytes(original + b" ")
        self.guarded("resume", state, rc=2)
        obj.write_bytes(original)
        self.guarded("resume", state)
        project = ledger / "project.json"
        doc = load(project)
        doc["engine"]["version"] = "1.0.0"
        write(project, doc)
        self.session("status", rc=2)

    def test_moved_copy_preserves_receipt(self):
        state = self.session("demo")
        copied = self.tmp / "移転後"
        shutil.copytree(self.root, copied)
        clone = self.kit("resume", copied, "--expect", state["checkpoint"])
        self.assertEqual(clone, state)
        self.guarded("export", state, "--out", self.root / "ledger/other.json", rc=2)
        output = self.tmp / "public.json"
        digest = self.guarded("export", state, "--out", output)["sha256"]
        self.assertEqual(digest, hashlib.sha256(output.read_bytes()).hexdigest())
        self.assertFalse(set(load(output)) & {"artifact", "workspace", "item", "path", "author", "ticket"})
        self.guarded("export", state, "--out", output, rc=2)

    def test_ticket_trust_and_pinning(self):
        self.session("start", "--ticket", DATA / "ticket.json", rc=2)
        self.assertFalse((self.root / "ledger").exists())
        spec = load(DATA / "ticket.json")
        spec.update(adapter="rogue@1", review="anchored/1")
        path = write(self.tmp / "ticket.json", spec)
        self.session("start", "--ticket", path, rc=2)
        spec["adapter"] = "totals@1"
        write(path, spec)
        rows = self.tmp / "values.csv"
        rows.write_bytes((DATA / "values.csv").read_bytes())
        bound = self.session("start", "--ticket", path)
        self.assertEqual(bound["snapshot"]["mode"], "live")
        rows.write_text("not part of this run", encoding="utf8")
        checked = self.guarded("submit", bound, "--artifact", DATA / "checked.json")
        self.assertEqual(checked["snapshot"]["stage"], "review")
        # The original copy is frozen at lock time. Exercise approval cannot bypass a live decision.
        self.command(WC / "cycle.py", "--root", self.root / "ledger", "approve",
                     "weekly", "--on", checked["snapshot"]["head"], "--simulate", "--actor", "lead",
                     "--note", DATA / "checked.json", rc=2)

    def test_hardlinks_and_symlinks(self):
        state = self.session("start", "--example", "data")
        safe = self.tmp / "real"
        safe.write_bytes((DATA / "checked.json").read_bytes())
        try:
            (self.tmp / "alias").symlink_to(safe)
            (self.tmp / "other").hardlink_to(safe)
        except OSError:
            self.skipTest("link creation unavailable")
        self.guarded("submit", state, "--artifact", safe, rc=2)
        (self.tmp / "other").unlink()
        self.guarded("submit", state, "--artifact", self.tmp / "alias", rc=2)
        sub = self.tmp / "folder"
        sub.mkdir()
        link = self.tmp / "shortcut"
        link.symlink_to(sub, target_is_directory=True)
        self.guarded("submit", state, "--artifact", link / ".." / safe.name, rc=2)
        self.guarded("resume", state)

    def test_no_pstack_needed(self):
        kit = self.tmp / "Core only"
        kit.mkdir()
        for name in ("autodev", "tools", "adapters"):
            shutil.copytree(KIT / name, kit / name)
        shutil.copyfile(KIT / "kit.py", kit / "kit.py")
        self.assertFalse((kit / "third_party/pstack").exists())
        self.command(kit / "kit.py", "doctor")
        self.assertEqual(self.command(kit / "kit.py", "demo", self.root)["snapshot"]["stage"], "review")
        core = kit / "tools/workcycle/cycle.py"
        core.write_bytes(core.read_bytes() + b"\n")
        self.command(kit / "kit.py", "doctor", rc=2)
        self.command(kit / "kit.py", "status", self.root, rc=2)

    def test_no_nonempty_target(self):
        self.root.mkdir()
        own = self.root / "own.txt"
        own.write_bytes(b"keep")
        self.session("demo", rc=2)
        self.assertEqual(own.read_bytes(), b"keep")
        self.assertEqual(list(self.root.iterdir()), [own])
        self.kit("start", KIT / "unsafe", "--example", "data", rc=2)
        self.assertFalse((KIT / "unsafe").exists())
