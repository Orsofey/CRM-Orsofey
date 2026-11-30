"""Синхронизация готовых media-файлов Orsofey в репозиторий Amvera.

Копирует только новые research JSON/DOCX/MD без перезаписи конфликтующих файлов.
Если изменений нет, не создаёт коммит. Другие изменения репозитория не затрагиваются.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = Path(os.environ.get("MEDIA_SOURCE_DIR", "C:/OS/Media"))
TARGET = ROOT / "assets" / "media"
PATTERNS = (
    "research-zapadnye-idei-i-novosti-*.md",
    "scenariy-*.json",
    "scenariy-*.docx",
)
MIN_SCRIPT = int(os.environ.get("MEDIA_SYNC_MIN_SCRIPT", "28"))
RESEARCH_AFTER = os.environ.get("MEDIA_SYNC_RESEARCH_AFTER", "20261129-1913")


def selected(path: Path) -> bool:
    if path.name.startswith("scenariy-"):
        match = re.match(r"scenariy-(\d+)-", path.name)
        return bool(match and int(match.group(1)) >= MIN_SCRIPT)
    match = re.search(r"(\d{8}-\d{4})", path.name)
    return bool(match and match.group(1) > RESEARCH_AFTER)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def valid_media(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    if path.suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError):
            return False
        if not isinstance(data.get("blocks"), list) or len(data.get("shorts", [])) != 4:
            return False
        return path.with_suffix(".docx").exists()
    if path.suffix == ".docx":
        return zipfile.is_zipfile(path)
    if path.suffix == ".md":
        return "Короткий ответ" in path.read_text(encoding="utf-8")
    return False


def candidates() -> tuple[list[Path], list[str]]:
    ready: list[Path] = []
    messages: list[str] = []
    for pattern in PATTERNS:
        for source in sorted(SOURCE.glob(pattern)):
            if not selected(source):
                continue
            if not valid_media(source):
                messages.append(f"SKIP incomplete: {source.name}")
                continue
            target = TARGET / source.name
            if target.exists():
                if digest(target) == digest(source):
                    continue
                messages.append(f"SKIP conflict: {source.name}")
                continue
            ready.append(source)
    return ready, messages


def git(*args: str) -> None:
    subprocess.run(["git", "-C", str(ROOT), *args], check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not SOURCE.exists():
        raise SystemExit(f"Media source is missing: {SOURCE}")
    ready, messages = candidates()
    for message in messages:
        print(message)
    if not ready:
        print("No new media files")
        return
    for source in ready:
        print(f"NEW {source.name}")
    if args.dry_run:
        print(f"Dry run: {len(ready)} files, no copy/commit/push")
        return
    TARGET.mkdir(parents=True, exist_ok=True)
    relative = []
    for source in ready:
        target = TARGET / source.name
        target.write_bytes(source.read_bytes())
        relative.append(target.relative_to(ROOT).as_posix())
    self_relative = Path(__file__).relative_to(ROOT).as_posix()
    tracked = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "--error-unmatch", self_relative],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0
    if not tracked:
        relative.append(self_relative)
    git("add", "--", *relative)
    git("commit", "-m", "Sync Orsofey media assets", "--", *relative)
    git("push", "amvera", "main")
    print(f"Synced {len(relative)} files to Amvera")


if __name__ == "__main__":
    main()
