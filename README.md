<p align="center">
  <img src="docs/icon.png" width="128" alt="Rollover icon: a large striped circle with an arrow to a small one">
</p>

<h1 align="center">Rollover</h1>

<p align="center">
  <b>Continue a very long Claude Code chat in a small, fast copy of itself, without losing the thread.</b>
</p>

<p align="center">
  <a href="https://github.com/Navi-0007/claude-rollover/actions/workflows/tests.yml"><img src="https://github.com/Navi-0007/claude-rollover/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B-blue.svg" alt="Python 3.9 or newer">
  <img src="https://img.shields.io/badge/dependencies-none-brightgreen.svg" alt="no dependencies">
</p>

A chat that runs for days keeps every old record in one file. Claude only reads what came after the last summary
(auto-compact), but the file keeps growing, to hundreds of megabytes, and opening, resuming and listing the chat gets slow.
`/rollover` moves the work into a new chat that holds only the last summary and what followed.

In the run this was built for, a **476 MB** chat became a **1.4 MB** one that answered twelve of twelve questions about the
work from memory.

<p align="center">
  <img src="docs/how-it-works.svg" width="820" alt="The old chat keeps everything in one file; after a rollover there is the unchanged old chat, a handoff file and a small new chat">
</p>

> **Good to know.** It relies on how Claude Code stores chats on disk today, which is not a documented format and may
> change. Read [Limits](#limits) before you depend on it.

## What it looks like

Claude runs one script; this is its real output from a demo chat (shortened):

<p align="center"><img src="docs/rollover-run.png" width="820" alt="Terminal output of the rollover: sizes, alarms taken out, started in the background, where to open it"></p>

The new chat's first reply, from that same run:

> I continue from the "Refactor billing module" chat. The handoff says the work is finished [...]
> Alarms: CronList showed no jobs, so there was nothing from the old chat to delete. I set the one the handoff lists,
> `0 9 * * 1-5` with the "Morning check" prompt [...]

When a chat of 30 MB or more is reopened or summarized, Claude mentions the skill once (here the limit was lowered for the
picture):

<p align="center"><img src="docs/reminder.png" width="820" alt="Claude's reply ends with one line saying the chat has grown and /rollover can continue the work in a small copy"></p>

## What it does

1. **Finds the chat's own file** with a one-time token, so it cannot pick another chat in the same folder.
2. **Writes a handoff** from a fixed template: who does what, the state of the work, your decisions in your own words,
   questions still open, next steps, alarms, running machines, traps.
3. **Hands over alarms cleanly.** A summary carries the chat's scheduled tasks into whatever opens that file. The copy gets
   them taken out, sets them again from the handoff, and the old chat deletes its own, so no alarm runs in two chats.
4. **Writes the copy**: from the last summary to the last point where no tool call was waiting. The old chat is never changed.
5. **Starts the copy in the background** under the old name plus "(continued MM-DD HH:MM)", with Remote Control switched on
   if the old chat had it, and tells you where to open it.
6. **The old chat stops acting** and stays as the full record.

The reminder's size is set with `ROLLOVER_SUGGEST_MB` (default 30); `0` switches it off. It never starts a rollover by
itself.

## Install

In Claude Code:

```
/plugin marketplace add Navi-0007/claude-rollover
/plugin install rollover@claude-rollover
```

Or by hand: copy `skills/rollover` to `~/.claude/skills/rollover` (all projects) or `<project>/.claude/skills/rollover`.

Needs Python 3.9 or newer. No packages, no network.

## Use

In the long chat, type `/rollover`, or just say "this chat is too long, continue in a new one".

Then open the new chat from your chat list (it is named like the old one, with "(continued ...)"), or in a terminal with the
`claude attach` line the old chat shows you.

Without a chat, from a terminal in the chat's folder:

```
python3 skills/rollover/scripts/rollover.py inspect largest
python3 skills/rollover/scripts/rollover.py make largest --handoff notes.md --open
```

| Command | What it does |
|---|---|
| `find --token TEXT` | Which chat holds TEXT (how a chat finds its own file) |
| `inspect [CHAT]` | Size, number of summaries, alarms, what a copy would hold |
| `make [CHAT]` | Write the copy and start it in the background |
| `make ... --no-start` | Only write the copy and print the command that opens it |
| `make ... --open` | Open the copy in this terminal instead |
| `make ... --keep-alarms` | Leave the alarms in the copy (you then have them twice: not advised) |
| `make ... --allow-full` | Copy a chat that was never summarized, whole |

`CHAT` is a chat id, a path to its `.jsonl` file, `newest` or `largest`.

## What is tested, and what is not

Tested on Claude Code 2.1.358, Linux:

- size: a 476 MB chat became a 1.4 MB one, every record readable;
- alarms: a copy made without stripping carried the alarm, a copy made with stripping carried none;
- two whole runs. A real working chat: the copy started in the background, read the handoff, set its alarm again and
  answered 12 of 12 questions about the work correctly without opening a file. A test chat: the copy came up under its
  name, with the old chat's model and with Remote Control on, carried no alarm, set the handoff's alarm again and knew what
  the old chat had been told;
- the reminder: spoke in a real chat above the size limit, stayed quiet below it;
- awkward inputs (never summarized, cut off mid-turn, a half-written last line, a wrong id, a missing handoff), in
  `tests/`.

Not tested yet:

- a whole rollover on macOS and Windows (the script's tests run there on every change; a real chat was not rolled over there);
- other versions of Claude Code;
- installing through `/plugin marketplace add` on a fresh machine.

## Limits

- **Not an official format.** If a later Claude Code changes its chat files, the script may stop finding summaries. It only
  reads, it never edits an existing chat, and it refuses to guess when it finds no summary.
- **Agents and background tasks stay with the old chat.** Wait for them, or have them write their results to a file the
  handoff names.
- **The turn that does the rollover is not in the copy.** The handoff covers it.
- **Only one chat should act.** If you open an old copy later, it believes it is the one in charge. Close copies you do not use.
- **A folder Claude Code does not trust yet.** The copy cannot be started in the background there; the script says so and
  prints the one command to open it yourself.
- **A handoff may hold private things** (machine names, decisions). The skill keeps it out of your repository by default and
  never writes passwords or keys into it, but read it before you share it.

## Privacy

The script reads and writes only inside Claude Code's own folder on your computer (`~/.claude`, or `CLAUDE_CONFIG_DIR`) and
the handoff file you name. It sends nothing anywhere.

## What travels and what stays

| Travels to the new chat | Stays with the old chat |
|---|---|
| The last summary and everything after it | Agents it started and their records |
| Name, permission mode, model | Other chats' "tell me when you are done" notices |
| Remote Control, if the old chat had it | Long outputs saved to files (still readable in place) |
| Alarms, set again from the handoff | The chat's temporary folder, task list, plan drafts |
| Memory and project instructions (any chat reads them) | File checkpoints, "always allow" answers |

The script lists what exists for your chat, and the handoff template has a section for it.

## Contributing

Ideas, reports from other systems and fixes are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Changes come in through
pull requests; nobody pushes to `main` directly. Security problems: [SECURITY.md](SECURITY.md).

## Tests

```
python3 -m unittest discover tests
```

## License

MIT. See `LICENSE`.
