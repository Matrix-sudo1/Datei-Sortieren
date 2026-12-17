"""Look up stable GitHub releases. Only download on explicit confirmation."""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
from pathlib import Path
import time
from urllib.request import Request, urlopen

from appinfo import PREFERENCES, VERSION
from intelligent import write_json

REPO = "Matrix-sudo1/Datei-Sortieren"
RELEASES = f"https://github.com/{REPO}/releases"
ENDPOINT = f"https://api.github.com/repos/{REPO}/releases/latest"
SETTINGS = PREFERENCES / "updates.json"


def preferences():
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def set_automatic(enabled):
    write_json(SETTINGS, {**preferences(), "automatic": enabled})


def version_of(tag):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(tag))
    return tuple(map(int, match.groups())) if match else None


def candidate(data):
    tag = data["tag_name"]
    version = version_of(tag)
    if not version or data.get("draft") or data.get("prerelease") or version <= version_of(VERSION):
        return None
    filename = "Datei-Sortierer-" + tag.removeprefix("v") + "-Setup.exe"
    release = {"tag": tag, "page": f"{RELEASES}/tag/{tag}"}
    for asset in data.get("assets", []):
        digest = asset.get("digest") or ""
        if asset["name"] == filename and re.fullmatch("sha256:[0-9a-f]{64}", digest):
            release.update(filename=filename, digest=digest[7:])
            break
    return release


def check(manual=False):
    settings = preferences()
    if not manual and (not settings.get("automatic", True)
                       or time.time() - float(settings.get("last", 0)) < 86400):
        return None
    req = Request(ENDPOINT, headers={"User-Agent": f"Datei-Sortierer/{VERSION}"})
    with urlopen(req, timeout=8) as response:
        release = candidate(json.loads(response.read(2_000_000)))
    write_json(SETTINGS, {**preferences(), "last": time.time()})
    return release


def download(release):
    name = release["filename"]
    tag = release["tag"]
    if not version_of(tag) or name != f"Datei-Sortierer-{tag.removeprefix('v')}-Setup.exe":
        raise ValueError("Unbekanntes Installationspaket.")
    url = f"{RELEASES}/download/{tag}/{name}"
    digest = hashlib.sha256()
    PREFERENCES.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(dir=PREFERENCES, prefix="update-")) / name
    try:
        with urlopen(url, timeout=30) as response, target.open("xb") as file:
            if not response.geturl().startswith("https://"):
                raise ValueError("Unsicheres Downloadziel.")
            while chunk := response.read(256 * 1024):
                if file.tell() + len(chunk) > 250 * 1024 * 1024:
                    raise ValueError("Das Update ist zu groß.")
                file.write(chunk)
                digest.update(chunk)
        if digest.hexdigest() != release["digest"]:
            raise ValueError("Prüfsumme stimmt nicht mit dem GitHub-Release überein.")
        return target
    except Exception:
        target.unlink(missing_ok=True)
        raise
