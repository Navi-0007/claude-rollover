---
name: rollover
description: Continue a long Claude Code chat in a small, fast copy of itself without losing the thread - writes a detailed handoff, hands over alarms and agents cleanly, makes a trimmed copy of the chat from its last summary, and gives the command that opens it. Use this whenever the user says the chat is too long, too big, slow, laggy or expensive, mentions hundreds of MB, asks to "start a new chat but keep the context", "trim", "roll over", "hand off", "continue in a fresh chat", or asks how to keep working after many auto-compacts - even if they never say "rollover".
---

# Rollover

A chat that runs for days keeps every old record in one file. Claude only *reads* what came after the last summary, but the file
itself grows to hundreds of megabytes, which makes opening, resuming and listing the chat slow. A rollover moves the work into a
new chat that holds only the last summary and what followed, so it behaves like the old one and weighs a few megabytes.

What makes a rollover safe is not the trimming. It is that **exactly one chat acts afterwards**. A copy inherits the old chat's
identity: its instructions, its role, and (unless they are taken out) its alarms. Two chats that both believe they are "the one"
will both answer alarms, both message the same agents and both write status notes. Every step below exists to prevent that.

The script is `scripts/rollover.py` (Python 3.9+, no packages). It never changes the old chat and sends nothing anywhere.

## The steps

Do them in order. Tell the user what you are doing in a line or two as you go; they are probably waiting on other work.

### 1. Find your own chat

Do not guess "the newest file": other chats, agents and copies write to the same folder. Print a token that exists nowhere else,
then look for it:

```
python3 <skill>/scripts/rollover.py find --token "rollover-<16 random characters>"
python3 <skill>/scripts/rollover.py inspect <chat id>
```

The token only has to appear in a command you ran; the first call usually finds it. `inspect` shows the size, how many times the
chat was summarized, the alarms it carries and how much a copy would hold.

If it says the chat was **never summarized**, a copy would be as large as the chat. Ask the user to type `/compact` and run the
skill again afterwards. (You cannot type it for them.)

### 2. Choose the moment

A copy holds the chat up to its last finished turn; this turn, the one doing the rollover, is not in it. So everything that
matters from now on has to be in the handoff, and the best moment is a quiet one:

- Agents and background tasks have reported, or the handoff says exactly what still runs and how to reach its result (a branch,
  a file, a log), because the copy cannot receive their notifications.
- Nothing is half-done in the working tree without a note saying so. Commit or describe it.
- Tools and scripts that live in a temporary or per-chat folder are moved somewhere lasting, and the handoff names the new place.

If the moment is bad (an agent mid-task, a long test running), say so and offer to do it when they finish. Do not stall work for
a rollover.

### 3. Write the handoff

Read `references/handoff-template.md` and fill every section. Put the file somewhere lasting and private that the user already
uses for such notes (a memory or notes folder); if there is none, use `~/.claude/handoffs/<date>-<short name>.md`. Do not put it
in a repository unless the user asks: handoffs often hold names of machines and private decisions.

Write for a reader who has the summary but not this turn, and who must not ask the user anything the old chat already knew.
The parts people lose most often:

- **The user's own words** for approvals and decisions, with the question they answered. A paraphrased "yes" is not an approval
  the next chat can rely on.
- **Asked and not answered.** Otherwise the new chat either asks again or, worse, assumes.
- **One-time approvals that are used up**, so they are not used twice.
- **Alarms, with their full text and schedule**, taken from `--alarms-out` (step 5), not from memory.
- **Who else is working** (other chats, agents) and how each is reached, and what they were last told.

Never write secrets (passwords, keys, tokens) into the handoff; write where they are kept.

### 4. Hand over the alarms

A summary carries the chat's alarms into whatever opens that file, and the script takes them out of the copy so that no alarm
runs in two chats. That leaves a short moment where the old chat still has them:

- Keep your own alarms until the copy has started (step 5 says so), then delete them. If you delete first and the start
  fails, nothing wakes anybody.
- The copy sets them again from the handoff as its first act. Its opening message tells it to.

### 5. Make the copy, which starts it

```
python3 <skill>/scripts/rollover.py make <chat id> --no-start --alarms-out <a private file>
```

Run it once with `--no-start` only to get the alarms' full text: paste it into the handoff, delete that file and the unused
copy it wrote. Then run it for real:

```
python3 <skill>/scripts/rollover.py make <chat id> --handoff <handoff file>
```

This writes the copy and starts it as a background chat with an opening message that names the handoff. It prints the sizes,
the copy's name, and where to open it. `--title` names the copy; without it the old name gets "(continued MM-DD HH:MM)".
If the start fails it prints one command for the user to run in a terminal instead; nothing is lost.

### 6. Tell the user where to open it, and stop acting

Say the copy's name and the two places it can be opened: the chat list (on any of their devices) and, in a terminal,
`claude attach "<name>"`. One sentence about what they will find: the new chat has read the handoff and reported the state.

If the old chat had Remote Control (the user could reach it from a phone or the web), the script starts the copy with it
switched on as well, and says so. Pass on what it printed. Only if it says that failed does the user have to type
`/remote-control` once in the new chat; a chat cannot type that for itself.

Once the copy has started, delete your own alarms (step 4). From here the old chat only answers questions about the rollover.
When a notification arrives, do not act on it: reply in one line that the work has moved. Rename nothing and delete nothing;
the old chat stays as the full record.

## What travels and what does not

The copy gets the last summary and what followed, the chat's name, its permission mode, its model, Remote Control if the old
chat had it, and (through the handoff) its alarms. Memory and project instructions are read by any chat in the folder anyway.

These stay with the old chat. `inspect` and `make` list the ones that exist; the handoff has to cover what matters:

| Stays behind | What to do |
|---|---|
| Agents the old chat started, and their records | Wait for them, or have them write results to a file; the copy cannot message them |
| Background tasks and notifications aimed at the old chat (another chat's "tell me when you are done") | Tell those chats the new name; say in the handoff what was still expected |
| Long outputs saved to files | Nothing: the copy reads them where they are, which is why the old chat must not be deleted |
| The chat's own temporary folder (scripts, tools written during the work) | Move what is still needed to a lasting place and name it in the handoff |
| The task list | Write the open tasks into "Next steps" |
| Plan drafts | Name their files in the handoff |
| File checkpoints (rewind) | Commit before the move; the copy cannot rewind to before it |
| "Always allow" answers given during the chat, folders added during the chat | The user gives them again when asked |
| Pasted pictures and files | Save the ones still needed somewhere lasting |

## Cases worth knowing

| Case | What to do |
|---|---|
| Never summarized | Ask for `/compact` first, or `--allow-full` if they only want a renamed copy |
| No finished turn since the last summary | Fine: the copy ends where no tool call was waiting; the script says how much it left out |
| The user wants to run it themselves, outside a chat | `rollover.py make largest --handoff FILE --open` in the chat's folder opens the copy in that terminal |
| The background start fails (older Claude Code, no `--bg`) | Give the user the printed `claude --resume ...` command and the folder |
| Several chats in the folder | Always use the token; never "newest" from inside a chat |
| A copy was opened from the chat list instead of the command | It has no opening message. The first thing to tell it: "you are the continuation; read `<handoff>`" |
| The copy was a test | Say so in its very first message, let it do nothing, delete its file afterwards |
| The old chat ran agents | Their results reach only the old chat. Wait for them, or have them write results to a file the handoff names |
| A second rollover later | Same steps; the copy's name replaces its old "(continued ...)" ending |
| Windows or macOS | Same commands; chats live under `~/.claude/projects` (or `CLAUDE_CONFIG_DIR`) |
| A newer Claude Code changed its files | The script reads the file as lines of JSON and only relies on three record kinds. If `inspect` shows 0 summaries on a chat that clearly was summarized, stop and tell the user rather than copying everything |

## What to tell the user at the end

Three things, briefly: the sizes (old and new), the copy's name and where to open it, and anything that did **not** travel (running
agents, tasks, the unfinished turn) with where the handoff covers it. Do not claim the new chat "remembers everything": it has
the last summary, what followed, and the handoff - the same that the old chat itself was reading.
