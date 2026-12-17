"""Integration checks with real Python and Bash, isolated from the user's files."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import api


class SortTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.folder = self.base / "Büro mit Leerzeichen"
        self.folder.mkdir()

    def call(self, action, *options, ok=True):
        result = subprocess.run(
            [sys.executable, str(ROOT / "api.py"), action, str(self.folder), *options],
            encoding="utf-8", capture_output=True, timeout=30)
        data = json.loads(result.stdout)
        self.assertEqual(data["success"], ok, data)
        self.assertEqual(result.returncode == 0, ok, data)
        return data["events"]

    def cli(self, *args, ok=True):
        result = subprocess.run(
            [api._find_bash(), api._to_bash_path(str(api.ENGINE)), *args],
            cwd=self.base, encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(result.returncode == 0, ok, result)
        return result.stdout

    def test_selected_copy_and_move_with_unicode(self):
        photo = self.folder / "Grüße 📷.JPG"
        photo.write_bytes(b"one")
        other = self.folder / "other.pdf"
        other.write_bytes(b"other")
        preview = self.call("intelligent-preview")
        options = ["--confirm", "--plan-hash", preview[-1]["plan_hash"], "--select", str(photo)]
        self.call("intelligent-sort", *options, "--copy")
        dest = self.folder / "Bilder" / photo.name
        self.assertEqual(dest.read_bytes(), photo.read_bytes())
        self.assertFalse((self.folder / ".sortier_log.txt").exists())
        self.call("intelligent-sort", *options)
        self.assertFalse(photo.exists())
        self.assertEqual(other.read_bytes(), b"other")
        self.assertEqual((dest.parent / "Grüße 📷_1.JPG").read_bytes(), b"one")
        self.call("undo")
        self.assertEqual(photo.read_bytes(), dest.read_bytes())

    def test_recursive_repeat_preserves_history_and_metadata(self):
        for name in (".git/index", ".cache/a.png", ".secret.txt", "log.tmp",
                     ".datei-sortierer/automation.json", "Bilder/done.jpg"):
            path = self.folder / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"keep")
        source = self.folder / "nested/file.jpg"
        source.parent.mkdir()
        source.write_bytes(b"image")
        before = set(self.folder.rglob("*"))
        preview = self.call("intelligent-preview", "--recursive")
        self.assertEqual([e["source"] for e in preview[:-1]], [str(source)])
        self.call("sort", "--recursive")
        self.assertEqual(self.call("intelligent-preview", "--recursive")[-1]["count"], 0)
        self.assertFalse([e for e in self.call("sort", "--recursive") if e["event"] == "move"])
        self.call("undo")
        self.assertEqual(before, set(self.folder.rglob("*")))
        self.assertEqual(source.read_bytes(), b"image")

    def test_collisions_preview_and_actual_destinations_match(self):
        for directory in ("Bilder", "one", "two"):
            path = self.folder / directory
            path.mkdir()
            (path / "same.png").write_text(directory)
        preview = self.call("preview", "--recursive")
        planned = {e["source"]: e["destination"] for e in preview if e["event"] == "preview"}
        self.assertEqual(len(set(planned.values())), 2)
        actual = self.call("sort", "--recursive")
        self.assertEqual(planned, {e["source"]: e["destination"] for e in actual if e["event"] == "move"})
        self.assertEqual((self.folder / "Bilder/same.png").read_text(), "Bilder")
        self.call("undo")
        for directory in ("one", "two"):
            self.assertEqual((self.folder / directory / "same.png").read_text(), directory)

    def test_classification_rules_and_crlf(self):
        self.call("intelligent-rule-add", "--source", "mime", "--pattern", "image/jpeg",
                  "--category", "Bilder")
        self.call("intelligent-rule-add", "--source", "filename_token", "--pattern", "bill",
                  "--category", "Dokumente")
        (self.folder / "BILL_007.xyz").touch()
        self.assertEqual(self.call("intelligent-preview")[0]["category"], "Dokumente")
        config = self.base / "config.txt"
        config.write_bytes(b"Text=TXT\r\nFotos=JPG")
        (self.folder / "test.jpg").touch()
        self.call("sort", "--config", str(config))
        self.assertTrue((self.folder / "Fotos/test.jpg").is_file())
        self.call("undo")
        config.write_bytes(b"First=jpg\nOther=JPG")
        self.call("sort", "--config", str(config), ok=False)
        self.call("intelligent-preview", "--config", str(config), ok=False)
        self.assertTrue((self.folder / "test.jpg").exists())

    def test_dry_run_and_invalid_options(self):
        photo = self.folder / "a.jpg"
        photo.touch()
        for option in ("--dryrun", "--ignore", "--config", "--intelligent-plan"):
            self.cli(self.folder.name, option, ok=False)
        self.cli("--ordner", self.folder.name, "--bericht", "--dry-run")
        self.assertEqual(list(self.folder.iterdir()), [photo])
        self.cli("--ordner", self.folder.name, "missing", "--dry-run", ok=False)
        self.cli(self.folder.name)
        self.cli(self.folder.name, "--dry-run", "--undo", ok=False)
        self.assertFalse(photo.exists())
        self.call("undo")
        self.assertTrue(photo.exists())

    def test_incomplete_journal_and_outside_paths_are_retained(self):
        journal = self.folder / ".sortier_log.txt"
        outside = self.base / "outside.txt"
        outside.write_text("unchanged")
        source = self.folder / "source.txt"
        destination = self.folder / "moved.txt"
        destination.touch()
        def record(a, b):
            return b"\0".join([api._to_bash_path(str(a)).encode(),
                               api._to_bash_path(str(b)).encode(), b"date"])
        for entry in (record(source, destination), record(source, outside) + b"\0",
                      record(source, self.folder / ".." / outside.name) + b"\0"):
            journal.write_bytes(entry)
            self.call("undo", ok=False)
            self.assertEqual(journal.read_bytes(), entry)
            self.assertFalse(source.exists())
        self.assertEqual(outside.read_text(), "unchanged")
        self.assertTrue(destination.is_file())

    def test_report_failure_still_returns_one_json_response(self):
        (self.folder / "a.txt").touch()
        (self.folder / ".datei-sortierer/intelligent-report.json").mkdir(parents=True)
        events = self.call("intelligent-sort", "--confirm", ok=False)
        self.assertEqual(events[-1]["event"], "report")
        self.assertTrue(any(e["event"] == "move" for e in events))
        self.call("undo")

    def test_automation_never_probes_another_folder_or_windows_pid(self):
        with patch.object(api.os, "kill") as kill:
            state = {"pid": 42, "folder": str(self.base)}
            self.assertIsNone(api.watch_pid(state, str(self.folder)))
            with patch.object(sys, "platform", "win32"):
                self.assertFalse(api.pid_alive(42))
            kill.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX filenames and links")
    def test_symlinks_and_control_characters(self):
        dest = self.folder / "Bilder"
        dest.mkdir()
        (dest / "a.jpg").symlink_to(self.base / "absent")
        (self.folder / "a.jpg").touch()
        special = self.folder / "test\x01\u2028\n.txt"
        special.touch()
        events = self.call("sort")
        self.assertIn(str(special), [e.get("source") for e in events])
        self.assertTrue((dest / "a.jpg").is_symlink())
        self.assertTrue((dest / "a_1.jpg").is_file())
        self.call("undo")
        self.assertTrue(special.is_file())
        (self.folder / ".datei-sortierer").symlink_to(self.base)
        self.call("intelligent-sort", "--confirm", ok=False)
        self.assertFalse((self.base / "intelligent-report.json").exists())


if __name__ == "__main__":
    unittest.main()
