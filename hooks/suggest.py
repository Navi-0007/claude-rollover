#!/usr/bin/env python3
"""Tell Claude, when a large chat is opened or summarized, that the user may want /rollover.

The size from which it speaks is ROLLOVER_SUGGEST_MB (default 30); 0 switches it off.
It reads only the size of the chat's file, never its content, and it never fails a session.
"""
import json
import os
import sys


def main() -> None:
    try:
        limit = float(os.environ.get("ROLLOVER_SUGGEST_MB", "30"))
        event = json.load(sys.stdin)
        if limit <= 0 or event.get("source") not in ("resume", "compact"):
            return
        megabytes = os.path.getsize(event["transcript_path"]) / 1048576
    except (OSError, ValueError, KeyError, TypeError):
        return
    if megabytes < limit:
        return
    words = (
        f"This chat's file has grown to {megabytes:.0f} MB, which makes it slow to open and resume. "
        "If you have not said so in this chat yet, tell the user once, in one line at the end of your next reply, "
        "that /rollover continues the work in a small copy of this chat and keeps this one as the record. "
        "Do not start a rollover by yourself and do not repeat the hint."
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": words}}))


if __name__ == "__main__":
    main()
