"""Optional Codex reminder. Never read a transcript or echo fields from stdin."""
import json
import sys


def main():
    data = sys.stdin.buffer.read(65537)
    if len(data) > 65536:
        return
    try:
        event = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return
    if (type(event) is dict and event.get("hook_event_name") == "SessionStart"
            and event.get("source") in ("resume", "compact")):
        text = "作業を再開する前に、案件、基準版、別に保存した照合値、残りの予算を確認してください。"
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                "additionalContext": text}}))


if __name__ == "__main__":
    main()
