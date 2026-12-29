# Changes

## 0.1.0
- First release: `/rollover` writes a handoff, makes a small copy of the chat from its last summary, takes the alarms out of
  the copy, starts it in the background (same name, model and Remote Control) and says where to open it.
- A reminder when a chat of 30 MB or more is reopened or summarized (`ROLLOVER_SUGGEST_MB`).
- Tests for the script, run on Linux, macOS and Windows.
