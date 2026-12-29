"""Run with: python3 -m unittest discover tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "skills", "rollover", "scripts", "rollover.py")
OLD = "11111111-2222-3333-4444-555555555555"


def line(**record):
    record.setdefault("sessionId", OLD)
    return json.dumps(record, separators=(",", ":")) + "\n"


class Rollover(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.folder = os.path.join(self.home.name, "projects", "-x-y")
        os.makedirs(self.folder)
        self.chat = os.path.join(self.folder, OLD + ".jsonl")

    def tearDown(self):
        self.home.cleanup()

    def write(self, *lines, tail=""):
        with open(self.chat, "w") as chat:
            chat.writelines(lines)
            chat.write(tail)

    def run_script(self, *args):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.home.name)
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env)

    def copies(self):
        return [name for name in os.listdir(self.folder) if not name.startswith(OLD)]

    def summarized(self):
        return [
            line(type="custom-title", customTitle="Long"),
            line(type="user", uuid="a", parentUuid=None, message={"role": "user", "content": "old words"}),
            line(type="system", subtype="compact_boundary", uuid="b", parentUuid=None, cwd=self.home.name),
            line(type="attachment", uuid="c", parentUuid="b",
                 attachment={"type": "session_cron_carry", "tasks": [{"id": "t1", "cron": "* * * * *", "prompt": "wake"}]}),
            line(type="system", subtype="scheduled_task_fire", uuid="d", parentUuid="c", taskId="t1", cron="* * * * *", prompt="wake"),
            line(type="user", uuid="e", parentUuid="d", message={"role": "user", "content": "new words"}),
            line(type="system", subtype="turn_duration", uuid="f", parentUuid="e"),
            line(type="assistant", uuid="g", parentUuid="f",
                 message={"role": "assistant", "content": [{"type": "tool_use", "id": "x", "name": "Bash", "input": {}}]}),
        ]

    def test_a_copy_starts_at_the_last_summary_and_ends_at_the_last_finished_turn(self):
        self.write(*self.summarized())
        done = self.run_script("make", OLD, "--no-start")
        self.assertEqual(done.returncode, 0, done.stderr)
        (copy,) = self.copies()
        text = open(os.path.join(self.folder, copy)).read()
        self.assertNotIn("old words", text)
        self.assertIn("new words", text)
        self.assertNotIn("tool_use", text)
        self.assertNotIn(OLD, text)
        self.assertIn("Long (continued ", text)

    def test_alarms_are_taken_out_and_the_records_around_them_joined(self):
        self.write(*self.summarized())
        self.run_script("make", OLD, "--no-start")
        (copy,) = self.copies()
        records = [json.loads(row) for row in open(os.path.join(self.folder, copy))]
        self.assertFalse([r for r in records if r.get("subtype") == "scheduled_task_fire"])
        carry = next(r for r in records if r.get("attachment", {}).get("type") == "session_cron_carry")
        self.assertEqual(carry["attachment"]["tasks"], [])
        self.assertEqual(next(r for r in records if r.get("uuid") == "e")["parentUuid"], "c")

    def test_keep_alarms_leaves_them(self):
        self.write(*self.summarized())
        self.run_script("make", OLD, "--no-start", "--keep-alarms")
        (copy,) = self.copies()
        self.assertIn("scheduled_task_fire", open(os.path.join(self.folder, copy)).read())

    def test_the_old_chat_is_never_changed(self):
        self.write(*self.summarized())
        before = open(self.chat, "rb").read()
        self.run_script("make", OLD, "--no-start")
        self.assertEqual(before, open(self.chat, "rb").read())

    def test_a_chat_that_was_never_summarized_is_refused(self):
        self.write(line(type="user", uuid="a", parentUuid=None, message={"role": "user", "content": "hi"}))
        done = self.run_script("make", OLD, "--no-start")
        self.assertEqual(done.returncode, 3)
        self.assertEqual(self.copies(), [])

    def test_a_half_written_last_line_is_left_out(self):
        self.write(*self.summarized()[:7], tail='{"type":"user","uu')
        done = self.run_script("make", OLD, "--no-start")
        self.assertEqual(done.returncode, 0, done.stderr)
        (copy,) = self.copies()
        for row in open(os.path.join(self.folder, copy)):
            json.loads(row)

    def test_the_alarms_file_is_private_and_never_written_over(self):
        self.write(*self.summarized())
        out = os.path.join(self.home.name, "alarms.json")
        self.run_script("make", OLD, "--no-start", "--alarms-out", out)
        self.assertEqual(json.load(open(out))[0]["text"], "wake")
        if os.name == "posix":
            self.assertEqual(os.stat(out).st_mode & 0o777, 0o600)
        count = len(self.copies())
        again = self.run_script("make", OLD, "--no-start", "--alarms-out", out)
        self.assertNotEqual(again.returncode, 0)
        self.assertEqual(len(self.copies()), count)

    def test_find_needs_a_token_that_is_there(self):
        self.write(*self.summarized(), line(type="user", uuid="z", parentUuid="g", message={"role": "user", "content": "rollover-abcdef0123456789"}))
        found = self.run_script("find", "--token", "rollover-abcdef0123456789", "--dir", "/x/y")
        self.assertEqual(found.stdout.split()[0], OLD)
        self.assertEqual(self.run_script("find", "--token", "rollover-not-there-000000").returncode, 4)
        self.assertEqual(self.run_script("find", "--token", "short").returncode, 1)


if __name__ == "__main__":
    unittest.main()
