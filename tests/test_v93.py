"""Integration checks for 9.3. All file operations use disposable directories."""
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api import dispatch
from appinfo import VERSION
import updates


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def call(self, cmd, *args, **kwargs):
        data = dispatch([cmd, str(self.root), *args], **kwargs)
        self.assertTrue(data["success"], data)
        return data["events"]


class HistoryTests(Sandbox):
    def test_select_through_and_stale_id(self):
        first, second = self.root / "eins.jpg", self.root / "zwei.txt"
        first.write_bytes(b"one")
        self.call("sort")
        old = self.call("history")[0]["id"]
        second.write_bytes(b"two")
        self.call("sort")
        rows = self.call("history")
        self.assertEqual([r["sample"] for r in rows], [[second.name], [first.name]])
        self.assertFalse(dispatch(["undo", str(self.root), "--through", old])["success"])
        self.assertFalse(second.exists())
        self.call("undo", "--through", rows[-1]["id"])
        self.assertEqual(first.read_bytes(), b"one")
        self.assertEqual(second.read_bytes(), b"two")
        self.assertEqual(self.call("history"), [])

    def test_conflict_keeps_previous_stage_and_can_retry(self):
        first, second = self.root / "eins.jpg", self.root / "zwei.txt"
        first.write_bytes(b"one")
        self.call("sort")
        second.write_bytes(b"two")
        self.call("sort")
        second.write_bytes(b"keep")
        through = self.call("history")[-1]["id"]
        self.assertFalse(dispatch(["undo", str(self.root), "--through", through])["success"])
        self.assertEqual(second.read_bytes(), b"keep")
        self.assertFalse(first.exists())
        second.unlink()
        self.call("undo", "--through", self.call("history")[-1]["id"])
        self.assertEqual(first.read_bytes(), b"one")
        self.assertEqual(second.read_bytes(), b"two")

    def test_reject_broken_history(self):
        (self.root / ".sortier_log.txt").write_bytes(b"unfinished")
        self.assertFalse(dispatch(["history", str(self.root)])["success"])


@unittest.skipUnless(os.name == "nt", "Windows")
class WindowsTests(Sandbox):
    def test_progress_cancel_and_copy(self):
        from desktop_features import progress_text
        self.assertIn("25 %", progress_text(1, 4, 10))
        self.assertIn("0:30", progress_text(1, 4, 10))
        for name in ("a.jpg", "b.jpg", "c.jpg"):
            (self.root / name).write_bytes(b"original")
        stop = self.root / ".stop"
        calls = []
        def progress(n, total):
            calls.append((n, total))
            if n == 1:
                stop.touch()
        result = dispatch(["sort", str(self.root)], progress=progress, stop=stop)
        self.assertEqual(result["exit_code"], 130)
        self.assertEqual(calls, [(0, 3), (1, 3)])
        self.assertEqual(self.call("history")[0]["count"], 1)
        self.call("undo")
        self.call("sort", "--copy", "--report")
        self.assertEqual(len(list(self.root.glob("*.jpg"))), 3)
        self.assertEqual(len(list((self.root / "Bilder").glob("*.jpg"))), 3)
        self.assertEqual(self.call("history"), [])
        self.assertTrue(list(self.root.glob("sortier_bericht*.html")))

    def test_worker(self):
        old = self.root / "alt.txt"
        old.write_text("old")
        self.call("automation-start", "--interval", "1")
        try:
            self.assertFalse(dispatch(["automation-start", str(self.root)])["success"])
            self.call("automation-pause")
            self.assertEqual(self.call("automation-status")[0]["status"], "paused")
            new = self.root / "neu.txt"
            new.write_text("new")
            partial = self.root / "Bild.jpg.crdownload"
            partial.write_bytes(b"partial")
            time.sleep(2.2)
            self.assertTrue(new.is_file())
            self.call("automation-resume")
            end = time.monotonic() + 10
            while new.is_file() and time.monotonic() < end:
                time.sleep(.2)
            self.assertEqual((self.root / "Dokumente" / new.name).read_text(), "new")
            self.assertTrue(old.is_file())
            time.sleep(1.5)  # Let the watcher observe the source disappearing before undo.
            self.call("automation-pause")
            self.assertTrue(partial.is_file())
            self.call("undo")
            complete = partial.with_suffix("")
            partial.rename(complete)
            self.call("automation-resume")
            end = time.monotonic() + 10
            while complete.is_file() and time.monotonic() < end:
                time.sleep(.2)
            self.assertTrue((self.root / "Bilder" / complete.name).is_file())
            self.assertEqual(new.read_text(), "new")
            new.write_text("edited after undo")
            end = time.monotonic() + 10
            while new.is_file() and time.monotonic() < end:
                time.sleep(.2)
            self.assertEqual((self.root / "Dokumente" / new.name).read_text(), "edited after undo")
        finally:
            self.call("automation-stop")
        self.assertEqual(self.call("automation-status")[0]["status"], "stopped")

    def test_daily_schedule(self):
        self.assertFalse(dispatch(["automation-start", str(self.root), "--daily", "24:00"])["success"])
        name = "Termin.txt"
        (self.root / name).write_text("ok")
        partial = self.root / "Video.mp4.part"
        partial.write_text("pending")
        # Avoid a real minute boundary between the launch and the worker's first poll.
        if datetime.now().second >= 56:
            time.sleep(4)
        self.call("automation-start", "--daily", datetime.now().strftime("%H:%M"))
        try:
            end = time.monotonic() + 10
            while (self.root / name).exists() and time.monotonic() < end:
                time.sleep(.2)
            self.assertEqual((self.root / "Dokumente" / name).read_text(), "ok")
            self.assertTrue(partial.is_file())
        finally:
            self.call("automation-stop")


class UpdateTests(Sandbox):
    def test_only_new_stable_releases(self):
        for tag in ("v" + VERSION, "v1.0.0", "v99.1.1-alpha", "../99.0.0"):
            self.assertIsNone(updates.candidate({"tag_name": tag}))
        for key in ("draft", "prerelease"):
            self.assertIsNone(updates.candidate({"tag_name": "v99.0.0", key: True}))
        self.assertNotIn("digest", updates.candidate({"tag_name": "v99.0.0"}))

    def test_disable_and_daily_cache(self):
        with patch.object(updates, "SETTINGS", self.root / "prefs.json"), patch.object(updates, "urlopen") as request:
            updates.set_automatic(False)
            self.assertIsNone(updates.check())
            request.assert_not_called()
            request.return_value = io.BytesIO(json.dumps({"tag_name": "v99.1.0"}).encode())
            self.assertEqual(updates.check(manual=True)["tag"], "v99.1.0")
            updates.set_automatic(True)
            self.assertIsNone(updates.check())
            request.assert_called_once()

    def test_verify_download_before_opening(self):
        content = b"fixture"
        asset = {"name": "Datei-Sortierer-99.0.0-Setup.exe",
                 "digest": "sha256:" + hashlib.sha256(content).hexdigest()}
        release = updates.candidate({"tag_name": "v99.0.0", "assets": [asset]})
        with patch.object(updates, "PREFERENCES", self.root), patch.object(updates, "urlopen") as request:
            for data in (b"tampered", content):
                response = io.BytesIO(data)
                response.geturl = lambda: "https://github.com/download"
                request.return_value = response
                if data == content:
                    self.assertEqual(updates.download(release).read_bytes(), content)
                else:
                    with self.assertRaises(ValueError):
                        updates.download(release)
                    self.assertFalse(list(self.root.rglob("*.exe")))


if __name__ == "__main__":
    unittest.main()
