"""Native Windows sorting, without a shell or additional runtime."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from datetime import datetime
import hashlib
from html import escape
import os
from pathlib import Path
import shutil
import tempfile

from appinfo import ROOT, PREFERENCES, config_path
import history
from intelligent import CATEGORY_RE, iter_files, load_categories, is_link

MONTHS = ("Januar", "Februar", "Maerz", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember")


def settings_dir(root):
    key = hashlib.sha256(os.path.normcase(str(root)).encode()).hexdigest()
    directory = PREFERENCES / "jobs" / key
    directory.mkdir(parents=True, exist_ok=True)
    return directory


@contextmanager
def lock(root, name="sort"):
    """A Windows byte-range lock is released even after a crash."""
    import msvcrt
    with (settings_dir(root) / (name + ".lock")).open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise BlockingIOError("Dieser Ordner wird bereits verarbeitet.") from exc
        yield


def categories(options):
    path = options.config or config_path()
    if options.profile:
        if not CATEGORY_RE.fullmatch(options.profile):
            raise ValueError("Ungültiges Profil.")
        path = ROOT / "profile" / (options.profile + ".txt")
    return load_categories(path)


def signature(path):
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def target(root, path, category, reserved):
    folder = history.contained(root, root / category)
    if path.parent == folder:
        return None
    candidate = folder / path.name
    i = 0
    while candidate in reserved or candidate.exists() or is_link(candidate):
        i += 1
        candidate = folder / f"{path.stem}_{i}{path.suffix}"
    reserved.add(candidate)
    return candidate


def plan(root, options, selected=None, changes=None):
    if selected is not None:
        files = ((Path(row["source"]), row["category"]) for row in selected)
    else:
        lookup = {ext: name for name, exts in categories(options).items() for ext in exts}

        def classify(path):
            if options.date:
                stat = path.stat()
                stamp = datetime.fromtimestamp(getattr(stat, "st_birthtime", stat.st_ctime))
                return f"{stamp.year}/{MONTHS[stamp.month - 1]}"
            return lookup.get(path.suffix.lower().lstrip("."), "Sonstiges")

        sources = changes if changes is not None else iter_files(root, options.recursive, options.ignore)
        files = ((p, classify(p)) for p in sources)
    jobs, reserved = [], set()
    for path, category in files:
        history.contained(root, path)
        destination = target(root, path, category, reserved)
        if destination is None:
            continue
        stamp = signature(path)
        if changes is not None and changes[path] != stamp:
            continue
        jobs.append((path, destination, category, stamp))
    return jobs


def copy_new(source, destination, expected):
    fd, filename = tempfile.mkstemp(prefix=".kopie-", dir=destination.parent)
    os.close(fd)
    tmp = Path(filename)
    try:
        shutil.copyfile(source, tmp)
        shutil.copystat(source, tmp)
        if signature(source) != expected or tmp.stat().st_size != expected[2]:
            raise ValueError("Die Quelldatei wurde beim Kopieren geändert.")
        tmp.rename(destination)
    finally:
        if tmp.exists():
            tmp.chmod(0o600)
            tmp.unlink()


def move_recorded(source, destination, journal, date):
    # Flush the intended move first. On an ordinary rename failure remove
    # only the current record, keeping earlier moves recoverable.
    offset = journal.tell()
    try:
        journal.write(history.encode(source, destination, date))
        journal.flush()
        os.fsync(journal.fileno())
        source.rename(destination)
    except (ValueError, OSError):
        journal.truncate(offset)
        journal.seek(offset)
        raise


def report(root, events):
    path = root / datetime.now().strftime("sortier_bericht_%Y%m%d_%H%M%S_%f.html")
    with path.open("x", encoding="utf-8") as file:
        file.write('<!doctype html><meta charset="utf-8"><title>Sortierbericht</title>'
                   '<style>body{font:16px Segoe UI;margin:3rem;color:#153342}'
                   'td,th{padding:.6rem;text-align:left;border-bottom:1px solid #ddd}</style>'
                   '<h1>Sortierbericht</h1><table><tr><th>Quelle</th><th>Ziel</th><th>Status</th></tr>')
        for item in events:
            if item["event"] == "move":
                values = (item["source"], item["destination"], item.get("message", item["status"]))
                file.write("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in values) + "</tr>")
        file.write("</table>")
    return {"event": "report", "status": "ok", "message": str(path)}


def sort(options, selected=None, progress=None, stop=None, changes=None, expected_hash=None, snapshot=None):
    root = Path(options.folder).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Ordner nicht gefunden.")
    jobs = plan(root, options, selected, changes)
    if selected is not None and expected_hash:
        from api import intelligent_plan_hash
        if intelligent_plan_hash(snapshot) != expected_hash:
            raise ValueError("Die Auswahl wurde geändert. Bitte erneut analysieren.")
    events = []
    preview = options.command == "preview"
    code = 0
    if progress:
        progress(0, len(jobs))
    with (nullcontext() if preview else lock(root)):
        journal = None
        if jobs and not preview and not options.copy:
            for path in history.paths(root):
                history.checked(path)
            pending = history.checked(history.pending(root))
            if pending.exists():
                if pending.stat().st_size:
                    raise ValueError("Offener Sortierlauf. Bitte zuerst den Verlauf prüfen.")
                pending.unlink()
            journal = pending.open("xb")
        try:
            date = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            for number, (src, dest, category, stamp) in enumerate(jobs, 1):
                if stop and stop.exists():
                    code = 130
                    break
                event = dict(event="preview" if preview else "move", source=str(src),
                             destination=str(dest), category=category, status="planned")
                if not preview:
                    try:
                        history.contained(root, src)
                        history.contained(root, dest)
                        if not src.is_file() or signature(src) != stamp:
                            raise ValueError("Die Quelldatei hat sich geändert.")
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        history.contained(root, dest)
                        if options.copy:
                            copy_new(src, dest, stamp)
                        else:
                            move_recorded(src, dest, journal, date)
                        event["status"] = "ok"
                    except (OSError, ValueError) as exc:
                        event.update(status="error", message=str(exc))
                        code = 1
                events.append(event)
                if progress:
                    progress(number, len(jobs))
        finally:
            if journal:
                journal.close()
                history.commit(root)
        if not preview and options.report and code != 130:
            try:
                events.append(report(root, events))
            except OSError as exc:
                events.append(dict(event="report", status="error", message=str(exc)))
                code = 1
    count = sum(e["event"] in ("move", "preview") and e["status"] != "error" for e in events)
    status = "cancelled" if code == 130 else "error" if code else "ok"
    events.append(dict(event="summary", status=status, message=f"{count} von {len(jobs)} Dateien"))
    if options.notify and not preview:
        import winsound
        winsound.MessageBeep()
    return code, events
