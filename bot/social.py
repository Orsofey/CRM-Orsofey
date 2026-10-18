"""Автоподгрузка контента из соцсетей: один раз указал канал — дальше все ролики и статистика приходят сами.

YouTube: все видео и шортсы канала (до 500 последних) с просмотрами, лайками и комментариями.
VK: посты и видео со стены сообщества/страницы (до 300 последних) с просмотрами.

Метка ролика берётся из ссылки на бота в его описании (t.me/бот?start=yts_v12_3) — так просмотры
и люди из бота сходятся в одной карточке. Если ссылки нет, ролик всё равно попадает в «Контент» (метка
yt_<id>/yts_<id>/vk_<id>) — его просмотры считаются в охват платформы.
"""
import json, logging, re
from . import db as dbm
from .config import cfg

log = logging.getLogger(__name__)
H = 3600
SYNC_EVERY = 3 * H
START_RE = re.compile(r"t\.me/[A-Za-z0-9_]{3,}\?start=([A-Za-z0-9_\-]{1,64})", re.I)
DUR_RE = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")
SHORT_MAX_S = 180   # шортсы на YouTube — до 3 минут


class SyncError(Exception):
    pass


def duration_s(iso: str) -> int:
    m = DUR_RE.fullmatch(iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def codes_in(text: str) -> list[str]:
    out = []
    for c in START_RE.findall(text or ""):
        if c not in out:
            out.append(c)
    return out


def parse_yt_channel(s: str) -> tuple[str, str]:
    """Ссылка/handle/id канала → ('id', 'UC…') или ('handle', '@name')."""
    s = (s or "").strip()
    m = re.search(r"youtube\.com/channel/(UC[\w-]{20,})", s)
    if m:
        return "id", m.group(1)
    if re.fullmatch(r"UC[\w-]{20,}", s):
        return "id", s
    m = re.search(r"youtube\.com/(@[\w.\-]+)", s)
    if m:
        return "handle", m.group(1)
    m = re.search(r"youtube\.com/(?:c|user)/([\w.\-]+)", s)
    if m:
        return "handle", "@" + m.group(1)
    s = s.split("?")[0].strip("/ ")
    return "handle", s if s.startswith("@") else "@" + s


def parse_vk_owner(s: str) -> str:
    """Ссылка на сообщество/страницу VK → короткое имя или id (club123 / public123 / id123 / orsofey)."""
    s = (s or "").strip()
    m = re.search(r"vk\.(?:com|ru)/([\w.]+)", s)
    if m:
        s = m.group(1)
    return s.split("?")[0].strip("/ @")


def assign_codes(items: list[dict], default_code) -> None:
    """Каждому ролику — метку из его описания. Метка, которая стоит сразу в нескольких роликах
    (например, общая ссылка tt_bio в шапке описания), не годится — такой ролик получает свою метку."""
    seen: dict[str, int] = {}
    for it in items:
        for c in it["codes"]:
            seen[c] = seen.get(c, 0) + 1
    for it in items:
        own = [c for c in it["codes"] if seen[c] == 1 and not c.lower().endswith("_bio")]
        it["code"] = own[0] if own else default_code(it)


async def upsert_items(db, items: list[dict], source: str) -> int:
    """Записать ролики в «Контент». Если ролик раньше жил под другой меткой — переносим на новую."""
    n = 0
    for it in items:
        code = dbm.clean_code(it["code"])
        if not code:
            continue
        cur = await db.execute("SELECT code FROM content WHERE ext_id=?", (it["ext_id"],))
        for (old,) in await cur.fetchall():
            if old != code:
                await db.execute("DELETE FROM content WHERE code=? AND synced=?", (old, source))
        await db.execute(
            "INSERT INTO content(code, platform, kind, title, url, keyword, views, views_at, published_at, created_at, "
            "ext_id, likes, comments, synced) VALUES(?,?,?,?,?,'',?,?,?,?,?,?,?,?) "
            "ON CONFLICT(code) DO UPDATE SET platform=excluded.platform, kind=excluded.kind, "
            "title=CASE WHEN content.title IS NULL OR content.title='' OR content.synced IS NOT NULL THEN excluded.title ELSE content.title END, "
            "url=excluded.url, views=excluded.views, views_at=excluded.views_at, published_at=excluded.published_at, "
            "ext_id=excluded.ext_id, likes=excluded.likes, comments=excluded.comments, synced=excluded.synced",
            (code, it["platform"], it["kind"], it["title"][:200], it["url"], int(it["views"] or 0), dbm.now(),
             it.get("published_at"), dbm.now(), it["ext_id"], int(it.get("likes") or 0), int(it.get("comments") or 0), source))
        n += 1
    await db.commit()
    return n


def _iso_ts(s: str | None) -> int | None:
    import datetime as dt
    try:
        return int(dt.datetime.fromisoformat((s or "").replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


# ------------------------------------------------------------------ YouTube
YT = "https://www.googleapis.com/youtube/v3/"


async def youtube_sync(db, fetch, key: str, channel: str, max_videos: int = 500) -> dict:
    """fetch(url, params) -> dict (JSON). Возвращает сводку для «Настроек»."""
    kind, val = parse_yt_channel(channel)
    params = {"part": "snippet,contentDetails,statistics", "key": key}
    params["id" if kind == "id" else "forHandle"] = val
    data = await fetch(YT + "channels", params)
    _yt_err(data)
    if not isinstance(data, dict):
        raise SyncError("YouTube не ответил — попробую позже")
    if not data.get("items"):
        raise SyncError(f"Канал «{channel}» не найден — проверь ссылку")
    ch = data["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while len(ids) < max_videos:
        p = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50, "key": key}
        if token:
            p["pageToken"] = token
        page = await fetch(YT + "playlistItems", p)
        _yt_err(page)
        ids += [i["contentDetails"]["videoId"] for i in page.get("items", [])]
        token = page.get("nextPageToken")
        if not token:
            break
    items = []
    for i in range(0, len(ids), 50):
        vs = await fetch(YT + "videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50]), "key": key})
        _yt_err(vs)
        for v in vs.get("items", []):
            sn, st = v.get("snippet", {}), v.get("statistics", {})
            short = 0 < duration_s(v.get("contentDetails", {}).get("duration", "")) <= SHORT_MAX_S
            items.append({
                "ext_id": "yt:" + v["id"], "vid": v["id"], "short": short,
                "platform": "YouTube", "kind": "Шортс" if short else "Видео",
                "title": sn.get("title", ""), "codes": codes_in(sn.get("description", "")),
                "url": f"https://youtube.com/shorts/{v['id']}" if short else f"https://youtu.be/{v['id']}",
                "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)), "published_at": _iso_ts(sn.get("publishedAt")),
            })
    assign_codes(items, lambda it: ("yts_" if it["short"] else "yt_") + it["vid"])
    n = await upsert_items(db, items, "youtube")
    st = ch.get("statistics", {})
    return {"ok": True, "title": ch.get("snippet", {}).get("title", ""), "subscribers": int(st.get("subscriberCount", 0) or 0),
            "channel_views": int(st.get("viewCount", 0) or 0), "videos": n,
            "linked": sum(1 for it in items if it["codes"] and not it["code"].endswith(it["vid"])),
            "shorts": sum(1 for it in items if it["short"])}


def _yt_err(data: dict):
    if data is None:
        raise SyncError("YouTube не ответил — попробую позже")
    if isinstance(data, dict) and data.get("error"):
        e = data["error"]
        msg = e.get("message", "") if isinstance(e, dict) else str(e)
        reason = ""
        try:
            reason = e["errors"][0]["reason"]
        except Exception:
            pass
        if reason in ("keyInvalid", "badRequest") or "API key not valid" in msg:
            raise SyncError("Ключ YouTube API не подходит — проверь, что скопирован целиком")
        if "has not been used" in msg or reason == "accessNotConfigured":
            raise SyncError("В Google Cloud не включён «YouTube Data API v3» для этого ключа")
        if reason == "quotaExceeded":
            raise SyncError("Исчерпан дневной лимит YouTube API — попробую позже")
        raise SyncError("YouTube: " + re.sub(r"<[^>]+>", "", msg)[:200])


# ------------------------------------------------------------------ VK
VK = "https://api.vk.com/method/"
VK_V = "5.199"


async def vk_sync(db, fetch, token: str, owner: str, max_posts: int = 300) -> dict:
    name = parse_vk_owner(owner)
    base = {"access_token": token, "v": VK_V}
    m = re.fullmatch(r"(club|public|id)(\d+)", name)
    if m:
        owner_id = -int(m.group(2)) if m.group(1) != "id" else int(m.group(2))
        title = name
    else:
        r = await fetch(VK + "utils.resolveScreenName", dict(base, screen_name=name))
        _vk_err(r)
        obj = r.get("response") or {}
        if not obj:
            raise SyncError(f"VK: «{owner}» не найдено — проверь ссылку")
        owner_id = -int(obj["object_id"]) if obj.get("type") in ("group", "page", "event") else int(obj["object_id"])
        title = name
    items, offset = [], 0
    while offset < max_posts:
        r = await fetch(VK + "wall.get", dict(base, owner_id=owner_id, count=100, offset=offset))
        _vk_err(r)
        resp = r.get("response") or {}
        posts = resp.get("items", [])
        for p in posts:
            if p.get("is_pinned") and offset:
                continue
            vids = [a["video"] for a in p.get("attachments", []) if a.get("type") == "video" and a.get("video")]
            text = p.get("text", "") + " " + " ".join(v.get("description", "") for v in vids)
            views = (p.get("views") or {}).get("count", 0)
            if vids:
                v = vids[0]
                clip = v.get("type") == "short_video" or "clip" in str(v.get("type", ""))
                views = max(views, int(v.get("views", 0) or 0))
                items.append({"ext_id": f"vk:{owner_id}_{p['id']}", "pid": p["id"], "platform": "VK",
                              "kind": "Клип" if clip else "Видео", "clip": clip,
                              "title": v.get("title") or p.get("text", "")[:80], "codes": codes_in(text),
                              "url": f"https://vk.com/wall{owner_id}_{p['id']}", "views": views,
                              "likes": (p.get("likes") or {}).get("count", 0), "comments": (p.get("comments") or {}).get("count", 0),
                              "published_at": p.get("date")})
            else:
                items.append({"ext_id": f"vk:{owner_id}_{p['id']}", "pid": p["id"], "platform": "VK", "kind": "Пост", "clip": False,
                              "title": (p.get("text") or "Пост без текста").split("\n")[0][:80], "codes": codes_in(text),
                              "url": f"https://vk.com/wall{owner_id}_{p['id']}", "views": views,
                              "likes": (p.get("likes") or {}).get("count", 0), "comments": (p.get("comments") or {}).get("count", 0),
                              "published_at": p.get("date")})
        offset += 100
        if len(posts) < 100 or offset >= resp.get("count", 0):
            break
    assign_codes(items, lambda it: (("vkc_" if it["clip"] else "vk_") if it["kind"] != "Пост" else "vkp_") + str(it["pid"]))
    n = await upsert_items(db, items, "vk")
    return {"ok": True, "title": title, "videos": n, "linked": sum(1 for it in items if it["code"] in it["codes"])}


def _vk_err(r: dict):
    if not isinstance(r, dict):
        raise SyncError("VK не ответил — попробую позже")
    if r.get("error"):
        e = r["error"]
        code, msg = e.get("error_code"), e.get("error_msg", "")
        if code == 5:
            raise SyncError("VK: токен не подходит — создай сервисный ключ заново")
        if code in (15, 30):
            raise SyncError("VK: стена закрыта — сделай сообщество открытым или используй его короткую ссылку")
        raise SyncError(f"VK: {msg}"[:200])


# ------------------------------------------------------------------ Запуск
def _http_fetch():
    import aiohttp

    async def fetch(url, params):
        async with aiohttp.ClientSession() as s:
            async with s.get(url, params={k: str(v) for k, v in params.items()}, timeout=aiohttp.ClientTimeout(total=30)) as r:
                try:
                    return await r.json(content_type=None)
                except Exception:
                    raise SyncError(f"Сервер ответил {r.status}, а не данными — возможно, сайт недоступен с хостинга")
    return fetch


async def _run(db, name: str, coro):
    try:
        res = await coro
        res["at"] = dbm.now()
    except SyncError as e:
        res = {"ok": False, "error": str(e), "at": dbm.now()}
    except Exception as e:
        log.exception("Синхронизация %s", name)
        res = {"ok": False, "error": f"Не удалось связаться ({type(e).__name__}) — проверю ещё раз через 3 часа", "at": dbm.now()}
    await dbm.set_setting(db, f"{name}_status", json.dumps(res, ensure_ascii=False))
    return res


async def sync_all(db, fetch=None, force: bool = False, only: str | None = None) -> dict:
    """Синхронизировать всё, что подключено (или только only='yt'/'vk'). Без force — не чаще раза в 3 часа."""
    s = await dbm.get_settings(db)
    if not force and dbm.now() - int(s.get("social_sync_at") or 0) < SYNC_EVERY:
        return {}
    if not only:
        await dbm.set_setting(db, "social_sync_at", dbm.now())
    fetch = fetch or _http_fetch()
    out = {}
    yt_key = s.get("yt_api_key") or cfg.yt_api_key
    if s.get("yt_channel") and yt_key and only in (None, "yt"):
        out["yt"] = await _run(db, "yt", youtube_sync(db, fetch, yt_key, s["yt_channel"]))
    if s.get("vk_owner") and s.get("vk_token") and only in (None, "vk"):
        out["vk"] = await _run(db, "vk", vk_sync(db, fetch, s["vk_token"], s["vk_owner"]))
    return out


async def status(db) -> dict:
    s = await dbm.get_settings(db)

    def st(k):
        try:
            return json.loads(s.get(f"{k}_status") or "null")
        except ValueError:
            return None
    key = s.get("yt_api_key") or cfg.yt_api_key
    return {
        "yt": {"channel": s.get("yt_channel", ""), "key_set": bool(key), "key_tail": key[-4:] if key else "", "status": st("yt")},
        "vk": {"owner": s.get("vk_owner", ""), "token_set": bool(s.get("vk_token")), "status": st("vk")},
        "next_at": int(s.get("social_sync_at") or 0) + SYNC_EVERY,
    }
