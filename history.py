"""Read the existing three-field, NUL-separated undo journals on both platforms."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import tempfile

from intelligent import is_link


def paths(root):
    current = root / ".sortier_log.txt"
    return [current, *(root / f"{current.name}.undo.{i}" for i in range(1, 10))]


def pending(root):
    return root / ".sortier_log.txt.pending"


def checked(path):
    if is_link(path) or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1)):
        raise ValueError(f"Unzulässige Protokolldatei: {path.name}")
    return path


def native_path(value):
    if os.name == "nt" and re.match(r"^/[a-zA-Z]/", value):
        value = value[1] + ":" + value[2:]
    return Path(value)


def contained(root: Path, path: Path):
    # Reject relative paths and link components before following any journal entry.
    if not path.is_absolute() or path == root or not path.is_relative_to(root):
        raise ValueError(f"Pfad liegt außerhalb des gewählten Ordners: {path}")
    current = root
    for part in path.relative_to(root).parts:
        current /= part
        if part.startswith(".") or is_link(current) or (os.name == "nt" and ":" in part):
            raise ValueError(f"Unzulässiger Pfad: {path}")
    if path.resolve() != path:
        raise ValueError(f"Geänderter Pfad: {path}")
    return path


def read(root, journal):
    data = checked(journal).read_bytes()
    fields = data.split(b"\0")
    if fields.pop() or len(fields) % 3 or not all(fields):
        raise ValueError(f"Unvollständiges Protokoll: {journal.name}")
    records = []
    for i in range(0, len(fields), 3):
        original, destination, date = (field.decode("utf-8") for field in fields[i:i+3])
        records.append((contained(root, native_path(original)),
                        contained(root, native_path(destination)), date))
    return records, data


def history(root):
    events = []
    digest = hashlib.sha256()
    for path in [pending(root), *paths(root)]:
        if not checked(path).is_file() or not path.stat().st_size:
            continue
        records, data = read(root, path)
        digest.update(hashlib.sha256(data).digest())
        events.append({"event": "history", "status": "ok", "id": digest.hexdigest(),
                       "date": records[0][2], "count": len(records),
                       "sample": [src.name for src, _, _ in records[:3]],
                       "pending": path == pending(root)})
    return events


def stages(root, through=None):
    if not through:
        return 1
    for number, entry in enumerate(history(root), 1):
        if entry["id"] == through:
            return number
    raise ValueError("Der Verlauf hat sich geändert. Bitte öffne ihn erneut.")


def encode(original, destination, date):
    def as_text(path):
        value = path.as_posix()
        if os.name == "nt" and re.match(r"^[A-Za-z]:/", value):
            return "/" + value[0].lower() + value[2:]
        return value

    return f"{as_text(original)}\0{as_text(destination)}\0{date}\0".encode("utf-8")


def commit(root):
    new = checked(pending(root))
    if not new.exists() or not new.stat().st_size:
        new.unlink(missing_ok=True)
        return
    slots = [checked(path) for path in paths(root)]
    for older, newer in reversed(list(zip(slots, slots[1:]))):
        if older.exists():
            older.replace(newer)
    new.replace(slots[0])


def undo_once(root, progress=None):
    slots = [checked(path) for path in paths(root)]
    running = checked(pending(root))
    active = running if running.is_file() and running.stat().st_size else slots[0]
    if not active.is_file():
        return 0, [{"event": "summary", "status": "ok", "message": "Kein Eintrag vorhanden."}]
    records, _ = read(root, active)
    failed, events = [], []
    for index, (original, current, date) in enumerate(reversed(records), 1):
        event = {"event": "undo", "source": str(original), "destination": str(current)}
        try:
            contained(root, current)
            contained(root, original)
            if original.exists() or not current.is_file():
                raise FileExistsError("Original belegt oder sortierte Datei fehlt.")
            # Windows rename fails if the destination has appeared in the meantime.
            current.rename(original)
            event["status"] = "ok"
        except (ValueError, OSError) as exc:
            failed.append((original, current, date))
            event.update(status="conflict", message=str(exc))
        events.append(event)
        if progress:
            progress(index, len(records))
    if failed:
        if len(failed) != len(records):
            with tempfile.NamedTemporaryFile(dir=root, prefix=".retry-", delete=False) as tmp:
                tmp.writelines(encode(*r) for r in reversed(failed))
                tmp.flush()
                os.fsync(tmp.fileno())
            Path(tmp.name).replace(active)
        return 1, events
    active.unlink()
    if active == slots[0]:
        for older, newer in zip(slots, slots[1:]):
            if not newer.exists():
                break
            newer.rename(older)
    return 0, events
