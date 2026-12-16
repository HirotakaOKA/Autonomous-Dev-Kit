"""Read a finite, preloaded set of guides, lessons and an optional summary."""
import re

from .common import KIT, digest, is_sha, load, need, parse, read

GUIDES = {"start": "docs/start.md", "resume": "docs/resume.md", "review": "docs/review.md",
          "incident": "docs/incidents.md", "research": "docs/research.md",
          "team": "docs/team.md", "examples": "docs/examples.md"}
LESSONS = KIT / "knowledge/catalog.json"


def knowledge():
    records = load(LESSONS, 65536)
    need(type(records) is list and 0 < len(records) <= 100, "invalid knowledge count")
    index = {}
    fields = {"id", "state", "origin", "title", "trigger", "test", "limit", "revisit", "evidence"}
    for item in records:
        retired = item["state"] == "retired"
        need(item["state"] in ("active", "retired") and
             set(item) == fields | ({"superseded_by"} if retired else set()), "record shape")
        need(all(isinstance(v, str) and 0 < len(v.strip()) <= 600 for v in item.values()), "record text")
        ident = item["id"]
        need(re.fullmatch("[a-z][a-z0-9-]{0,47}", ident) and ident not in index, "record id")
        # These paths are labels for human verification, never arguments to a tool.
        need(re.fullmatch(r"(?:examples|tools)/[A-Za-z0-9._/-]+", item["evidence"]) and
             ".." not in item["evidence"], "source path")
        index[ident] = item
    for record in index.values():
        if record["state"] == "retired":
            need(index[record["superseded_by"]]["state"] == "active", "no active replacement")
    return index


def public_summary(file, expected):
    need((file is None) == (expected is None), "supply both --summary and --sha256")
    if file is None:
        return {"available": False}
    raw = read(file, 4096)
    need(is_sha(expected) and digest(raw) == expected, "stale or modified summary")
    doc = parse(raw)
    numbers = ("events", "attempt", "jobs", "candidates")
    need(set(doc) == {"format", "checkpoint", "mode", "stage", *numbers}, "unexpected fields")
    need(doc["format"] == "adk.public-summary/1" and is_sha(doc["checkpoint"]), "summary format")
    need(doc["mode"] in ("live", "exercise") and doc["stage"] in {
        "ready", "rework", "review", "approval", "approved", "integrated", "rehearsed", "stopped"
    }, "summary state")
    need(all(type(doc[k]) is int and 0 <= doc[k] < 10**7 for k in numbers), "invalid counters")
    return {"available": True, "frozen": True, **doc}


class Library:
    def __init__(self, file=None, expected=None):
        self.docs = {key: read(KIT / path, 48 << 10).decode("utf-8") for key, path in GUIDES.items()}
        self.notes = knowledge()
        self.summary = public_summary(file, expected)

    def list_tools(self):
        def spec(name, text, options=None):
            prop = {} if options is None else {"id": {"type": "string", "enum": sorted(options)}}
            return {"name": name, "description": text,
                    "inputSchema": {"type": "object", "properties": prop,
                                    "additionalProperties": False, "required": list(prop)},
                    "annotations": {"readOnlyHint": True, "destructiveHint": False,
                                    "idempotentHint": True, "openWorldHint": False}}
        return [spec("catalog", "List available guides and active lessons."),
                spec("guide", "Read a bundled Japanese workflow guide by exact ID.", self.docs),
                spec("lesson", "Read a named lesson. Retired lessons carry a replacement.", self.notes),
                spec("summary", "Read a frozen, restricted summary if one was explicitly supplied.")]

    def call(self, name, args):
        need(type(args) is dict, "invalid arguments")
        if name in ("catalog", "summary"):
            need(not args, "no arguments")
            if name == "summary":
                return self.summary
            return {"guides": sorted(self.docs),
                    "lessons": {k: v["title"] for k, v in self.notes.items() if v["state"] == "active"}}
        need(name in ("guide", "lesson") and set(args) == {"id"} and type(args["id"]) is str, "id required")
        catalog = self.docs if name == "guide" else self.notes
        need(args["id"] in catalog, "unknown id")
        return catalog[args["id"]]
