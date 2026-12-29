#!/usr/bin/env python3
"""rollover: continue a long Claude Code chat in a small copy of itself.

  rollover.py find --token TEXT             which chat holds TEXT (how a chat finds its own file)
  rollover.py inspect [CHAT]                size, summaries, alarms and what a copy would hold
  rollover.py make [CHAT] [options]         write the copy, start it in the background and say where to open it

CHAT is a chat id, a path to its .jsonl file, "newest" (default) or "largest".

Options of make:
  --handoff FILE     the handoff the copy reads first (named in its opening message)
  --title TEXT       the copy's name (default: the old name + "(continued MM-DD HH:MM)")
  --keep-alarms      leave the old chat's alarm records in the copy (default: they are taken out)
  --allow-full       make the copy even when the chat was never summarized
  --alarms-out FILE  write the alarms found (id, schedule, full text) to FILE, readable by you only
  --no-start         only write the copy; do not start it (default: it is started as a background chat, which shows
                     up in the chat list, also on other devices)
  --open             replace this process with the copy (only from a terminal, never from inside a chat)
  --dir FOLDER       the folder the chat belongs to (default: the current folder)

The chat it is made from is never changed. Nothing is sent anywhere.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
import time
import uuid

BOUNDARY = b'"subtype":"compact_boundary"'
TURN_END = b'"subtype":"turn_duration"'
ALARM = b'"subtype":"scheduled_task_fire"'
CARRY = b'"type":"session_cron_carry"'
HEADERS = ("custom-title", "agent-name", "mode", "permission-mode", "session-owner")
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    sys.exit(code)


def home() -> str:
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def projects() -> str:
    return os.path.join(home(), "projects")


def folder_of(directory: str) -> str:
    return os.path.join(projects(), re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(directory)))


def chats_in(folder: str) -> list[str]:
    if not os.path.isdir(folder):
        return []
    return [os.path.join(folder, name) for name in os.listdir(folder) if name.endswith(".jsonl")]


def every_chat() -> list[str]:
    root = projects()
    if not os.path.isdir(root):
        return []
    return [chat for name in os.listdir(root) for chat in chats_in(os.path.join(root, name))]


def tail_holds(path: str, needle: bytes, span: int = 8 << 20) -> bool:
    with open(path, "rb") as chat:
        chat.seek(0, os.SEEK_END)
        chat.seek(max(0, chat.tell() - span))
        return needle in chat.read()


def find(token: str, directory: str) -> str:
    if len(token) < 12:
        fail("The token is too short to be sure. Use at least 12 characters that appear nowhere else.")
    needle = token.encode()
    near = sorted(chats_in(folder_of(directory)), key=os.path.getmtime, reverse=True)
    far = sorted(set(every_chat()) - set(near), key=os.path.getmtime, reverse=True)
    hits = [path for path in near if tail_holds(path, needle)] or [path for path in far if tail_holds(path, needle)]
    if not hits:
        fail("No chat holds that token yet. It is written a moment after the reply that shows it: try once more.", 4)
    if len(hits) > 1:
        fail("More than one chat holds that token:\n  " + "\n  ".join(hits) + "\nMake a new token and try again.", 5)
    return hits[0]


def choose(wanted: str, directory: str) -> str:
    if os.path.isfile(wanted):
        return os.path.abspath(wanted)
    chats = chats_in(folder_of(directory))
    if wanted in ("newest", "largest"):
        if not chats:
            fail(f"No chats are kept for this folder ({os.path.abspath(directory)}). Run it where the chat was started, or name the chat's file.")
        return max(chats, key=os.path.getsize if wanted == "largest" else os.path.getmtime)
    name = wanted.removesuffix(".jsonl")
    if not UUID.match(name):
        fail(f'"{wanted}" is not a chat id, a file, "newest" or "largest".')
    for path in chats + every_chat():
        if os.path.basename(path) == name + ".jsonl":
            return path
    fail(f"There is no chat {name} under {projects()}.")
    return ""


def read(source: str) -> dict:
    kept: list[bytes] = []
    headers: dict[str, dict] = {}
    model = None
    named = re.compile(rb'"model":"([A-Za-z0-9][A-Za-z0-9._:@\[\]-]*)"')
    summaries = broken = 0
    with open(source, "rb") as lines:
        for line in lines:
            if not line.endswith(b"\n"):
                broken += 1
                continue
            if BOUNDARY in line:
                kept, summaries = [], summaries + 1
            kept.append(line)
            if b'"type":"assistant"' in line:
                said = named.search(line)
                model = said.group(1).decode() if said else model
            head = line[:40]
            if any(f'"type":"{kind}"'.encode() in head for kind in HEADERS):
                try:
                    record = json.loads(line)
                    headers[record["type"]] = record
                except (ValueError, KeyError):
                    pass
    ends = [at for at, line in enumerate(kept) if TURN_END in line]
    cut = ends[-1] if ends else settled(kept)
    dropped_tail = len(kept) - cut - 1
    kept = kept[: cut + 1]
    alarms: dict[str, dict] = {}
    for line in kept:
        if ALARM in line:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            alarms[record.get("taskId", "?")] = {"id": record.get("taskId"), "schedule": record.get("cron"), "text": record.get("prompt")}
        if CARRY in line:
            try:
                tasks = json.loads(line).get("attachment", {}).get("tasks") or []
            except ValueError:
                continue
            for task in tasks:
                if isinstance(task, dict):
                    alarms[task.get("id", "?")] = {"id": task.get("id"), "schedule": task.get("cron"), "text": task.get("prompt"),
                                                   "repeats": task.get("recurring")}
    return {"model": model, "kept": kept, "headers": headers, "summaries": summaries, "broken": broken, "has_turn_end": bool(ends),
            "dropped_tail": dropped_tail, "alarms": list(alarms.values())}


def settled(lines: list[bytes]) -> int:
    """The last record after which no tool call is still waiting for its result."""
    waiting: set[str] = set()
    last = 0
    for at, line in enumerate(lines):
        if b'"tool_use"' in line or b'"tool_result"' in line:
            try:
                content = json.loads(line).get("message", {}).get("content")
            except ValueError:
                content = None
            for part in content if isinstance(content, list) else []:
                if isinstance(part, dict) and part.get("type") == "tool_use":
                    waiting.add(part.get("id"))
                if isinstance(part, dict) and part.get("type") == "tool_result":
                    waiting.discard(part.get("tool_use_id"))
        if not waiting:
            last = at
    return last


def without_alarms(lines: list[bytes]) -> tuple[list[bytes], int]:
    """Empty the list of alarms a summary carries, take alarm firings out and join the records around them again."""
    moved: dict[bytes, bytes] = {}
    out: list[bytes] = []
    emptied = 0
    for line in lines:
        if CARRY in line:
            try:
                record = json.loads(line)
                if record.get("attachment", {}).get("tasks"):
                    record["attachment"]["tasks"] = []
                    line = json.dumps(record, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"
                    emptied += 1
            except ValueError:
                pass
        if ALARM in line:
            try:
                record = json.loads(line)
            except ValueError:
                out.append(line)
                continue
            parent = record.get("parentUuid")
            moved[b'"parentUuid":"' + record["uuid"].encode() + b'"'] = (
                b'"parentUuid":null' if parent is None else b'"parentUuid":"' + parent.encode() + b'"')
            continue
        out.append(line)
    if not moved:
        return out, emptied
    joined: list[bytes] = []
    for line in out:
        seen = set()
        while True:
            hit = next((old for old in moved if old in line and old not in seen), None)
            if hit is None:
                break
            seen.add(hit)
            line = line.replace(hit, moved[hit])
        joined.append(line)
    return joined, len(moved) + emptied


def left_behind(source: str) -> list[str]:
    """What the old chat keeps beside its record and a copy does not get."""
    beside = source.removesuffix(".jsonl")
    old = os.path.basename(beside)
    places = [
        (os.path.join(beside, "subagents"), "agents' own records (the copy cannot message those agents)"),
        (os.path.join(beside, "tool-results"), "saved long outputs (the copy still reads them there: do not delete the old chat)"),
        (os.path.join(home(), "file-history", old), "file checkpoints (the copy cannot rewind files to before the move)"),
        (os.path.join(home(), "plans", old + "-drafts"), "plan drafts (name them in the handoff)"),
    ]
    found = []
    for place, meaning in places:
        if os.path.isdir(place) and os.listdir(place):
            found.append(f"{len(os.listdir(place))} {meaning}")
    return found


def size(path: str) -> str:
    return f"{os.path.getsize(path) / 1048576:.1f} MB"


def report(source: str, found: dict) -> None:
    kept_bytes = sum(len(line) for line in found["kept"])
    print(f"Chat:       {os.path.basename(source).removesuffix('.jsonl')}")
    print(f"File:       {source}  ({size(source)})")
    print(f"Name:       {found['headers'].get('custom-title', {}).get('customTitle') or '(none)'}")
    print(f"Summaries:  {found['summaries']}")
    print(f"A copy would hold {kept_bytes / 1048576:.1f} MB in {len(found['kept'])} records.")
    if found["dropped_tail"]:
        print(f"The last {found['dropped_tail']} records belong to a turn that has not finished; a copy leaves them out.")
    if not found["has_turn_end"]:
        print("No finished turn since the last summary; a copy ends at the last point where no tool call was waiting.")
    if found["broken"]:
        print(f"{found['broken']} half-written line(s) are left out.")
    for alarm in found["alarms"]:
        print(f"Alarm:      {alarm['id']}  {alarm['schedule']}")
    if not found["alarms"]:
        print("Alarms:     none seen since the last summary")
    if found["model"]:
        print(f"Model:      {found['model']}")
    for item in left_behind(source):
        print(f"Stays:      {item}")


def had_remote_control(old: str) -> bool:
    """Whether the old chat is running with a link to the user's other devices."""
    folder = os.path.join(home(), "sessions")
    if not os.path.isdir(folder):
        return False
    for name in os.listdir(folder):
        try:
            with open(os.path.join(folder, name)) as live:
                record = json.load(live)
        except (OSError, ValueError):
            continue
        if record.get("sessionId") == old and record.get("bridgeSessionId"):
            return True
    return False


def opening(handoff: str | None, old: str, old_title: str) -> str:
    first = f'Read {handoff} first, completely.' if handoff else "There is no handoff file: say so, and ask what to pick up."
    return (
        f'You are the continuation of the chat "{old_title}" ({old}). That chat has stopped acting and handed its work to you. '
        f"{first} Then: 1. Say in one line that you continue from that chat, then in a few lines what state the work is in and "
        "what you do next. Say nothing more about the move itself unless something about it failed. "
        "2. Alarms: list the ones you carry first and delete every one that came over from the old chat, then set the ones the "
        "handoff lists again, so that none runs twice. "
        "3. Agents and background tasks of the old chat do not belong to you: reach them only as the handoff says. "
        "4. Start nothing the handoff does not name before the user has answered."
    )


def make(args: argparse.Namespace) -> None:
    source = choose(args.chat, args.dir)
    found = read(source)
    old = os.path.basename(source).removesuffix(".jsonl")
    if not found["summaries"] and not args.allow_full:
        report(source, found)
        fail("\nThis chat was never summarized, so a copy would be as large as the chat. Type /compact in it first, "
             "or add --allow-full to copy all of it.", 3)
    if args.handoff and not os.path.isfile(args.handoff):
        fail(f"The handoff {args.handoff} does not exist. Write it first.")
    handoff = os.path.abspath(args.handoff) if args.handoff else None
    lines, taken = (found["kept"], 0) if args.keep_alarms else without_alarms(found["kept"])
    old_title = found["headers"].get("custom-title", {}).get("customTitle") or "Chat"
    base = re.sub(r" \((continued|trimmed) [^)]*\)$", "", old_title)
    title = args.title or base + time.strftime(" (continued %m-%d %H:%M)")
    new = str(uuid.uuid4())
    out: list[bytes] = []
    for kind in HEADERS:
        record = dict(found["headers"].get(kind, {}))
        if not record:
            continue
        if kind == "custom-title":
            record["customTitle"] = title
        if kind == "agent-name":
            record["agentName"] = title
        record["sessionId"] = new
        out.append(json.dumps(record, separators=(",", ":")).encode() + b"\n")
    before, after = f'"sessionId":"{old}"'.encode(), f'"sessionId":"{new}"'.encode()
    for line in lines:
        if b'"type":"custom-title"' in line[:40] or b'"type":"agent-name"' in line[:40]:
            continue
        out.append(line.replace(before, after))
    target = os.path.join(os.path.dirname(source), new + ".jsonl")
    with open(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as copy:
        copy.writelines(out)
    if args.alarms_out:
        try:
            private = os.open(args.alarms_out, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        except FileExistsError:
            os.unlink(target)
            fail(f"{args.alarms_out} exists already. Name a file that does not exist yet; nothing was copied.")
        with open(private, "w") as alarms:
            json.dump(found["alarms"], alarms, indent=1)
    words = opening(handoff, old, old_title)
    command = ["claude", "--name", title, "--resume", new, words]
    print(f"From:    {old}  ({size(source)}), not changed")
    print(f"Copy:    {new}  ({size(target)}), named \"{title}\"")
    print(f"Alarms:  {len(found['alarms'])} found, {'kept in the copy' if args.keep_alarms else f'{taken} record(s) taken out of the copy'}")
    if found["dropped_tail"]:
        print(f"Left out: the last {found['dropped_tail']} records, of a turn that had not finished. The handoff has to cover it.")
    if not found["summaries"]:
        print("Note:    never summarized, so the copy holds all of the chat.")
    folder = (found["kept"] and json.loads(found["kept"][0]).get("cwd")) or os.path.abspath(args.dir)
    print(f"Folder:  {folder}")
    remote = had_remote_control(old)
    by_hand = "  " + " ".join(shlex.quote(part) for part in command) + "\n"
    if args.open:
        if not sys.stdin.isatty():
            fail("--open needs a terminal. Run this yourself, in that folder:\n\n" + by_hand, 6)
        os.execvp("claude", command)
    if args.no_start:
        print("Not started. Open it in a terminal, in that folder:\n\n" + by_hand)
        return
    import subprocess
    started, problem = None, ""
    for with_remote in ([True, False] if remote else [False]):
        start = (["claude", "--bg", "--name", title] + (["--model", found["model"]] if found["model"] else [])
                 + (["--remote-control", title] if with_remote else []) + ["--resume", new, words])
        try:
            started = subprocess.run(start, cwd=folder, capture_output=True, text=True, timeout=120)
            problem = "" if started.returncode == 0 else (started.stderr or started.stdout).strip()[:300]
        except (OSError, subprocess.SubprocessError) as error:
            started, problem = None, str(error)[:300]
        if not problem:
            break
    if problem or started is None:
        print(f"The copy could not be started in the background ({problem}).\nOpen it in a terminal, in that folder:\n\n" + by_hand)
        sys.exit(7)
    print("Started in the background. " + started.stdout.strip()[:400])
    print(f'Where to open it: in the chat list (any device) under "{title}"; in a terminal: claude attach "{title}"')
    if remote:
        print("Remote Control: the old chat could be reached from the user's other devices, so the copy was started "
              + ("with it switched on too." if with_remote else "the same way, but that failed: the user types /remote-control once in the new chat."))
    for item in left_behind(source):
        print(f"Stays with the old chat: {item}")
    print("If it does not appear, open it by hand in that folder:\n\n" + by_hand)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(dest="what", required=True)
    finder = parts.add_parser("find")
    finder.add_argument("--token", required=True)
    looker = parts.add_parser("inspect")
    maker = parts.add_parser("make")
    for part in (looker, maker):
        part.add_argument("chat", nargs="?", default="newest")
    for part in (finder, looker, maker):
        part.add_argument("--dir", default=os.getcwd())
    maker.add_argument("--handoff")
    maker.add_argument("--title")
    maker.add_argument("--alarms-out")
    maker.add_argument("--keep-alarms", action="store_true")
    maker.add_argument("--allow-full", action="store_true")
    maker.add_argument("--open", action="store_true")
    maker.add_argument("--no-start", action="store_true")
    args = parser.parse_args()
    if args.what == "find":
        path = find(args.token, args.dir)
        print(os.path.basename(path).removesuffix(".jsonl"))
        print(path)
    elif args.what == "inspect":
        source = choose(args.chat, args.dir)
        report(source, read(source))
    else:
        make(args)


if __name__ == "__main__":
    main()
