import json
import shlex
import shutil
import sys
import tomllib
import unittest
from support import KIT, PY, Trial, load

PSTACK = KIT / "adapters/pstack.py"
CHECKER = "95363c059b480b7fa88598b4f6a9f839216c9d3f9b5f901a91def10e52558708"


class Extensions(Trial):
    def test_retained_bytes(self):
        self.assertEqual(self.command(KIT / "tools/check_sources.py"), {"workcycle": 50, "fleet": 15})

    def test_explicit_skills_and_roles(self):
        skills = list((KIT / ".agents/skills").glob("*/SKILL.md"))
        self.assertEqual(len(skills), 7)
        for skill in skills:
            first, header, body = skill.read_text("utf-8").split("---", 2)
            self.assertEqual(first, "")
            values = dict(line.split(": ", 1) for line in header.splitlines() if line)
            self.assertEqual(set(values), {"name", "description"})
            self.assertEqual(values["name"], skill.parent.name)
            self.assertTrue(body.strip() and len(values["description"]) < 250)
            policy = (skill.parent / "agents/openai.yaml").read_text("utf-8")
            self.assertIn("allow_implicit_invocation: false", policy)
            self.assertIn("$" + values["name"] + " ", policy)
        roles = list((KIT / ".codex/agents").glob("*.toml"))
        self.assertEqual(len(roles), 5)
        for role in roles:
            spec = tomllib.loads(role.read_text("utf8"))
            self.assertEqual(set(spec), {"name", "description", "developer_instructions", "features"})
            self.assertEqual(role.stem, spec["name"])
            self.assertTrue(all(value is False for value in spec["features"].values()))
        # Local, opt-in settings are allowed. They must stay out of the shared tree.
        ignored = (KIT / ".gitignore").read_text("utf8").splitlines()
        self.assertIn("/.codex/hooks.json", ignored)
        self.assertIn("/.codex/config.toml", ignored)

    def test_config_renders_without_activation(self):
        config = tomllib.loads((KIT / "config/codex.example.toml").read_text("utf8"))
        self.assertEqual(config["agents"]["max_concurrent_threads_per_session"], 3)
        rendered = self.invoke(*PY, KIT / "tools/configure.py", "mcp").stdout.decode()
        doc = tomllib.loads(rendered)["mcp_servers"]["autodev"]
        self.assertFalse(doc["enabled"])
        self.assertEqual(doc["args"], ["-IB", str(KIT / "tools/mcp.py")])
        self.assertEqual(doc["command"], sys.executable)
        self.assertEqual(set(doc["enabled_tools"]), {"catalog", "lesson", "guide", "summary"})
        self.assertEqual(list(self.tmp.iterdir()), [])

    @unittest.skipIf(sys.platform == "win32", "POSIX command example")
    def test_reminder_restricts_inputs(self):
        doc = self.command(KIT / "tools/configure.py", "hook")
        self.assertEqual(set(doc["hooks"]), {"SessionStart"})
        rule = doc["hooks"]["SessionStart"][0]
        args = shlex.split(rule["hooks"][0]["command"])
        self.assertEqual(args, [sys.executable, "-IB", str(KIT / "hooks/session_start.py")])
        for source in ("resume", "compact"):
            args_in = {"hook_event_name": "SessionStart", "source": source, "transcript_path": "IGNORE"}
            output = self.invoke(*args, data=json.dumps(args_in).encode()).stdout
            self.assertNotIn(b"IGNORE", output)
            info = json.loads(output)["hookSpecificOutput"]
            self.assertEqual(set(info), {"hookEventName", "additionalContext"})
        for raw in (b"{}", b"!", b"z"*70000, b'{"hook_event_name":"SessionEnd","source":"resume"}',
                    b'{"hook_event_name":"SessionStart","source":"startup"}'):
            self.assertEqual(self.invoke(*args, data=raw).stdout, b"")
        self.assertFalse(list(self.tmp.iterdir()))

    @unittest.skipIf(sys.platform == "win32" or not shutil.which("git"), "POSIX Git required")
    def test_git_uses_index_and_does_not_echo_values(self):
        hook = KIT / "hooks"
        git = ["git", "-c", "user.name=Test", "-c", "user.email=example@invalid.local",
               "-c", "core.hooksPath=" + str(hook)]
        self.invoke(*git, "init", "--quiet", "-b", "fixture")
        path = self.tmp / "with space.txt"
        synthetic = "gh" + "p_" + ("x" * 32)
        path.write_text(synthetic, encoding="utf8")
        self.invoke(*git, "add", "--", path)
        path.write_text("clean", encoding="utf8")
        stop = self.invoke(*git, "commit", "-m", "blocked", rc=1)
        self.assertNotIn(synthetic.encode(), stop.stderr)
        self.assertIn(b"possible secret", stop.stderr)
        self.invoke(*git, "add", "--", path)
        path.write_text(synthetic, encoding="utf8")
        self.invoke(*git, "commit", "-m", "index is clean")
        self.assertEqual(self.invoke(*git, "show", "HEAD:" + path.name).stdout, b"clean")
        (self.tmp / ".env").write_bytes(b"synthetic")
        self.invoke(*git, "add", "--", ".env")
        bad = self.invoke(*git, "commit", "-m", "blocked path", rc=1)
        self.assertIn(b"private path", bad.stderr)
        self.assertEqual(self.invoke(*git, "rev-list", "--count", "HEAD").stdout.strip(), b"1")

    def test_pstack_stays_optional(self):
        if not PSTACK.exists() or not (KIT / "third_party/pstack").exists():
            self.skipTest("optional pstack omitted")
        self.assertEqual(self.command(PSTACK, "verify")["checker"], CHECKER)
        listing = self.command(PSTACK, "list")
        self.assertEqual(len(listing["names"]), 59)
        self.assertFalse(listing["automatic_execution"])
        self.command(PSTACK, "reference", "../README.md", rc=2)
        self.assertIn("text", self.command(PSTACK, "reference", "architect"))
        active = self.session("demo")
        advice = self.command(PSTACK, "advice", self.root, "--expect", active["checkpoint"])
        self.assertTrue(advice["simulated"])
        self.assertEqual(advice["stage"], "review")
        self.assertTrue(set(advice["references_for_stage"]) <= set(listing["names"]))
        offer = self.command(PSTACK, "checklist", self.root, "--expect", active["checkpoint"])
        self.assertEqual({x["criterion"] for x in offer["items"]}, {"aggregate", "population"})
        self.assertIn(offer["topic"], listing["names"])
        self.assertFalse(offer["grants_authority"])
        self.assertTrue(all(x["observation"] is None for x in offer["items"]))
        self.command(PSTACK, "advice", self.root, "--expect", "0" * 64, rc=2)
        self.command(PSTACK, "check-plan", KIT / "examples/pstack/plan.md", "--trust", "1" * 64, rc=2)
        self.assertEqual(self.session("status"), active)
        copy = self.tmp / "altered"
        for name in ("autodev", "third_party/pstack", "adapters"):
            shutil.copytree(KIT / name, copy / name)
        bad = copy / "third_party/pstack/references.json"
        bad.write_bytes(bad.read_bytes() + b" ")
        self.command(copy / "adapters/pstack.py", "verify", rc=2)
