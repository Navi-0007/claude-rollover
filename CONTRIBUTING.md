# Contributing

Thank you for wanting to help. This is a small project; keep changes small too.

## How a change gets in

1. Fork the repository and make a branch.
2. Make your change. Run the tests: `python3 -m unittest discover tests`.
3. Open a pull request against `main` and fill in the template.

Nobody pushes to `main` directly. Every change, also the maintainer's, goes through a pull request with the tests green.

## What is welcome

- Reports and fixes for other systems (macOS, Windows) and other Claude Code versions. Say which version (`claude --version`).
- Cases the script handles badly: a chat it cannot find, a copy that does not open, an alarm that came over.
- Clearer wording in `SKILL.md`, the handoff template or the README.

## Rules for the code

- The script uses the Python standard library only, and stays one file.
- It never changes an existing chat, never sends anything anywhere, and refuses when it would have to guess.
- A fix comes with a test in `tests/` that fails without it.
- Never paste a real chat file, a handoff or an alarm's text into an issue or a test: they hold private things. Build a
  small made-up chat the way `tests/test_rollover.py` does.

## Reporting a security problem

Not in a public issue: see `SECURITY.md`.
