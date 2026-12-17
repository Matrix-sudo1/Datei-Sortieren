#!/usr/bin/env python3
"""Stable JSON adapter for Datei-Sortierer.

The GUI and command line share the same command dispatcher. Windows uses
native filesystem operations, while Linux and macOS use the Bash engine.
"""
from __future__ import annotations

import argparse
import re
import json
import hashlib
from datetime import datetime, timezone
import os
import subprocess
import sys
import shutil
from pathlib import Path
import signal
import time
from appinfo import config_path as default_config
import history

from intelligent import (
    CATEGORY_RE, MAX_CONFIG_SIZE, add_learning_rule, classify_folder, is_link,
    load_categories, load_learning_rules, read_config, remove_learning_rule,
    rules_path, set_learning_rule_enabled, state_directory, write_json,
)

API_VERSION = "1"
ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "datei_sortieren.sh"

def save_config(path: str, content: str) -> tuple[list[dict], list[str]]:
    if len(content.encode("utf-8")) > MAX_CONFIG_SIZE:
        raise ValueError("config content is too large")
    target = Path(path).expanduser()
    if target.is_symlink():
        raise ValueError(f"refusing to replace symlink: {target}")
    parent = target.parent
    if not parent.is_dir():
        raise ValueError(f"config directory not found: {parent}")

    import tempfile
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        categories, errors = read_config(str(tmp))
        if errors:
            return categories, errors
        os.replace(tmp, target)
        try:
            dir_fd = os.open(parent, os.O_DIRECTORY)
        except (AttributeError, OSError):
            dir_fd = None
        if dir_fd is not None:
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        return categories, []
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


class JsonArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that keeps API failures machine-readable."""

    def error(self, message: str) -> None:
        raise ValueError(message)


def json_response(success: bool, exit_code: int, events: list[dict]) -> dict:
    return {
        "api_version": API_VERSION,
        "success": success,
        "exit_code": exit_code,
        "events": events,
    }


def parse_events(stdout: str) -> list[dict]:
    events = []
    for line in stdout.split("\n"):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and "event" in value:
            events.append(value)
    return events


def _find_bash() -> str | None:
    """Return a usable Bash executable on Windows and POSIX systems."""
    if os.name == "nt":
        for candidate in (
            r"C:\Program Files\Git\bin\bash.exe",
            r"C:\Program Files (x86)\Git\bin\bash.exe",
        ):
            if os.path.isfile(candidate):
                return candidate
    return shutil.which("bash")


def _to_bash_path(value: str) -> str:
    """Convert native Windows paths to paths understood by Git Bash."""
    if os.name != "nt":
        return value
    value = os.path.expanduser(value)
    # Git Bash accepts /c/... for C:\... and //server/share for UNC paths.
    if re.match(r"^[A-Za-z]:[\\/]", value):
        drive = value[0].lower()
        rest = value[2:].replace("\\", "/").lstrip("/")
        return f"/{drive}/{rest}"
    if value.startswith("\\\\"):
        return "//" + value.lstrip("\\").replace("\\", "/")
    return value.replace("\\", "/")


def _engine_command(args: list[str]) -> list[str] | None:
    """Build one consistent Bash command for all API engine operations."""
    bash = _find_bash()
    if not bash:
        return None

    converted: list[str] = []
    path_value_flags = {"--config", "--ignore", "--intelligent-plan"}
    previous_flag = None
    for value in args:
        if previous_flag in path_value_flags or not converted:
            converted.append(_to_bash_path(value))
        else:
            converted.append(value)
        previous_flag = value if value in path_value_flags else None

    return [bash, _to_bash_path(str(ENGINE)), *converted, "--json"]


def run_engine(args: list[str], stop=None) -> dict:
    code, events = engine_result(args, stop)
    return json_response(code == 0, code, events)


def engine_result(args: list[str], stop=None) -> tuple[int, list[dict]]:
    if not ENGINE.is_file():
        return 127, [{"event": "error", "status": "error", "message": f"Engine not found: {ENGINE}"}]

    command = _engine_command(args)
    if command is None:
        return 126, [{"event": "error", "status": "error",
                      "message": "Bash/Git Bash wurde nicht gefunden. Bitte Git for Windows installieren."}]

    try:
        proc = subprocess.run(
            command,
            env=dict(os.environ, DATEI_SORTIERER_STOP=str(stop)) if stop else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        return 126, [{"event": "error", "status": "error", "message": str(exc)}]

    events = parse_events(proc.stdout)
    if not events and proc.returncode != 0:
        events = [{
            "event": "error",
            "status": "error",
            "message": proc.stdout.strip() or "Sortier-Engine fehlgeschlagen.",
        }]

    return proc.returncode, events


AUTOMATION_STATE = "automation.json"


def automation_paths(folder: str) -> tuple[Path, Path]:
    state_dir = state_directory(folder)
    return state_dir, state_dir / AUTOMATION_STATE


def read_state(path: Path) -> dict | None:
    if is_link(path):
        raise ValueError(f"invalid state path: {path}")
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def pid_alive(pid: int) -> bool:
    # os.kill(pid, 0) can terminate a process on Windows.
    if sys.platform != "linux" or not 0 < pid <= 2**31 - 1:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def automation_process_matches(pid: int, folder: str) -> bool:
    """Fail closed unless the PID still belongs to our watch command."""
    if sys.platform != "linux" or pid <= 0:
        return False
    proc_cmdline = Path(f"/proc/{pid}/cmdline")
    try:
        raw = proc_cmdline.read_bytes()
    except OSError:
        return False
    argv = [part.decode("utf-8", errors="replace") for part in raw.split(b"\x00") if part]
    if not argv:
        return False
    root = str(Path(folder).expanduser().resolve())
    engine = str(ENGINE.resolve())
    bash_engine = _to_bash_path(engine)
    return (
        len(argv) >= 4
        and argv[1] in (engine, bash_engine)
        and argv[2] in (root, _to_bash_path(root))
        and argv[3] == "--watch"
        and Path(argv[0]).name == "bash"
    )


def watch_pid(state: dict, folder: str) -> int | None:
    pid = state.get("pid")
    if type(pid) is not int or state.get("folder") != str(Path(folder).expanduser().resolve()):
        return None
    if pid_alive(pid) and automation_process_matches(pid, folder):
        return pid
    return None


def automation_status(folder: str) -> dict:
    _, state_path = automation_paths(folder)
    state = read_state(state_path)
    if not state:
        return {"status": "stopped", "message": "no automation state"}

    pid = watch_pid(state, folder)
    if pid is None:
        try:
            state_path.unlink()
        except FileNotFoundError:
            pass
        return {"status": "stopped", "message": "automation process is not the expected watch process"}

    return {
        "status": state.get("status", "running"),
        "pid": pid,
        "folder": state.get("folder"),
        "options": state.get("options", {}),
        "started_at": state.get("started_at"),
    }


def automation_start(folder: str, options: dict) -> tuple[bool, dict]:
    _, state_path = automation_paths(folder)
    current = automation_status(folder)
    if current.get("status") in {"running", "paused"}:
        return False, current

    if options.get("profile"):
        if not CATEGORY_RE.fullmatch(options["profile"]):
            raise ValueError("invalid profile name")
        load_categories(ROOT / "profile" / f"{options['profile']}.txt")
    if options.get("config"):
        load_categories(options["config"])
    if options.get("ignore") and not Path(options["ignore"]).is_file():
        raise ValueError("ignore file not found")

    root = str(Path(folder).expanduser().resolve())
    args = [root, "--watch"]
    if options.get("recursive"):
        args.append("--unterordner")
    if options.get("date"):
        args.append("--nach-datum")
    if options.get("copy"):
        args.append("--kopieren")
    if options.get("notify"):
        args.append("--notify")
    if options.get("interval"):
        args.extend(["--watch-interval", str(options["interval"])])
    for key, flag in (("profile", "--profil"), ("config", "--config"), ("ignore", "--ignore")):
        if options.get(key):
            args.extend([flag, str(options[key])])

    log_path = state_path.with_name("automation.log")
    if is_link(log_path):
        raise ValueError(f"invalid log path: {log_path}")
    log_path.parent.mkdir(mode=0o700, exist_ok=True)
    command = _engine_command(args)
    if command is None:
        return False, {"status": "error", "message": "Bash/Git Bash wurde nicht gefunden. Bitte Git for Windows installieren."}

    log_handle = open(log_path, "a", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
        )
    except OSError as exc:
        return False, {"status": "error", "message": str(exc)}
    finally:
        log_handle.close()

    state = {
        "status": "running",
        "pid": proc.pid,
        "folder": root,
        "options": options,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    try:
        write_json(state_path, state)
    except OSError:
        proc.terminate()
        raise
    return True, state


def automation_signal(folder: str, action: str) -> tuple[bool, dict]:
    _, state_path = automation_paths(folder)
    state = read_state(state_path)
    if not state:
        return False, {"status": "stopped", "message": "no automation state"}
    pid = watch_pid(state, folder)
    if pid is None:
        try:
            state_path.unlink()
        except FileNotFoundError:
            pass
        return False, {"status": "stopped", "message": "automation process is not the expected watch process"}

    signals = {"stop": signal.SIGTERM, "pause": signal.SIGSTOP, "resume": signal.SIGCONT}
    if action == "stop":
        # Stop the session's current sleep/inotifywait too. A stopped Bash
        # must resume before it can handle the pending TERM.
        if os.getpgid(pid) != pid:
            raise ValueError("unexpected automation process group")
        os.killpg(pid, signal.SIGTERM)
        if state.get("status") == "paused":
            os.killpg(pid, signal.SIGCONT)
        try:
            state_path.unlink()
        except FileNotFoundError:
            pass
        return True, {"status": "stopped", "pid": pid}
    os.kill(pid, signals[action])
    state["status"] = "paused" if action == "pause" else "running"
    write_json(state_path, state)
    return True, state


def automation_profiles() -> list[dict]:
    profile_dir = ROOT / "profile"
    result = []
    if not profile_dir.is_dir():
        return result
    for path in sorted(profile_dir.glob("*.txt")):
        try:
            categories, errors = read_config(str(path))
        except (OSError, ValueError):
            continue
        result.append({
            "profile": path.stem,
            "categories": len(categories),
            "valid": not errors,
        })
    return result


def intelligent_report_path(folder: str) -> Path:
    return state_directory(folder) / "intelligent-report.json"


def write_intelligent_report(folder: str, report: dict) -> Path:
    path = intelligent_report_path(folder)
    write_json(path, report)
    return path


def engine_signature(st: os.stat_result) -> str:
    # Git Bash stat uses the 32-bit volume serial even when Python reports 64 bits.
    device = st.st_dev & 0xFFFFFFFF if os.name == "nt" else st.st_dev
    return f"{device}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns // 1_000_000_000}"


def intelligent_plan_hash(results: list[dict], signatures: dict | None = None) -> str:
    """Return a deterministic fingerprint for a freshly classified file set."""
    snapshot = []
    for item in results:
        source = Path(item["source"])
        if is_link(source) or not source.is_file() or source.resolve() != source:
            raise ValueError(f"invalid intelligent plan source: {source}")
        st = source.stat()
        if signatures is not None:
            signatures[str(source)] = engine_signature(st)
        snapshot.append({
            "source": str(source),
            "category": item.get("category", "Sonstiges"),
            "confidence": item.get("confidence", 0.0),
            "decision": item.get("decision", "leave"),
            "reason": item.get("reason", ""),
            "signature": f"{st.st_dev}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}",
        })
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(description="JSON API for Datei-Sortierer")
    sub = parser.add_subparsers(dest="command", required=True)

    intelligent = sub.add_parser("intelligent-preview", help="deterministic intelligent classification preview")
    intelligent.add_argument("folder")
    intelligent.add_argument("--recursive", action="store_true")
    intelligent.add_argument("--profile")
    intelligent.add_argument("--config")
    intelligent_sort = sub.add_parser("intelligent-sort", help="sort confirmed high-confidence intelligent proposals")
    intelligent_sort.add_argument("folder")
    intelligent_sort.add_argument("--recursive", action="store_true")
    intelligent_sort.add_argument("--profile")
    intelligent_sort.add_argument("--config")
    intelligent_sort.add_argument("--confirm", action="store_true")
    intelligent_sort.add_argument("--copy", action="store_true")
    intelligent_sort.add_argument("--report", action="store_true")
    intelligent_sort.add_argument("--notify", action="store_true")
    intelligent_sort.add_argument("--include-review", action="store_true")
    intelligent_sort.add_argument("--select", action="append", default=[])
    intelligent_sort.add_argument("--plan-hash")

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("folder")
        p.add_argument("--recursive", action="store_true")
        p.add_argument("--date", action="store_true")
        p.add_argument("--copy", action="store_true")
        p.add_argument("--profile")
        p.add_argument("--config")
        p.add_argument("--ignore")
        p.add_argument("--notify", action="store_true")

    preview = sub.add_parser("preview", help="preview without changing files")
    common(preview)

    sort = sub.add_parser("sort", help="sort files")
    common(sort)
    sort.add_argument("--report", action="store_true")

    undo = sub.add_parser("undo", help="undo the last sort")
    undo.add_argument("folder")
    undo.add_argument("--through", help="restore the newest entries through this history ID")
    sub.add_parser("history", help="list available undo stages").add_argument("folder")

    log = sub.add_parser("log", help="read the last journal")
    log.add_argument("folder")

    cron = sub.add_parser("cronjob")
    cron.add_argument("folder")
    cron.add_argument("time")
    sub.add_parser("cronjob-list")
    sub.add_parser("cronjob-remove")

    config = sub.add_parser("config", help="read and validate a config file")
    config.add_argument("file")

    config_save = sub.add_parser("config-save", help="validate and atomically save a config file")
    config_save.add_argument("file")
    config_save.add_argument("--content", required=True)

    automation = sub.add_parser("automation-start", help="start managed watch automation")
    automation.add_argument("folder")
    automation.add_argument("--recursive", action="store_true")
    automation.add_argument("--date", action="store_true")
    automation.add_argument("--copy", action="store_true")
    automation.add_argument("--profile")
    automation.add_argument("--config")
    automation.add_argument("--ignore")
    automation.add_argument("--notify", action="store_true")
    automation.add_argument("--interval", type=int, default=10)
    automation.add_argument("--daily", help="Windows only, daily local time HH:MM")

    for command in ("automation-status", "automation-stop", "automation-pause", "automation-resume"):
        action = sub.add_parser(command)
        action.add_argument("folder")

    rules = sub.add_parser("intelligent-rules", help="list deterministic learning rules")
    rules.add_argument("folder")
    rules.add_argument("--profile")
    rules.add_argument("--config")
    rule_add = sub.add_parser("intelligent-rule-add", help="add a deterministic learning rule")
    rule_add.add_argument("folder")
    rule_add.add_argument("--source", choices=["extension", "mime", "filename_token"], required=True)
    rule_add.add_argument("--pattern", required=True)
    rule_add.add_argument("--category", required=True)
    rule_add.add_argument("--id")
    rule_remove = sub.add_parser("intelligent-rule-remove", help="remove a deterministic learning rule")
    rule_remove.add_argument("folder")
    rule_remove.add_argument("--id", required=True)
    rule_set = sub.add_parser("intelligent-rule-set", help="enable or disable a deterministic learning rule")
    rule_set.add_argument("folder")
    rule_set.add_argument("--id", required=True)
    rule_set.add_argument("--enabled", choices=["true", "false"], required=True)

    sub.add_parser("profiles", help="list available profiles")
    return parser


def dispatch(argv=None, *, progress=None, stop=None) -> dict:
    try:
        return _dispatch(argv, progress, stop)
    except (OSError, ValueError, RuntimeError) as exc:
        return json_response(False, 2, [{"event": "error", "status": "error", "message": str(exc)}])


def _dispatch(argv, progress, stop) -> dict:
    parser = build_parser()
    try:
        ns = parser.parse_args(argv)
    except ValueError as exc:
        return json_response(
            False,
            2,
            [{"event": "error", "status": "error", "message": str(exc)}],
        )

    if ns.command in {"intelligent-rules", "intelligent-rule-add", "intelligent-rule-remove", "intelligent-rule-set"}:
        if not os.path.isdir(ns.folder):
            return json_response(False, 2, [{"event": "error", "status": "error", "message": f"folder not found: {ns.folder}"}])
        try:
            config_path = ns.config if getattr(ns, "config", None) else None
            profile = getattr(ns, "profile", None)
            if profile:
                if not CATEGORY_RE.fullmatch(profile):
                    raise ValueError("invalid profile name")
                config_path = str(ROOT / "profile" / f"{profile}.txt")
            categories = load_categories(config_path or default_config())
            if ns.command == "intelligent-rules":
                rules = load_learning_rules(ns.folder, categories)
                return json_response(True, 0, [{"event": "learning-rule", "status": "ok", **rule, "source_label": {"extension": "Dateiendung", "mime": "MIME-Typ", "filename_token": "Dateiname-Token"}.get(rule["source"], rule["source"])} for rule in rules])
            if ns.command == "intelligent-rule-add":
                rule_id = ns.id
                if rule_id is None:
                    key = f"{ns.source}-{ns.pattern.lower()}-{ns.category.lower()}"
                    rule_id = re.sub(r"[^a-z0-9_-]", "-", key)
                    if len(rule_id) > 64 or rule_id != key:
                        digest = hashlib.sha256(key.encode()).hexdigest()[:12]
                        rule_id = f"{rule_id[:51]}-{digest}"
                rule, path = add_learning_rule(ns.folder, {
                    "id": rule_id,
                    "source": ns.source,
                    "pattern": ns.pattern,
                    "category": ns.category,
                    "enabled": True,
                }, categories)
                return json_response(True, 0, [{"event": "learning-rule", "status": "created", **rule, "path": str(path)}])
            if ns.command == "intelligent-rule-set":
                rule = set_learning_rule_enabled(ns.folder, ns.id, ns.enabled == "true", categories)
                return json_response(True, 0, [{"event": "learning-rule", "status": "updated", **rule, "path": str(rules_path(ns.folder))}])
            path = remove_learning_rule(ns.folder, ns.id, categories)
            return json_response(True, 0, [{"event": "learning-rule", "status": "removed", "id": ns.id, "path": str(path)}])
        except (OSError, ValueError) as exc:
            return json_response(False, 2, [{"event": "learning-rule", "status": "error", "message": str(exc)}])

    if ns.command == "intelligent-sort":
        if not os.path.isdir(ns.folder):
            return json_response(False, 2, [{"event": "error", "status": "error", "message": f"folder not found: {ns.folder}"}])
        try:
            config_path = ns.config
            if ns.profile:
                if not CATEGORY_RE.fullmatch(ns.profile):
                    raise ValueError("invalid profile name")
                config_path = str(ROOT / "profile" / f"{ns.profile}.txt")
            categories = load_categories(config_path or default_config())
            learning_rules = load_learning_rules(ns.folder, categories)
            results = classify_folder(ns.folder, categories, ns.recursive, learning_rules)
            signatures = {}
            plan_hash = intelligent_plan_hash(results, signatures)
            eligible = [r for r in results if r.get("decision") == "auto" or (ns.include_review and r.get("decision") == "review")]
            if ns.plan_hash and ns.plan_hash != plan_hash:
                return json_response(False, 2, [{"event": "intelligent-sort", "status": "stale_plan", "message": "Intelligent plan is stale; please refresh the preview."}])
            if not ns.confirm:
                report = {
                    "version": 1,
                    "mode": "intelligent-sort-preview",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "folder": str(Path(ns.folder).expanduser().resolve()),
                    "plan_hash": plan_hash,
                    "summary": {
                        "total": len(results),
                        "auto": sum(1 for r in results if r.get("decision") == "auto"),
                        "review": sum(1 for r in results if r.get("decision") == "review"),
                        "leave": sum(1 for r in results if r.get("decision") == "leave"),
                    },
                    "files": results,
                }
                report_path = write_intelligent_report(ns.folder, report)
                return json_response(True, 0, [{"event": "intelligent-sort", "status": "confirmation_required", "eligible": len(eligible), "review": sum(1 for r in results if r.get("decision") == "review"), "leave": sum(1 for r in results if r.get("decision") == "leave"), "report": str(report_path), "message": "Explicit confirmation required; no files changed."}])
            if ns.select:
                selected = {str(Path(value).expanduser().resolve()) for value in ns.select}
                eligible_by_source = {str(Path(item["source"]).expanduser().resolve()): item for item in eligible}
                if selected - set(eligible_by_source):
                    return json_response(False, 2, [{"event": "intelligent-sort", "status": "invalid_selection", "message": "Selection contains files that are no longer eligible."}])
                eligible = [eligible_by_source[source] for source in sorted(selected)]
            if not eligible:
                return json_response(True, 0, [{"event": "intelligent-sort", "status": "nothing_to_sort", "message": "No confirmed intelligent proposals eligible for sorting."}])
            root = Path(ns.folder).expanduser().resolve()
            if os.name == "nt":
                from windows_engine import sort
                rc, events = sort(ns, eligible, progress, stop, expected_hash=plan_hash, snapshot=results)
            else:
                rc, events = bash_selection(ns, root, eligible, signatures, stop)
            report = {
                "version": 1,
                "mode": "intelligent-sort",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "folder": str(root),
                "copy": ns.copy,
                "plan_hash": plan_hash,
                "selection": [str(Path(item["source"]).expanduser().resolve()) for item in eligible],
                "summary": {
                    "selected": len(eligible),
                    "auto": sum(1 for item in eligible if item.get("decision") == "auto"),
                    "review": sum(1 for item in eligible if item.get("decision") == "review"),
                    "leave": sum(1 for item in results if item.get("decision") == "leave"),
                    "engine_exit_code": rc,
                },
                "classification": results,
            }
            try:
                write_intelligent_report(ns.folder, report)
            except (OSError, ValueError) as exc:
                events.append({"event": "report", "status": "error", "message": str(exc)})
                return json_response(False, rc or 1, events)
            return json_response(rc == 0, rc, events)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            return json_response(False, 2, [{"event": "error", "status": "error", "message": str(exc)}])

    if ns.command == "intelligent-preview":
        if not os.path.isdir(ns.folder):
            return json_response(False, 2, [{"event": "error", "status": "error",
                                             "message": f"folder not found: {ns.folder}"}])
        try:
            config_path = ns.config
            if ns.profile:
                if not CATEGORY_RE.fullmatch(ns.profile):
                    raise ValueError("invalid profile name")
                config_path = str(ROOT / "profile" / f"{ns.profile}.txt")
            categories = load_categories(config_path or default_config())
            learning_rules = load_learning_rules(ns.folder, categories)
            results = classify_folder(ns.folder, categories, ns.recursive, learning_rules)
            plan_hash = intelligent_plan_hash(results)
        except (OSError, ValueError) as exc:
            return json_response(False, 2, [{"event": "error", "status": "error", "message": str(exc)}])
        events = [{"event": "intelligent", "status": "ok", **item} for item in results]
        events.append({"event": "intelligent-plan", "status": "ready", "plan_hash": plan_hash, "count": len(results)})
        return json_response(True, 0, events)

    if ns.command in {"preview", "sort"}:
        if not os.path.isdir(ns.folder):
            return json_response(
                False,
                2,
                [{"event": "error", "status": "error",
                  "message": f"folder not found: {ns.folder}"}],
            )
        if os.name == "nt":
            from windows_engine import sort
            code, events = sort(ns, progress=progress, stop=stop)
            return json_response(code == 0, code, events)
        args = [ns.folder]
        if ns.command == "preview":
            args.append("--dry-run")
        if ns.recursive:
            args.append("--unterordner")
        if ns.date:
            args.append("--nach-datum")
        if ns.copy:
            args.append("--kopieren")
        if ns.profile:
            args.extend(["--profil", ns.profile])
        if ns.config:
            args.extend(["--config", ns.config])
        if ns.ignore:
            args.extend(["--ignore", ns.ignore])
        if ns.notify:
            args.append("--notify")
        if ns.command == "sort" and ns.report:
            args.append("--bericht")
        return run_engine(args, stop)

    if ns.command == "cronjob":
        if not os.path.isdir(ns.folder):
            return json_response(False, 2, [{"event": "error", "status": "error", "message": "Ordner fehlt."}])
        return run_engine([str(Path(ns.folder).resolve()), "--cronjob", ns.time])

    if ns.command in {"cronjob-list", "cronjob-remove"}:
        return run_engine(["--" + ns.command])

    if ns.command == "profiles":
        events = [{"event": "profile", "status": "ok", **item} for item in automation_profiles()]
        return json_response(True, 0, events)

    if ns.command.startswith("automation-"):
        try:
            if os.name == "nt":
                from windows_watch import control
                if getattr(ns, "daily", None) and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", ns.daily):
                    raise ValueError("Bitte eine gültige Uhrzeit im Format HH:MM eingeben.")
                value = control(ns)
                value.pop("token", None)
                value.pop("id", None)
                return json_response(True, 0, [{"event": "automation", **value}])
            if getattr(ns, "daily", None):
                raise ValueError("Bitte unter Linux den Zeitplan mit cronjob einrichten.")
            if sys.platform != "linux" or not Path("/proc/self/cmdline").is_file():
                raise ValueError("Die Hintergrundsteuerung benötigt Linux mit /proc. "
                                 "Alternativ in Bash mit --watch starten und mit Strg+C beenden.")
            if ns.command == "automation-start":
                if ns.interval < 1 or ns.interval > 86400:
                    raise ValueError("interval must be between 1 and 86400 seconds")
                options = {
                    "recursive": ns.recursive,
                    "date": ns.date,
                    "copy": ns.copy,
                    "notify": ns.notify,
                    "profile": ns.profile,
                    "config": ns.config,
                    "ignore": ns.ignore,
                    "interval": ns.interval,
                }
                ok, value = automation_start(ns.folder, options)
            elif ns.command == "automation-status":
                value = automation_status(ns.folder)
                ok = value.get("status") != "error"
            else:
                action = ns.command.removeprefix("automation-")
                ok, value = automation_signal(ns.folder, action)
        except (OSError, ValueError, KeyError) as exc:
            ok, value = False, {"status": "error", "message": str(exc)}
        event = {"event": "automation", **value}
        return json_response(ok, 0 if ok else 2, [event])

    if ns.command == "config":
        try:
            categories, errors = read_config(ns.file)
        except (OSError, ValueError) as exc:
            return json_response(False, 2, [{"event": "error", "status": "error", "message": str(exc)}])
        if errors:
            return json_response(False, 2, [{"event": "config", "status": "error", "message": error} for error in errors])
        events = [{"event": "config", "status": "ok", "category": item["category"], "message": " ".join(item["extensions"])} for item in categories]
        return json_response(True, 0, events)

    if ns.command == "config-save":
        try:
            categories, errors = save_config(ns.file, ns.content)
        except (OSError, ValueError) as exc:
            return json_response(False, 2, [{"event": "error", "status": "error", "message": str(exc)}])
        if errors:
            return json_response(False, 2, [{"event": "config", "status": "error", "message": error} for error in errors])
        return json_response(True, 0, [{"event": "config", "status": "saved", "message": f"{len(categories)} categories saved"}])

    if ns.command in {"undo", "log", "history"}:
        from contextlib import nullcontext
        root = Path(ns.folder).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Ordner nicht gefunden.")
        guard = nullcontext()
        if os.name == "nt":
            from windows_engine import lock
            guard = lock(root)
        with guard:
            if ns.command == "history":
                return json_response(True, 0, history.history(root))
            if ns.command == "log":
                if os.name != "nt":
                    return run_engine([str(root), "--log"])
                current = history.pending(root)
                if not current.exists() or not current.stat().st_size:
                    current = history.paths(root)[0]
                if not current.exists():
                    return json_response(True, 0, [dict(event="log", status="ok",
                                                       message="Noch keine Verschiebungen gespeichert.")])
                records, _ = history.read(root, current)
                return json_response(True, 0, [
                    dict(event="log", source=str(src), destination=str(dst),
                         category=dst.parent.name, date=date, status="ok")
                    for src, dst, date in records])
            events = []
            for _ in range(history.stages(root, ns.through)):
                if os.name == "nt":
                    from windows_watch import remember_undo
                    code, step = history.undo_once(root, progress)
                    remember_undo(root, step)
                else:
                    code, step = engine_result([str(root), "--undo"])
                events.extend(step)
                if code:
                    return json_response(False, code, events)
            return json_response(True, 0, events)

    return json_response(
        False,
        2,
        [{"event": "error", "status": "error", "message": "unsupported command"}],
    )


def bash_selection(ns, root, eligible, signatures, stop):
    import tempfile
    fd, plan_name = tempfile.mkstemp(prefix=".intelligent-plan-", dir=root)
    try:
        with os.fdopen(fd, "wb") as handle:
            for item in eligible:
                source = Path(item["source"])
                if not source.is_relative_to(root) or (not ns.recursive and source.parent != root):
                    raise ValueError("intelligent plan source is outside the target folder")
                signature = signatures[str(source)]
                fields = (_to_bash_path(str(source)), item["category"], signature)
                for field in fields:
                    handle.write(field.encode("utf-8") + b"\0")
            handle.flush()
            os.fsync(handle.fileno())
        engine_args = [str(root), "--intelligent-plan", plan_name]
        if ns.recursive:
            engine_args.append("--unterordner")
        if ns.copy:
            engine_args.append("--kopieren")
        if ns.report:
            engine_args.append("--bericht")
        if ns.notify:
            engine_args.append("--notify")
        return engine_result(engine_args, stop)
    finally:
        Path(plan_name).unlink(missing_ok=True)


def main() -> int:
    result = dispatch()
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result["success"] else 1


if __name__ == "__main__":
    sys.exit(main())
