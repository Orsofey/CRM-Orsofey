"""Календарь публикаций и редактирование роликов, найденных вне кросспостинга.

Одна запись posts = одна карточка. Цели post_targets показываются внутри неё.
Синхронизированные content-ролики добавляются только если их метки нет среди целей поста.
"""
import json
import re
from . import db as dbm, publish, posting, social

STAGES = {"work": "В работе", "scheduled": "Запланировано", "published": "Опубликовано"}
PLATFORM_KEYS = {item["name"]: key for key, item in publish.PLATFORMS.items()}


def post_stage(post: dict) -> str:
    targets = post.get("targets") or []
    if any(t.get("status") in ("done", "edited", "limited", "deleted") for t in targets):
        return "published"
    return "work" if not targets else "scheduled"


def item_checks(post: dict) -> list[dict]:
    """Чек-лист для календаря: видео — сценарий/снято/выложено, пост — написан/выложен."""
    published = post.get("stage") == "published"
    if post.get("ptype") == "video":
        checks = [{"key": "script", "label": "сценарий", "done": bool((post.get("text") or "").strip() or published),
                   "next": "Написать сценарий"},
                  {"key": "shot", "label": "снято", "done": bool(post.get("media_ready") or published), "next": "Снять и загрузить"},
                  {"key": "published", "label": "выложено", "done": published, "next": "Опубликовать"}]
    else:
        checks = [{"key": "written", "label": "написан", "done": bool((post.get("text") or "").strip() or published),
                   "next": "Написать пост"},
                  {"key": "published", "label": "выложен", "done": published, "next": "Опубликовать"}]
    try:
        overrides = json.loads(post.get("checklist") or "{}")
    except (TypeError, ValueError):
        overrides = {}
    for check in checks:
        if check["key"] in overrides:
            check["done"] = bool(overrides[check["key"]])
    return checks


async def toggle_check(db, data: dict) -> bool:
    """Переключить ручной статус карточки, сохранив его независимо от автоматики."""
    entry_type = str(data.get("entry_type") or "")
    key = str(data.get("key") or "")
    if entry_type == "content":
        code = str(data.get("code") or "")
        row = await (await db.execute("SELECT kind,checklist FROM content WHERE code=?", (code,))).fetchone()
        if not row:
            raise ValueError("Публикация не найдена")
        ptype = "video" if row[0] in ("Видео", "Шортс", "Клип") else "text"
        table, identifier = "content", code
    elif entry_type == "post":
        pid = int(data.get("id") or 0)
        row = await (await db.execute("SELECT ptype,checklist FROM posts WHERE id=?", (pid,))).fetchone()
        if not row:
            raise ValueError("Публикация не найдена")
        ptype, table, identifier = row[0] or "video", "posts", pid
    else:
        raise ValueError("Недопустимый тип карточки")
    allowed = {"script", "shot", "published"} if ptype == "video" else {"written", "published"}
    if key not in allowed:
        raise ValueError("Недопустимый статус")
    try:
        overrides = json.loads(row[1] or "{}")
    except (TypeError, ValueError):
        overrides = {}
    done = bool(data.get("done"))
    overrides[key] = done
    await db.execute(f"UPDATE {table} SET checklist=? WHERE {'code' if table == 'content' else 'id'}=?",
                     (json.dumps(overrides, ensure_ascii=False), identifier))
    await db.commit()
    return done


async def list_items(db, limit: int = 500) -> list[dict]:
    cur = await db.execute("SELECT * FROM posts ORDER BY publish_at,id DESC LIMIT ?", (max(1, min(limit, 1000)),))
    items = [dict(row) for row in await cur.fetchall()]
    ids = [post["id"] for post in items]
    targets = {pid: [] for pid in ids}
    if ids:
        marks = ",".join("?" for _ in ids)
        cur = await db.execute(
            f"SELECT post_id,platform,status,code,url FROM post_targets WHERE post_id IN ({marks}) ORDER BY id", ids)
        for row in await cur.fetchall():
            targets[row[0]].append({"platform": row[1], "status": row[2], "code": row[3] or "", "url": row[4] or ""})
    for post in items:
        post["entry_type"] = "post"
        post["ptype"] = post.get("ptype") or "video"
        post["targets"] = targets[post["id"]]
        post["stage"] = post_stage(post)
        post["media_ready"] = bool(publish.post_files(post)) and not post.get("deleted_file")
        post["checks"] = item_checks(post)
        post["cover_url"] = publish.file_url({"token": post["cover"], "name": "cover.jpg"}) if post.get("cover") else ""
        post.pop("files", None)
        post.pop("file", None)
        post.pop("token", None)

    # Ролики, добавленные не через кросспостинг. Метки целей уже представлены карточкой posts.
    cur = await db.execute(
        "SELECT code,platform,kind,title,url,cover,ext_id,video_ext,published_at,created_at,account,synced,description,tags,checklist FROM content "
        "WHERE code NOT IN (SELECT code FROM post_targets WHERE code IS NOT NULL) "
        "AND (COALESCE(url,'')!='' OR ext_id IS NOT NULL OR published_at IS NOT NULL) "
        "ORDER BY COALESCE(published_at,created_at,0) DESC LIMIT 1000")
    external = []
    for row in [dict(r) for r in await cur.fetchall()]:
        platform = PLATFORM_KEYS.get(row.get("platform"), row.get("platform") or "")
        row.update(entry_type="content", id=None, ptype="video" if row.get("kind") in ("Видео", "Шортс", "Клип") else "text",
                   text="", publish_at=row.get("published_at") or row.get("created_at") or dbm.now(), stage="published",
                   cover_url=row.get("cover") or "", media_ready=row.get("kind") not in ("Пост", "Текст"), related=[],
                   targets=[{"platform": platform, "status": "done", "code": row["code"], "url": row.get("url") or ""}])
        if platform == "yt" and row["publish_at"] > dbm.now():
            row["stage"] = "scheduled"
            row["targets"][0]["status"] = "scheduled"
        row["checks"] = item_checks(row)
        title_key = re.sub(r"[^\wа-яё]+", " ", (row.get("title") or "").lower()).strip()
        group_key = (row["stage"], title_key, int(row["publish_at"] // 86400)) if title_key else None
        duplicate = next((item for item in external if group_key and item.get("_group") == group_key
                          and all(t["platform"] != platform for t in item["targets"])), None)
        if duplicate:
            duplicate["targets"].append(row["targets"][0])
            duplicate["related"].append({"code": row["code"], "key": platform, "platform": row.get("platform"),
                                         "title": row.get("title") or "", "url": row.get("url") or ""})
            if not duplicate["cover_url"]:
                duplicate["cover_url"] = row["cover_url"]
        else:
            row["_group"] = group_key
            external.append(row)
    for row in external:
        row.pop("_group", None)
    items.extend(external)
    items.sort(key=lambda item: (item.get("publish_at") or 0, item.get("id") or 0, item.get("code") or ""), reverse=True)
    return items


async def create_idea(db, data: dict) -> int:
    title = str(data.get("title") or "").strip()[:200]
    if not title:
        raise ValueError("Напиши название ролика")
    publish_at = int(data.get("publish_at") or 0) or dbm.now()
    text = str(data.get("text") or "").strip()[:5000]
    ptype = str(data.get("ptype") or "video")
    if ptype not in ("video", "text"):
        raise ValueError("Недопустимый тип публикации")
    cur = await db.execute(
        "INSERT INTO posts(title,text,kind,ptype,files,publish_at,created_at,adult,tags,source,cover) "
        "VALUES(?,?,'short',?,'[]',?,?,'','','','')",
        (title, text, ptype, publish_at, dbm.now()))
    await db.commit()
    return cur.lastrowid


def _with_tags(text: str, old_tags: str, new_tags: str) -> str:
    text, old_tags, new_tags = (text or "").strip(), (old_tags or "").strip(), (new_tags or "").strip()
    if old_tags and old_tags in text:
        return text.replace(old_tags, new_tags).strip()
    if new_tags and new_tags not in text:
        return (text + "\n\n" + new_tags).strip()
    return text


async def _sync_captions(db, pid: int, data: dict, bot=None) -> list[str]:
    """Обновить подписи всех целей, применив изменения к опубликованным через доступные API."""
    cur = await db.execute("SELECT * FROM post_targets WHERE post_id=?", (pid,))
    warnings = []
    for row in [dict(r) for r in await cur.fetchall()]:
        if row["status"] == "deleted":
            continue
        cap = json.loads(row["caption"] or "{}")
        original = cap.get("wall_text", cap.get("text", ""))
        old_tags = cap.get("tags") or ""
        if "title" in data:
            cap["title"] = data["title"]
        if "tags" in data:
            cap["tags"] = data["tags"]
        if "text" in data or "tags" in data:
            cap["text"] = _with_tags(data.get("text", original), old_tags, data.get("tags", old_tags))
        if row["platform"] == "vk":
            cap["wall_text"] = cap.get("text", "")
        if row["status"] in ("scheduled", "ready", "error"):
            await publish.update_caption(db, row["id"], cap)
            continue
        if row["status"] not in ("done", "edited", "limited"):
            continue
        if publish.editable(row):
            try:
                await publish.edit_published(db, bot, row["id"], cap.get("text", ""), original,
                                             title=cap.get("title") or data.get("title") or "", source=cap.get("source") or "")
            except Exception as exc:
                warnings.append(f"{publish.PLATFORMS[row['platform']]['name']}: {exc}")
        else:
            await db.execute("UPDATE post_targets SET caption=?,status='edited',updated_at=? WHERE id=?",
                             (json.dumps(cap, ensure_ascii=False), dbm.now(), row["id"]))
            warnings.append(f"{publish.PLATFORMS[row['platform']]['name']}: примени новый текст вручную")
    await db.commit()
    return warnings


async def update_item(db, pid: int, data: dict, bot=None) -> list[str]:
    current = await publish.get_post(db, pid)
    if not current:
        raise ValueError("Публикация не найдена")
    fields, values = [], []
    for key in ("title", "text", "tags", "publish_at", "cover"):
        if key not in data:
            continue
        fields.append(f"{key}=?")
        if key == "cover":
            cover = str(data.get(key) or "").strip()
            if cover:
                publish.cover_path(cover)
            values.append(cover)
        elif key == "publish_at":
            values.append(int(data.get(key) or 0) or dbm.now())
        else:
            limit = 200 if key == "title" else 1000 if key == "tags" else 5000
            values.append(str(data.get(key) or "").strip()[:limit])
    if not fields:
        return []
    values.append(pid)
    await db.execute("UPDATE posts SET " + ",".join(fields) + " WHERE id=?", values)
    await db.commit()
    warnings = await _sync_captions(db, pid, data, bot) if any(key in data for key in ("title", "text", "tags")) else []
    if "cover" in data and str(data.get("cover") or "") != (current.get("cover") or "") and data.get("cover"):
        warnings.extend(await publish.apply_post_cover(db, pid, str(data["cover"])))
    if "publish_at" in data and int(data["publish_at"] or 0) != int(current.get("publish_at") or 0) \
            and any(t["status"] in ("done", "edited", "limited") for t in current["targets"]):
        warnings.append("Дата в календаре изменена; время публикации в соцсети остаётся прежним")
    return warnings


async def _external_account(db, item: dict) -> dict:
    if not item.get("account"):
        raise ValueError("Аккаунт соцсети не подключён для редактирования")
    account = await social.get_account(db, item["account"])
    if not account:
        raise ValueError("Аккаунт соцсети отключён — подключи его в Настройках ещё раз")
    return account


async def get_external(db, code: str, bot=None) -> dict | None:
    cur = await db.execute("SELECT * FROM content WHERE code=?", (code,))
    row = await cur.fetchone()
    if not row:
        return None
    item = dict(row)
    key = PLATFORM_KEYS.get(item.get("platform"), "")
    result = {"code": code, "platform": item.get("platform"), "key": key, "title": item.get("title") or "",
              "text": item.get("description") or "", "tags": item.get("tags") or "", "url": item.get("url") or "",
              "cover_url": item.get("cover") or "", "publish_at": item.get("published_at") or item.get("created_at") or 0,
              "can_api": False, "reason": publish.EDIT_HINT.get(key, "Измени публикацию в соцсети")}
    if key not in ("yt", "vk", "tg"):
        return result
    try:
        account = await _external_account(db, item)
        settings = await dbm.get_settings(db)
        proxy = social.proxy_url(settings)
        if key == "yt":
            snippet = await posting.yt_details(db, account, (item.get("ext_id") or "").split(":")[-1], settings, proxy)
            result.update(title=snippet.get("title") or result["title"], text=snippet.get("description") or result["text"],
                          tags=" ".join(snippet.get("tags") or result["tags"].split()))
        elif key == "vk":
            result.update(await posting.vk_content_details(db, account, item, settings, proxy))
        else:
            if not bot:
                raise ValueError("Telegram-бот недоступен для редактирования")
        result["can_api"] = True
    except (ValueError, posting.PostError) as exc:
        result["error"] = str(exc)
    return result


async def update_external(db, code: str, data: dict, bot=None):
    cur = await db.execute("SELECT * FROM content WHERE code=?", (code,))
    row = await cur.fetchone()
    if not row:
        raise ValueError("Ролик не найден")
    item = dict(row)
    key = PLATFORM_KEYS.get(item.get("platform"), "")
    title = str(data.get("title") or "").strip()[:200]
    text = str(data.get("text") or "").strip()[:5000]
    tags = re.sub(r"\s+", " ", str(data.get("tags") or "").strip())[:1000]
    if not title:
        raise ValueError("Напиши название")
    text = _with_tags(text, item.get("tags") or "", tags)
    cover = str(data.get("cover") or "").strip()
    if cover:
        publish.cover_path(cover)
        if key not in ("yt", "vk"):
            raise ValueError(f"{item.get('platform')}: обложка видео через API не меняется")
    if key in ("yt", "vk", "tg"):
        account = await _external_account(db, item)
        settings = await dbm.get_settings(db)
        proxy = social.proxy_url(settings)
        if key == "yt":
            await posting.yt_edit(db, account, {"ext": item.get("ext_id") or ""}, settings, text,
                                  title=title, cover=cover, tags=tags, proxy=proxy)
        elif key == "vk":
            await posting.vk_content_edit(db, account, item, settings, text, title=title, cover=cover, proxy=proxy)
        elif key == "tg" and bot:
            message_id = int((item.get("ext_id") or "").rsplit("/", 1)[-1])
            chat_id = (item.get("account") and account["data"].get("chat_id")) or account.get("ext")
            if not chat_id:
                raise ValueError("Telegram: не помню id канала — обнови аккаунт в Настройках")
            if len(text) > (1024 if item.get("kind") in ("Видео", "Фото") else 4096):
                raise ValueError("Telegram: слишком длинный текст")
            try:
                if item.get("kind") in ("Видео", "Фото"):
                    await bot.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=text)
                else:
                    await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
            except Exception as exc:
                raise ValueError(f"Telegram: {exc}") from exc
    cover_url = publish.file_url({"token": cover, "name": "cover.jpg"}) if cover else item.get("cover")
    publish_at = int(data.get("publish_at") or 0) or item.get("published_at") or item.get("created_at")
    if item.get("platform") == "YouTube" and item.get("published_at"):
        publish_at = item["published_at"]
    await db.execute("UPDATE content SET title=?,description=?,tags=?,cover=?,published_at=? WHERE code=?",
                     (title, text, tags, cover_url, publish_at, code))
    await db.commit()
