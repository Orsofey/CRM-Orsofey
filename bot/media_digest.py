"""Отправка новых research-выборов и сценариев Orsofey в Telegram.

Работает только со стандартной библиотекой. Секреты читаются из CRM/.env и не выводятся.
MEDIA_DIGEST_DRY_RUN=1 — показать сообщения без отправки и без записи состояния.
MEDIA_DIGEST_STATE_PATH — отдельный файл состояния для изолированной проверки доставки.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = Path(os.environ.get("MEDIA_DIGEST_STATE_PATH", str(ROOT / "data" / "media_digest_state.json")))
BOT_API = "https://api.telegram.org"
log = logging.getLogger(__name__)


def load_env() -> None:
    for path in (ROOT / ".env", Path("/data/.env")):
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if value and not os.environ.get(key):
                os.environ[key] = value


def media_dir() -> Path:
    configured = env("MEDIA_DIGEST_MEDIA_DIR")
    if configured:
        return Path(configured)
    bundled = ROOT / "assets" / "media"
    return bundled if bundled.exists() else Path("C:/OS/Media")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def dry_run() -> bool:
    return env("MEDIA_DIGEST_DRY_RUN") == "1"


def admins() -> list[int]:
    result = []
    for part in env("ADMIN_IDS").replace(" ", "").split(","):
        try:
            result.append(int(part))
        except ValueError:
            pass
    return result


def state_load() -> dict:
    if not STATE_PATH.exists():
        return {"research": {}, "scripts": {}, "baseline_done": False}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"research": {}, "scripts": {}, "baseline_done": False}


def state_save(state: dict) -> None:
    if dry_run():
        return
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(STATE_PATH)


def fingerprint(path: Path) -> str:
    stat = path.stat()
    return f"{path.name}:{stat.st_size}:{stat.st_mtime_ns}"


def api_call(token: str, method: str, fields: dict, files: dict | None = None) -> dict:
    boundary = f"----Orsofey{time.time_ns()}"
    body = bytearray()
    for key, value in fields.items():
        body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode())
    if files:
        for field, path in files.items():
            body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{path.name}\"\r\n".encode())
            body.extend(b"Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document\r\n\r\n")
            body.extend(path.read_bytes())
            body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode())
    request = urllib.request.Request(
        f"{BOT_API}/bot{token}/{method}",
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    proxy = env("SOCIAL_PROXY")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}) if proxy else urllib.request.ProxyHandler())
    try:
        with opener.open(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Telegram API {method} HTTP {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Telegram API {method} connection failed: {error.reason}") from error
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram API {method} rejected the request: {payload.get('description', 'unknown error')}")
    return payload


def send_text(token: str, admin: int, text: str) -> None:
    if dry_run():
        print(f"\n--- message for {admin} ---\n{text}")
        return
    result = api_call(token, "sendMessage", {"chat_id": admin, "text": text, "disable_web_page_preview": "true", "parse_mode": "HTML"})
    log.info("Media digest message sent to %s: %s", admin, result.get("result", {}).get("message_id"))


def send_docx(token: str, admin: int, path: Path, caption: str) -> None:
    if dry_run():
        print(f"\n--- document for {admin}: {path.name} ---\n{caption}")
        return
    result = api_call(token, "sendDocument", {"chat_id": admin, "caption": caption, "parse_mode": "HTML"}, {"document": path})
    log.info("Media digest document sent to %s: %s (%s)", admin, path.name, result.get("result", {}).get("message_id"))


def script_number(path: Path) -> int:
    match = re.match(r"scenariy-(\d+)-", path.name)
    if not match:
        raise ValueError(f"Unexpected script name: {path.name}")
    return int(match.group(1))


def h(value: object) -> str:
    return html.escape(str(value), quote=False)


def choice_html(label: str, text: str) -> str:
    icons = {
        "Основная западная идея": "🎯",
        "Запасная идея": "💡",
        "Основная новость": "📰",
        "Запасная новость": "🗂",
    }
    return f"{icons.get(label, '•')} <b>{h(label)}</b>\n{h(text)}"


def research_digest(path: Path) -> str:
    choices = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"[1-4]\. \*\*(.+?):\*\*\s*(.+)", line)
        if match:
            choices.append(choice_html(match.group(1), match.group(2)))
    header = f"🍋 <b>Новый ресерч Orsofey</b>\n<code>{h(path.stem)}</code>\n━━━━━━━━━━━━━━\n\n"
    return header + "\n\n".join(choices)


def script_digest(number: int, title: str, stats: str) -> str:
    return (
        f"🎬 <b>Новый сценарий №{number}</b>\n━━━━━━━━━━━━━━\n"
        f"<b>{h(title)}</b>\n\n"
        f"📊 <i>{h(stats)}</i>\n\n"
        "📎 DOCX-файл со сценарием — следующим сообщением"
    )


def script_caption(number: int, title: str) -> str:
    return f"🎬 <b>Сценарий №{number}</b>\n{h(title)}"


def stats_digest(number: int) -> str:
    db_path = Path(env("MEDIA_DIGEST_DB", str(ROOT / "data" / "bot.db")))
    if not db_path.exists():
        return "Просмотры и темп: нет локальной базы CRM. Подключи YouTube в CRM для статистики."
    code = f"yt_v{number}"
    try:
        with sqlite3.connect(db_path) as db:
            row = db.execute("SELECT title, views FROM content WHERE code=?", (code,)).fetchone()
            if not row:
                return "Просмотры: пока нет данных — ролик не опубликован или не синхронизирован."
            title, views = row
            snapshots = db.execute(
                "SELECT at, views FROM content_stats WHERE code=? ORDER BY at DESC LIMIT 50", (code,)
            ).fetchall()
        current_at, current_views = snapshots[0] if snapshots else (int(time.time()), int(views or 0))
        current_views = int(current_views or 0)
        previous = next(((at, v) for at, v in snapshots[1:] if current_at - int(at) >= 24 * 3600), None)
        if not previous:
            return f"Просмотры: {current_views}. Темп появится после следующего снимка статистики."
        previous_at, previous_views = previous
        elapsed_days = max((current_at - int(previous_at)) / 86400, 1 / 24)
        delta = current_views - int(previous_views or 0)
        daily = round(delta / elapsed_days)
        percent = f" ({daily / int(previous_views) * 100:+.1f}%)" if int(previous_views or 0) > 0 else ""
        return f"Просмотры: {current_views}. Изменение: {delta:+d} за сутки{percent}."
    except sqlite3.Error:
        return "Просмотры и темп: локальная статистика CRM временно недоступна."


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    load_env()
    state = state_load()
    state.setdefault("research", {})
    state.setdefault("scripts", {})
    state.setdefault("baseline_done", False)
    media = media_dir()
    log.info("Media digest started: media=%s state=%s", media, STATE_PATH)
    scripts = sorted(media.glob("scenariy-*.json"), key=script_number)
    research_files = sorted(media.glob("research-zapadnye-idei-i-novosti-*.md"), key=lambda p: p.stat().st_mtime)
    if not scripts:
        log.warning("No scripts found in %s", media)
        return
    if not state["baseline_done"]:
        research_files = research_files[-1:] if research_files else []
        scripts = scripts[-2:]
    else:
        research_files = [p for p in research_files if state["research"].get(p.name) != fingerprint(p)]
        scripts = [p for p in scripts if state["scripts"].get(p.name) != fingerprint(p)]
    token = env("BOT_TOKEN")
    recipients = admins()
    if not dry_run() and (not token or not recipients):
        raise RuntimeError("BOT_TOKEN or ADMIN_IDS is missing")
    log.info("Media digest recipients: %s", recipients)
    log.info("Media digest candidates: research=%s scripts=%s recipients=%s baseline=%s", len(research_files), len(scripts), len(recipients), state["baseline_done"])
    for research in research_files:
        if state["research"].get(research.name) == fingerprint(research):
            continue
        text = research_digest(research)
        for admin in recipients:
            send_text(token, admin, text)
        state["research"][research.name] = fingerprint(research)
        state_save(state)
    for script in scripts:
        if state["scripts"].get(script.name) == fingerprint(script):
            continue
        data = json.loads(script.read_text(encoding="utf-8"))
        number = script_number(script)
        title = data["title"]
        stats = stats_digest(number)
        text = script_digest(number, title, stats)
        docx = script.with_suffix(".docx")
        if not docx.exists():
            raise FileNotFoundError(docx)
        for admin in recipients:
            send_text(token, admin, text)
            send_docx(token, admin, docx, script_caption(number, title))
        state["scripts"][script.name] = fingerprint(script)
        state_save(state)
    if not state["baseline_done"]:
        state["baseline_done"] = True
        for path in media.glob("scenariy-*.json"):
            state["scripts"].setdefault(path.name, fingerprint(path))
        for path in media.glob("research-zapadnye-idei-i-novosti-*.md"):
            state["research"].setdefault(path.name, fingerprint(path))
        state_save(state)
    log.info("Media digest done: research=%s scripts=%s dry_run=%s", len(research_files), len(scripts), dry_run())


if __name__ == "__main__":
    main()
