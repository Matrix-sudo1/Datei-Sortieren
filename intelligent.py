#!/usr/bin/env python3
"""Deterministic intelligent classification for Datei-Sortierer.

This module proposes categories only. It never moves, renames or deletes files.
Sorting is performed separately by the platform's engine.
"""
from __future__ import annotations

from fnmatch import fnmatchcase
import mimetypes
import os
import tempfile
import re
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


DEFAULT_CONFIG = Path(__file__).resolve().parent / "config.txt"
TOKEN_RE = re.compile(r"[a-z0-9]+")

# Confidence policy for intelligent proposals. This is deliberately proposal-only:
# no policy decision invokes the Bash sorting engine.
CONFIDENCE_AUTO = 0.85
CONFIDENCE_REVIEW = 0.65
RULES_FILE_NAME = "learning-rules.json"
RULES_VERSION = 1
RULE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RULE_PATTERN_RE = re.compile(r"^[^\x00\r\n]{1,255}$")


def confidence_policy(confidence: float) -> dict[str, str]:
    """Map deterministic confidence to an explicit, non-destructive decision."""
    value = float(confidence)
    if value >= CONFIDENCE_AUTO:
        return {"decision": "auto", "confidence_band": "high", "policy": "high-confidence proposal; explicit confirmation still required"}
    if value >= CONFIDENCE_REVIEW:
        return {"decision": "review", "confidence_band": "medium", "policy": "review recommended before sorting"}
    return {"decision": "leave", "confidence_band": "low", "policy": "do not automatically sort"}


def decision_action(decision: str) -> str:
    """Return the only permitted next-step action for a policy decision."""
    actions = {
        "auto": "eligible_for_confirmation",
        "review": "requires_review",
        "leave": "leave_untouched",
    }
    try:
        return actions[decision]
    except KeyError as exc:
        raise ValueError(f"unknown decision: {decision}") from exc


def build_decision(result: dict) -> dict:
    """Attach an explicit action recommendation without performing file I/O."""
    policy = confidence_policy(result.get("confidence", 0.0))
    decision = dict(result)
    decision.update(policy)
    decision["action"] = decision_action(policy["decision"])
    return decision

# Conservative filename signals. They are only used when extension/MIME data
# does not already provide a stronger deterministic classification.
NAME_HINTS = {
    "Bilder": {"foto", "photo", "image", "img", "screenshot", "scan", "bild"},
    "Videos": {"video", "movie", "film", "clip", "aufnahme"},
    "Audio": {"audio", "song", "track", "musik", "music", "podcast", "recording"},
    "Dokumente": {"doc", "document", "dokument", "brief", "rechnung", "invoice", "vertrag", "report", "bericht", "notiz"},
    "Tabellen": {"table", "tabelle", "sheet", "spreadsheet", "budget", "rechnung", "liste"},
    "Praesentation": {"presentation", "praesentation", "presentation", "slides", "folien", "pitch"},
    "Archive": {"archive", "archiv", "backup", "compressed", "paket", "package"},
    "Code": {"code", "script", "source", "src", "api", "program", "projekt", "project", "config"},
    "Ausfuehrbar": {"installer", "setup", "binary", "executable", "app"},
    "Schriften": {"font", "schrift", "typeface"},
}

MIME_HINTS = {
    "image": "Bilder",
    "video": "Videos",
    "audio": "Audio",
    "font": "Schriften",
    "text": "Dokumente",
    "application/pdf": "Dokumente",
    "application/zip": "Archive",
    "application/x-7z-compressed": "Archive",
    "application/x-rar-compressed": "Archive",
    "application/gzip": "Archive",
    "application/x-tar": "Archive",
    "application/msword": "Dokumente",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Dokumente",
    "application/vnd.ms-excel": "Tabellen",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "Tabellen",
    "application/vnd.ms-powerpoint": "Praesentation",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "Praesentation",
}

def state_directory(folder: str | Path) -> Path:
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"folder not found: {root}")
    directory = root / ".datei-sortierer"
    if is_link(directory) or (directory.exists() and not directory.is_dir()):
        raise ValueError(f"invalid state directory: {directory}")
    return directory


def is_link(path: Path) -> bool:
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def rules_path(folder: str | Path) -> Path:
    return state_directory(folder) / RULES_FILE_NAME


def _validate_rule(rule: dict, categories: dict[str, set[str]]) -> dict:
    if not isinstance(rule, dict):
        raise ValueError("rule must be an object")
    rule_id = str(rule.get("id", "")).strip()
    source = str(rule.get("source", "")).strip()
    pattern = str(rule.get("pattern", "")).strip()
    category = str(rule.get("category", "")).strip()
    if not RULE_ID_RE.fullmatch(rule_id):
        raise ValueError("invalid rule id")
    if source not in {"extension", "mime", "filename_token"}:
        raise ValueError("invalid rule source")
    if source == "extension":
        pattern = pattern.removeprefix(".")
    if (not RULE_PATTERN_RE.fullmatch(pattern)
            or (source in {"extension", "filename_token"} and not TOKEN_RE.fullmatch(pattern.lower()))
            or (source == "mime" and not re.fullmatch(r"[^/\s]+/[^/\s]+", pattern))):
        raise ValueError("invalid rule pattern")
    if category != "Sonstiges" and category not in categories:
        raise ValueError(f"unknown rule category: {category}")
    return {
        "id": rule_id,
        "source": source,
        "pattern": pattern.lower(),
        "category": category,
        "enabled": bool(rule.get("enabled", True)),
        "created_at": str(rule.get("created_at") or datetime.now(timezone.utc).isoformat()),
    }


def load_learning_rules(folder: str | Path, categories: dict[str, set[str]]) -> list[dict]:
    path = rules_path(folder)
    if is_link(path):
        raise ValueError(f"invalid learning rules path: {path}")
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid learning rules: {exc}") from exc
    if not isinstance(data, dict) or data.get("version") != RULES_VERSION or not isinstance(data.get("rules"), list):
        raise ValueError("invalid learning rules format")
    return [_validate_rule(rule, categories) for rule in data["rules"]]


def save_learning_rules(folder: str | Path, rules: list[dict], categories: dict[str, set[str]]) -> Path:
    path = rules_path(folder)
    normalized = [_validate_rule(rule, categories) for rule in rules]
    payload = {"version": RULES_VERSION, "rules": normalized}
    write_json(path, payload)
    return path


def add_learning_rule(folder: str | Path, rule: dict, categories: dict[str, set[str]]) -> tuple[dict, Path]:
    rules = load_learning_rules(folder, categories)
    normalized = _validate_rule(rule, categories)
    if any(existing["id"] == normalized["id"] for existing in rules):
        raise ValueError(f"rule already exists: {normalized['id']}")
    if any(existing["source"] == normalized["source"] and existing["pattern"] == normalized["pattern"] for existing in rules):
        raise ValueError("rule with the same source and pattern already exists")
    rules.append(normalized)
    return normalized, save_learning_rules(folder, rules, categories)


def set_learning_rule_enabled(folder: str | Path, rule_id: str, enabled: bool, categories: dict[str, set[str]]) -> dict:
    rules = load_learning_rules(folder, categories)
    found = None
    for rule in rules:
        if rule["id"] == rule_id:
            rule["enabled"] = bool(enabled)
            found = rule
            break
    if found is None:
        raise ValueError(f"rule not found: {rule_id}")
    save_learning_rules(folder, rules, categories)
    return found


def remove_learning_rule(folder: str | Path, rule_id: str, categories: dict[str, set[str]]) -> Path:
    rules = load_learning_rules(folder, categories)
    filtered = [rule for rule in rules if rule["id"] != rule_id]
    if len(filtered) == len(rules):
        raise ValueError(f"rule not found: {rule_id}")
    return save_learning_rules(folder, filtered, categories)


def _rule_match(file_path: Path, mime: str | None, rule: dict) -> bool:
    if not rule.get("enabled", True):
        return False
    pattern = rule["pattern"]
    if rule["source"] == "extension":
        return file_path.suffix.lower().lstrip(".") == pattern
    if rule["source"] == "mime":
        return bool(mime and mime.lower() == pattern)
    return pattern in TOKEN_RE.findall(file_path.stem.lower())


def _apply_learning_rule(file_path: Path, mime: str | None, rules: list[dict]) -> dict | None:
    matches = [rule for rule in rules if _rule_match(file_path, mime, rule)]
    if not matches:
        return None
    # Rules are explicit and deterministic. First matching enabled rule wins;
    # duplicate matches for the same signal/pattern are rejected on creation.
    rule = matches[0]
    return {
        "category": rule["category"],
        "confidence": 1.0,
        "reason": f"learning rule {rule['id']} explicitly maps {rule['source']} '{rule['pattern']}' to {rule['category']}",
        "signal": "learning_rule",
        "rule_id": rule["id"],
        "rule_source": rule["source"],
    }


MAX_CONFIG_SIZE = 1024 * 1024
CATEGORY_RE = re.compile(r"^[A-Za-z0-9_-]+$")
EXT_RE = re.compile(r"^[A-Za-z0-9]+$")


def read_config(path: str) -> tuple[list[dict], list[str]]:
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        raise ValueError(f"config not found: {file_path}")
    if file_path.stat().st_size > MAX_CONFIG_SIZE:
        raise ValueError("config file is too large")
    categories = []
    errors = []
    text = file_path.read_text(encoding="utf-8")
    known_names = set()
    known_extensions = set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            errors.append(f"line {number}: missing '='")
            continue
        name, extensions = line.split("=", 1)
        name = name.strip()
        exts = extensions.split()
        if not CATEGORY_RE.fullmatch(name) or name in {".", ".."}:
            errors.append(f"line {number}: invalid category '{name}'")
            continue
        if not exts or any(not EXT_RE.fullmatch(ext) for ext in exts):
            errors.append(f"line {number}: invalid extensions for '{name}'")
            continue
        if name in known_names:
            errors.append(f"line {number}: duplicate category '{name}'")
            continue
        keys = {ext.lower() for ext in exts}
        if known_extensions & keys:
            errors.append(f"line {number}: extension assigned to multiple categories")
            continue
        known_names.add(name)
        known_extensions.update(keys)
        categories.append({"category": name, "extensions": exts})
    if not categories and not errors:
        errors.append("config contains no categories")
    return categories, errors


def load_categories(config_path: str | Path = DEFAULT_CONFIG) -> dict[str, set[str]]:
    categories, errors = read_config(str(config_path))
    if errors:
        raise ValueError("; ".join(errors))
    return {entry["category"]: {ext.lower() for ext in entry["extensions"]}
            for entry in categories}


def _mime_category(mime: str | None, categories: dict[str, set[str]]) -> str | None:
    if not mime:
        return None
    for prefix, category in MIME_HINTS.items():
        if mime == prefix or mime.startswith(prefix + "/"):
            if category in categories:
                return category
    return None

def _name_category(name: str, categories: dict[str, set[str]]) -> tuple[str | None, int]:
    tokens = set(TOKEN_RE.findall(name.lower()))
    scores = {category: len(tokens & NAME_HINTS.get(category, set()))
              for category in categories}
    best = max(scores.values(), default=0)
    if best <= 0:
        return None, 0
    winners = [category for category, score in scores.items() if score == best]
    if len(winners) != 1:
        return None, 0
    return winners[0], best

def classify_file(path: str | Path, categories: dict[str, set[str]], learning_rules: list[dict] | None = None) -> dict:
    file_path = Path(path).expanduser()
    if not file_path.is_file() or file_path.is_symlink():
        raise ValueError(f"not a regular file: {file_path}")

    suffix = file_path.suffix.lower().lstrip(".")
    mime = mimetypes.guess_type(file_path.name, strict=False)[0]
    if learning_rules:
        learned = _apply_learning_rule(file_path, mime, learning_rules)
        if learned:
            return learned
    if suffix:
        matches = [category for category, exts in categories.items() if suffix in exts]
        if len(matches) == 1:
            return {
                "category": matches[0],
                "confidence": 1.0,
                "reason": f"extension .{suffix} is explicitly mapped to {matches[0]}",
                "signal": "extension",
            }
        if len(matches) > 1:
            return {
                "category": "Sonstiges",
                "confidence": 0.0,
                "reason": f"extension .{suffix} is ambiguous in configuration",
                "signal": "fallback",
            }

    mime_category = _mime_category(mime, categories)
    if mime_category:
        return {
            "category": mime_category,
            "confidence": 0.85,
            "reason": f"MIME type {mime} suggests {mime_category}",
            "signal": "mime",
        }

    name_category, score = _name_category(file_path.stem, categories)
    if name_category:
        confidence = min(0.65, 0.45 + score * 0.10)
        return {
            "category": name_category,
            "confidence": round(confidence, 2),
            "reason": f"filename signals suggest {name_category}",
            "signal": "filename",
        }

    return {
        "category": "Sonstiges",
        "confidence": 0.0,
        "reason": "no deterministic extension, MIME or filename signal matched",
        "signal": "fallback",
    }

def iter_files(folder: str | Path, recursive: bool = False, ignore_file=None) -> Iterable[Path]:
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"folder not found: {root}")
    ignore = Path(ignore_file).expanduser() if ignore_file else DEFAULT_CONFIG.with_name("ignore.txt")
    if ignore_file and not ignore.is_file():
        raise ValueError(f"Ignorier-Liste fehlt: {ignore}")
    patterns = []
    if ignore.is_file():
        patterns = [line for line in ignore.read_text(encoding="utf-8").splitlines()
                    if line.strip() and not line.startswith("#")]

    def allowed(name: str) -> bool:
        return not name.startswith(".") and not any(fnmatchcase(name, pat) for pat in patterns)

    def fail(exc: OSError) -> None:
        raise exc

    from appinfo import FROZEN, PREFERENCES
    import sys
    program = Path(sys.executable).resolve() if FROZEN else None
    for directory, dirs, names in os.walk(root, onerror=fail):
        base = Path(directory)
        if FROZEN and (base == PREFERENCES or PREFERENCES in base.parents):
            dirs.clear()
            continue
        dirs[:] = sorted(d for d in dirs if recursive and allowed(d + "/") and not is_link(base / d))
        for name in sorted(names, key=lambda value: (value.lower(), value)):
            path = base / name
            if path != program and allowed(name) and not is_link(path) and path.is_file():
                yield path


def classify_folder(folder: str | Path, categories: dict[str, set[str]], recursive: bool = False, learning_rules: list[dict] | None = None) -> list[dict]:
    root = Path(folder).expanduser().resolve()
    results = []
    for path in iter_files(root, recursive):
        result = classify_file(path, categories, learning_rules)
        if path.parent == root / result["category"]:
            continue
        result = build_decision(result)
        result["source"] = str(path)
        results.append(result)
    return results
