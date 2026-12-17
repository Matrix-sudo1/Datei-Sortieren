"""Per-user Windows background worker controlled by local files, never by PID."""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import uuid

from appinfo import FROZEN, ROOT
from intelligent import iter_files, write_json
from windows_engine import categories, lock, settings_dir, signature, sort


def snapshot(root, options):
    result = {}
    for path in iter_files(root, options.recursive, options.ignore):
        if path.suffix.lower() in {".crdownload", ".part", ".partial", ".download"}:
            continue
        try:
            result[path] = signature(path)
        except FileNotFoundError:
            continue
    return result


def active(root):
    try:
        with lock(root, "watch"):
            return False
    except BlockingIOError:
        return True


def read(path):
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Ungültiger Automationsstatus.")
    return data


def remember_undo(root, events):
    """Tell the active watcher which exact versions were intentionally restored.

    The caller holds the folder's sort lock. A subsequent edit is still a change.
    """
    if not active(root):
        return
    directory = settings_dir(root)
    config = read(directory / "options.json")
    if config["options"].get("daily"):
        return
    path = directory / "restored.json"
    entries = read(path)
    for event in events:
        if event["status"] == "ok":
            source = Path(event["source"])
            try:
                entries[str(source)] = signature(source)
            except FileNotFoundError:
                continue
    if entries:
        write_json(path, entries)


def control(ns):
    root = Path(ns.folder).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Bitte einen Ordner auswählen.")
    directory = settings_dir(root)
    with lock(root, "control"):
        state = directory / "status.json"
        request = directory / "command.json"
        current = read(state)
        running = active(root)
        action = ns.command.removeprefix("automation-")
        if action == "status":
            if running:
                return current
            return {"status": "stopped", "message": current.get("error", "Überwachung beendet.")}
        if action == "start":
            if running:
                raise ValueError("Für diesen Ordner läuft bereits eine Automation.")
            if not 1 <= ns.interval <= 86400:
                raise ValueError("Das Intervall muss zwischen 1 und 86400 Sekunden liegen.")
            categories(ns)
            if ns.ignore and not Path(ns.ignore).is_file():
                raise ValueError("Die Ignorier-Liste fehlt.")
            options = vars(ns).copy()
            options.update(command="sort", folder=str(root), report=False)
            for key in ("config", "ignore"):
                if options[key]:
                    options[key] = str(Path(options[key]).resolve())
            token = uuid.uuid4().hex
            (directory / "restored.json").unlink(missing_ok=True)
            write_json(directory / "options.json", {"token": token, "options": options})
        else:
            if not running:
                raise ValueError("Für diesen Ordner läuft keine Automation.")
            token = current["token"]
        number = uuid.uuid4().hex
        desired = {"start": "running", "resume": "running", "pause": "paused", "stop": "stopped"}[action]
        write_json(request, {"token": token, "id": number, "status": desired})
        proc = None
        if action == "start":
            cmd = ([sys.executable, "--watch-worker"] if FROZEN
                   else [sys.executable, str(ROOT / "windows_watch.py")])
            env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
            proc = subprocess.Popen([*cmd, str(root), token], env=env, cwd=directory,
                                    creationflags=subprocess.CREATE_NO_WINDOW,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
            # Keep the process handle alive until exit without blocking the GUI or CLI.
            threading.Thread(target=proc.wait, daemon=True).start()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            reply = read(state)
            if reply.get("id") == number:
                if reply.get("error"):
                    raise ValueError(reply["error"])
                if desired != "stopped" or not active(root):
                    return reply
            if proc and proc.poll() is not None:
                raise ValueError("Der Hintergrundprozess konnte nicht starten.")
            time.sleep(.1)
        if proc:
            write_json(request, {"token": token, "id": number, "status": "stopped"})
        raise ValueError("Keine Bestätigung erhalten. Bitte den Status prüfen.")


def worker(folder, token):
    root = Path(folder).resolve(strict=True)
    directory = settings_dir(root)
    with lock(root, "watch"):
        config = read(directory / "options.json")
        if config.get("token") != token or config["options"]["folder"] != str(root):
            return 1
        options = SimpleNamespace(**config["options"])
        state = directory / "status.json"
        command = directory / "command.json"
        reply = dict(token=token, folder=str(root), pid=os.getpid(), processed=0)
        try:
            reply["id"] = read(command)["id"]
            known = {} if options.daily else snapshot(root, options)
            previous = known.copy()
            restored = directory / "restored.json"
            next_scan = time.monotonic() + options.interval
            last_day = None
            reply["id"] = None
            while True:
                order = read(command)
                if order.get("token") != token or not root.is_dir():
                    return 0
                if order["id"] != reply["id"]:
                    mode = f"Täglich um {options.daily} Uhr" if options.daily else "Ordnerüberwachung"
                    reply.update(id=order["id"], status=order["status"], message=mode)
                    write_json(state, reply)
                if order["status"] == "stopped":
                    return 0
                if order["status"] != "running":
                    time.sleep(.25)
                    continue
                now = datetime.now()
                if options.daily:
                    if last_day == now.date() or now.strftime("%H:%M") != options.daily:
                        time.sleep(.5)
                        continue
                    last_day = now.date()
                    changes = snapshot(root, options)
                else:
                    if time.monotonic() < next_scan:
                        time.sleep(.25)
                        continue
                    next_scan = time.monotonic() + options.interval
                    if restored.exists():
                        try:
                            with lock(root):
                                known.update((Path(name), tuple(sig)) for name, sig in read(restored).items())
                                restored.unlink(missing_ok=True)
                        except BlockingIOError:
                            continue
                    current = snapshot(root, options)
                    # Only process files unchanged across two consecutive scans.
                    changes = {p: sig for p, sig in current.items()
                               if known.get(p) != sig and previous.get(p) == sig}
                    previous = current
                    known = {p: sig for p, sig in known.items() if p in current}
                    if not changes:
                        continue
                try:
                    code, events = sort(options, changes=changes)
                except BlockingIOError:
                    last_day = None
                    time.sleep(.5)
                    continue
                if code:
                    raise ValueError(next((e["message"] for e in events if e["status"] == "error"),
                                          "Sortierung fehlgeschlagen."))
                if not options.daily:
                    known.update(changes)
                reply["processed"] += sum(e["event"] == "move" for e in events)
                reply["last_run"] = now.isoformat(timespec="seconds")
                write_json(state, reply)
        except (OSError, ValueError, KeyError) as exc:
            reply.update(status="stopped", error=str(exc))
            write_json(state, reply)
            return 1


if __name__ == "__main__":
    sys.exit(worker(*sys.argv[1:]))
