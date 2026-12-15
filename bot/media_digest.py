"""Отправка свежих ИИ-новостей, аналитики идей и готового сценария Orsofey в RSFCRM (Telegram-бот).

Формат без спама — строго 2 сообщения за цикл:
1. Конкретная аналитическая сводка (свежие новости ИИ + идеи роликов/Shorts с разбором спроса).
2. Готовый файл сценария-телесуфлёра (.docx) с карточкой съёмки и меткой воронки прямо в подписи.

Работает только со стандартной библиотекой. Секреты читаются из CRM/.env и не выводятся.
MEDIA_DIGEST_DRY_RUN=1 — показать сообщения без отправки и без записи состояния.
MEDIA_DIGEST_STATE_PATH — отдельный файл состояния для изолированной проверки доставки.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_STATE = (
    Path("/data/media_digest_state.json")
    if os.name != "nt" and Path("/data").is_dir()
    else ROOT / "data" / "media_digest_state.json"
)
STATE_PATH = Path(os.environ.get("MEDIA_DIGEST_STATE_PATH", str(_DEFAULT_STATE)))
BOT_API = "https://api.telegram.org"
ARCHIVE_RESEARCH_CUTOFF = "20261209-0000"
ARCHIVE_SCRIPT_CUTOFF = 77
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


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def dry_run() -> bool:
    return env("MEDIA_DIGEST_DRY_RUN") == "1"


def media_dirs() -> list[Path]:
    configured = env("MEDIA_DIGEST_MEDIA_DIR")
    if configured:
        return [Path(configured)]
    dirs: list[Path] = []
    for candidate in (Path("C:/OS/Media"), ROOT / "assets" / "media"):
        if candidate.exists():
            dirs.append(candidate)
    return dirs or [ROOT / "assets" / "media"]


def collect_files(pattern: str) -> list[Path]:
    by_name: dict[str, Path] = {}
    for folder in media_dirs():
        for path in sorted(folder.glob(pattern)):
            prev = by_name.get(path.name)
            if prev is None or path.stat().st_mtime >= prev.stat().st_mtime:
                by_name[path.name] = path
    return list(by_name.values())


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
        return {"research": {}, "scripts": {}, "titles": [], "baseline_done": False}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"research": {}, "scripts": {}, "titles": [], "baseline_done": False}


def state_save(state: dict) -> None:
    if dry_run():
        return
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(STATE_PATH)


def fingerprint(path: Path) -> str:
    stat = path.stat()
    return f"{path.name}:{stat.st_size}"


def truncate_tg(text: str, limit: int) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[: limit - 4].rsplit("\n", 1)[0]
    if len(cut) < limit // 2:
        cut = cleaned[: limit - 4]
    return cut.rstrip() + "\n..."


def api_call(token: str, method: str, fields: dict, files: dict | None = None) -> dict:
    boundary = f"----Orsofey{time.time_ns()}"
    body = bytearray()
    for key, value in fields.items():
        body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode("utf-8"))
    if files:
        for field, path in files.items():
            body.extend(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{path.name}"\r\n'.encode("utf-8")
            )
            body.extend(b"Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document\r\n\r\n")
            body.extend(path.read_bytes())
            body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))
    request = urllib.request.Request(
        f"{BOT_API}/bot{token}/{method}",
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    proxy = env("SOCIAL_PROXY")
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy}) if proxy else urllib.request.ProxyHandler()
    )
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with opener.open(request, timeout=90) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not payload.get("ok"):
                raise RuntimeError(f"Telegram API {method} rejected: {payload.get('description', 'unknown error')}")
            return payload
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"Telegram API {method} HTTP {error.code}: {detail}") from error
        except urllib.error.URLError as error:
            last_err = error
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Telegram API {method} connection failed: {last_err}")


def send_text(token: str, admin: int, text: str) -> None:
    msg = truncate_tg(text, 3950)
    if dry_run():
        print(f"\n=== [СООБЩЕНИЕ 1 -> {admin}] ({len(msg)} симв.) ===\n{msg}")
        return
    result = api_call(token, "sendMessage", {"chat_id": admin, "text": msg, "disable_web_page_preview": "true"})
    log.info("Media digest message sent to %s: %s", admin, result.get("result", {}).get("message_id"))


def send_docx(token: str, admin: int, path: Path, caption: str) -> None:
    cap = truncate_tg(caption, 1000)
    if dry_run():
        print(f"\n=== [СООБЩЕНИЕ 2 (DOCX) -> {admin}: {path.name}] ({len(cap)} симв.) ===\n{cap}")
        return
    result = api_call(token, "sendDocument", {"chat_id": admin, "caption": cap}, {"document": path})
    log.info("Media digest document sent to %s: %s (%s)", admin, path.name, result.get("result", {}).get("message_id"))


def script_number(path: Path) -> int:
    match = re.match(r"scenariy-(\d+)-", path.name)
    if not match:
        raise ValueError(f"Unexpected script name: {path.name}")
    return int(match.group(1))


def research_stamp(path: Path) -> str:
    match = re.search(r"(\d{8}-\d{4})", path.name)
    return match.group(1) if match else ""


def norm_title(title: str) -> str:
    return re.sub(r"[^\w]+", " ", title.lower()).strip()


def clean_md_inline(line: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", line)
    text = text.replace("**", "").replace("__", "")
    return text.strip()


def research_digest(path: Path) -> str:
    raw = path.read_text(encoding="utf-8")
    block = re.search(r"<!--\s*TG_DIGEST_START\s*-->(.*?)<!--\s*TG_DIGEST_END\s*-->", raw, flags=re.S)
    if block and block.group(1).strip():
        return truncate_tg(block.group(1).strip(), 3950)

    # Fallback для старых отчётов без маркера TG_DIGEST
    bullets: list[str] = []
    in_short_answer = False
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            in_short_answer = "Короткий ответ" in stripped
            continue
        match = re.match(r"[1-9]\.\s*\*\*(.+?):?\*\*\s*(.+)", stripped)
        if match:
            bullets.append(f"• {clean_md_inline(match.group(1))}: {clean_md_inline(match.group(2))}")
        elif in_short_answer and stripped.startswith("- "):
            bullets.append(f"• {clean_md_inline(stripped[2:])}")
        elif in_short_answer and stripped and not stripped.startswith("#"):
            bullets.append(clean_md_inline(stripped))

    body = "\n\n".join(bullets[:7]) if bullets else "Подробности в файле отчёта."
    stamp = research_stamp(path) or path.stem
    return truncate_tg(f"📡 Радар ИИ-новостей и идей Orsofey ({stamp})\n\n{body}", 3950)


def published_stats_line(number: int) -> str:
    db_path = Path(env("MEDIA_DIGEST_DB", str(ROOT / "data" / "bot.db")))
    if not db_path.exists():
        return ""
    code = f"yt_v{number}"
    try:
        with sqlite3.connect(db_path) as db:
            row = db.execute("SELECT views FROM content WHERE code=?", (code,)).fetchone()
            if not row or not row[0]:
                return ""
            return f"📊 Уже в CRM ({code}): {int(row[0])} просм."
    except sqlite3.Error:
        return ""


def first_spoken_hook(data: dict) -> str:
    blocks = data.get("blocks") or []
    if not blocks:
        return ""
    spoken = [
        line.strip()
        for line in blocks[0].get("lines", [])
        if line.strip() and not line.strip().startswith("[")
    ]
    return " ".join(spoken[:2])[:220]


def build_script_caption(number: int, data: dict) -> str:
    title = data.get("title", f"Ролик №{number}")
    dur = data.get("dur", "≈ 8 мин")
    cover = data.get("cover_text") or (data.get("thumb", "")[:70])
    hook = first_spoken_hook(data)
    shorts_cnt = len(data.get("shorts") or [])
    bot_code = data.get("bot_code") or f"yt_v{number}"

    lines = [
        f"🎬 Сценарий №{number} — под запись",
        f"📌 {title}",
        f"🖼 Обложка: {cover} · ⏱ {dur}",
    ]
    if data.get("why_shoot"):
        lines.append(f"📈 Аналитика: {str(data['why_shoot']).strip()[:220]}")
    if hook:
        lines.append(f"⚡ Хук (0–5 с): «{hook}»")

    screen_plan = data.get("screen_plan") or []
    if screen_plan:
        preview = "; ".join(str(x).strip() for x in screen_plan[:2])[:220]
        lines.append(f"🖥 Экран: {preview}")

    lines.append(f"✂ Шортсов внутри: {shorts_cnt} шт. · 🔗 Метка: ?start={bot_code}")
    stats = published_stats_line(number)
    if stats:
        lines.append(stats)
    return truncate_tg("\n".join(lines), 1000)


def seed_archive_baseline(state: dict, research_files: list[Path], scripts: list[Path]) -> None:
    """Помечает старый архив (до 09.12.2026 / сценарии <= 77) отправленным, чтобы не спамить старьём."""
    state.setdefault("research", {})
    state.setdefault("scripts", {})
    state.setdefault("titles", [])
    seen_titles = set(state["titles"])
    for r_path in research_files:
        stamp = research_stamp(r_path)
        if not stamp or stamp < ARCHIVE_RESEARCH_CUTOFF:
            state["research"][r_path.name] = fingerprint(r_path)
    for s_path in scripts:
        try:
            num = script_number(s_path)
        except ValueError:
            continue
        if num <= ARCHIVE_SCRIPT_CUTOFF:
            state["scripts"][s_path.name] = fingerprint(s_path)
            try:
                title = json.loads(s_path.read_text(encoding="utf-8")).get("title", "")
                if title:
                    seen_titles.add(norm_title(title))
            except (ValueError, OSError):
                pass
    state["titles"] = sorted(seen_titles)
    state["baseline_done"] = True


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    load_env()
    state = state_load()
    state.setdefault("research", {})
    state.setdefault("scripts", {})
    state.setdefault("titles", [])

    all_research = sorted(collect_files("research-zapadnye-idei-i-novosti-*.md"), key=lambda p: (research_stamp(p), p.name))
    all_scripts = sorted(collect_files("scenariy-*.json"), key=script_number)

    if not state.get("baseline_done"):
        seed_archive_baseline(state, all_research, all_scripts)
        state_save(state)

    pending_research = [p for p in all_research if state["research"].get(p.name) != fingerprint(p)]
    pending_scripts = [p for p in all_scripts if state["scripts"].get(p.name) != fingerprint(p)]

    if not pending_research and not pending_scripts:
        log.info("Media digest: no new research or scripts")
        return

    token = env("BOT_TOKEN")
    recipients = admins()
    if not dry_run() and (not token or not recipients):
        raise RuntimeError("BOT_TOKEN or ADMIN_IDS is missing")

    max_items = max(1, int(env("MEDIA_DIGEST_MAX_PER_RUN", "1") or "1"))
    research_to_send = pending_research[-max_items:]
    scripts_to_send = pending_scripts[-max_items:]

    # Если накопилось несколько промежуточных файлов, помечаем более старые, чтобы ушло ровно 2 сообщения последнего цикла
    for skipped_r in pending_research[:-max_items]:
        state["research"][skipped_r.name] = fingerprint(skipped_r)
    for skipped_s in pending_scripts[:-max_items]:
        state["scripts"][skipped_s.name] = fingerprint(skipped_s)

    for research in research_to_send:
        text = research_digest(research)
        for admin in recipients:
            send_text(token, admin, text)
        state["research"][research.name] = fingerprint(research)
        state_save(state)

    seen_titles = set(state.get("titles", []))
    for script in scripts_to_send:
        data = json.loads(script.read_text(encoding="utf-8"))
        number = script_number(script)
        title = data["title"]
        key = norm_title(title)
        if key in seen_titles:
            log.warning("Skip duplicate script #%s: %s", number, title)
            state["scripts"][script.name] = fingerprint(script)
            state_save(state)
            continue
        docx = script.with_suffix(".docx")
        if not docx.exists():
            raise FileNotFoundError(f"DOCX не найден для {script.name}: {docx}")
        caption = build_script_caption(number, data)
        for admin in recipients:
            send_docx(token, admin, docx, caption)
        seen_titles.add(key)
        state["titles"] = sorted(seen_titles)
        state["scripts"][script.name] = fingerprint(script)
        state_save(state)

    log.info(
        "Media digest done: research_sent=%s scripts_sent=%s dry_run=%s",
        len(research_to_send),
        len(scripts_to_send),
        dry_run(),
    )


if __name__ == "__main__":
    main()
