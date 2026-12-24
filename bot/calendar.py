"""Календарь публикаций и редактирование роликов, найденных вне кросспостинга.

Одна запись posts = одна карточка. Цели post_targets показываются внутри неё.
Синхронизированные content-ролики добавляются только если их метки нет среди целей поста.
"""
import re
from . import db as dbm, publish, posting, social

STAGES = {"work": "В работе", "scheduled": "Запланировано", "published": "Опубликовано"}
PLATFORM_KEYS = {item["name"]: key for key, item in publish.PLATFORMS.items()}


def post_stage(post: dict) -> str:
    targets = post.get("targets") or []
    if any(t.get("status") in ("done", "edited", "limited", "deleted") for t in targets):
        return "published"
    return "work" if not targets else "scheduled"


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
        post["cover_url"] = publish.file_url({"token": post["cover"], "name": "cover.jpg"}) if post.get("cover") else ""
        post["media_ready"] = bool(publish.post_files(post)) and not post.get("deleted_file")
        post.pop("files", None)
        post.pop("file", None)
        post.pop("token", None)

    # Ролики, добавленные не через кросспостинг. Метки целей уже представлены карточкой posts.
    cur = await db.execute(
        "SELECT code,platform,kind,title,url,cover,ext_id,video_ext,published_at,created_at,account,synced FROM content "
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
        title_key = re.sub(r"[^\wа-яё]+", " ", (row.get("title") or "").lower()).strip()
        group_key = (title_key, int(row["publish_at"] // 86400)) if title_key else None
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
    cur = await db.execute(
        "INSERT INTO posts(title,text,kind,ptype,files,publish_at,created_at,adult,tags,source,cover) "
        "VALUES(?,?,'short','text','[]',?,?,'','','','')",
        (title, text, publish_at, dbm.now()))
    await db.commit()
    return cur.lastrowid


async def update_item(db, pid: int, data: dict) -> list[str]:
    current = await publish.get_post(db, pid)
    if not current:
        raise ValueError("Публикация не найдена")
    fields, values = [], []
    for key in ("title", "text", "publish_at", "cover"):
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
            values.append(str(data.get(key) or "").strip()[:200 if key == "title" else 5000])
    if not fields:
        return []
    values.append(pid)
    await db.execute("UPDATE posts SET " + ",".join(fields) + " WHERE id=?", values)
    await db.commit()
    if "cover" in data and str(data.get("cover") or "") != (current.get("cover") or "") and data.get("cover"):
        return await publish.apply_post_cover(db, pid, str(data["cover"]))
    return []


async def _external_account(db, item: dict) -> dict:
    if not item.get("account"):
        raise ValueError("Аккаунт соцсети не подключён для редактирования")
    account = await social.get_account(db, item["account"])
    if not account:
        raise ValueError("Аккаунт соцсети отключён — подключи его в Настройках ещё раз")
    return account


async def get_external(db, code: str) -> dict | None:
    cur = await db.execute("SELECT * FROM content WHERE code=?", (code,))
    row = await cur.fetchone()
    if not row:
        return None
    item = dict(row)
    key = PLATFORM_KEYS.get(item.get("platform"), "")
    result = {"code": code, "platform": item.get("platform"), "key": key, "title": item.get("title") or "",
              "text": "", "url": item.get("url") or "", "cover_url": item.get("cover") or "",
              "can_api": False, "reason": publish.EDIT_HINT.get(key, "Измени публикацию в соцсети")}
    if key not in ("yt", "vk"):
        return result
    try:
        account = await _external_account(db, item)
        settings = await dbm.get_settings(db)
        proxy = social.proxy_url(settings)
        if key == "yt":
            snippet = await posting.yt_details(db, account, (item.get("ext_id") or "").split(":")[-1], settings, proxy)
            result.update(title=snippet.get("title") or result["title"], text=snippet.get("description") or "")
        else:
            result.update(await posting.vk_content_details(db, account, item, settings, proxy))
        result["can_api"] = True
    except (ValueError, posting.PostError) as exc:
        result["error"] = str(exc)
    return result


async def update_external(db, code: str, data: dict):
    cur = await db.execute("SELECT * FROM content WHERE code=?", (code,))
    row = await cur.fetchone()
    if not row:
        raise ValueError("Ролик не найден")
    item = dict(row)
    key = PLATFORM_KEYS.get(item.get("platform"), "")
    if key not in ("yt", "vk"):
        raise ValueError(publish.EDIT_HINT.get(key, "Эта соцсеть не даёт изменить публикацию через API"))
    title = str(data.get("title") or "").strip()[:200]
    text = str(data.get("text") or "").strip()[:5000]
    if not title:
        raise ValueError("Напиши название")
    cover = str(data.get("cover") or "").strip()
    if cover:
        publish.cover_path(cover)
    account = await _external_account(db, item)
    settings = await dbm.get_settings(db)
    proxy = social.proxy_url(settings)
    if key == "yt":
        await posting.yt_edit(db, account, {"ext": item.get("ext_id") or ""}, settings, text,
                              title=title, cover=cover, proxy=proxy)
    else:
        await posting.vk_content_edit(db, account, item, settings, text, title=title, cover=cover, proxy=proxy)
    cover_url = publish.file_url({"token": cover, "name": "cover.jpg"}) if cover else item.get("cover")
    await db.execute("UPDATE content SET title=?,cover=? WHERE code=?", (title, cover_url, code))
    await db.commit()
