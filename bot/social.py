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


async def keyword_map(db) -> list[tuple[str, str, str]]:
    """Кодовые слова из «Контента»: (СЛОВО, метка, платформа)."""
    cur = await db.execute("SELECT code, keyword FROM content WHERE keyword IS NOT NULL AND keyword != ''")
    return [(kw.strip().upper(), code, dbm.parse_code(code)[0]) for code, kw in await cur.fetchall() if kw.strip()]


def assign_codes(items: list[dict], default_code, keywords: list | None = None) -> None:
    """Каждому ролику — метку из его описания. Метка, которая стоит сразу в нескольких роликах
    (например, общая ссылка tt_bio в шапке описания), не годится — такой ролик получает свою метку.
    Нет ссылки — ищем в описании кодовое слово этой же платформы («напиши боту АГЕНТ12»)."""
    seen: dict[str, int] = {}
    for it in items:
        for c in it["codes"]:
            seen[c] = seen.get(c, 0) + 1
    kw_used: dict[str, int] = {}
    for it in items:
        own = [c for c in it["codes"] if seen[c] == 1 and not c.lower().endswith("_bio")]
        it["code"] = own[0] if own else None
        if not it["code"] and keywords:
            words = set(re.findall(r"[\wА-ЯЁ]+", (it.get("text") or "").upper()))
            for kw, code, plat in keywords:
                if plat == it["platform"] and kw in words:
                    it["code"], it["by_kw"] = code, True
                    kw_used[code] = kw_used.get(code, 0) + 1
                    break
    for it in items:
        if it.get("by_kw") and kw_used.get(it["code"], 0) > 1:
            it["code"] = None          # одно слово в нескольких роликах — не угадываем
        if not it["code"]:
            it["code"], it["default"] = default_code(it), True


async def upsert_items(db, items: list[dict], source: str) -> int:
    """Записать ролики в «Контент». Если ролик раньше жил под другой меткой — переносим на новую."""
    n = 0
    for it in items:
        code = dbm.clean_code(it["code"])
        if not code:
            continue
        cur = await db.execute("SELECT code FROM content WHERE ext_id=?", (it["ext_id"],))
        olds = [r[0] for r in await cur.fetchall()]
        if it.get("default") and any(re.search(r"_p\d+$", o) for o in olds):
            code = next(o for o in olds if re.search(r"_p\d+$", o))   # ролик из «Публикации» — метка остаётся его
        for old in olds:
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
        # снимок статистики для графиков роста (пишем, только если цифры изменились)
        cur = await db.execute("SELECT views, likes, comments FROM content_stats WHERE code=? ORDER BY id DESC LIMIT 1", (code,))
        last = await cur.fetchone()
        now_vals = (int(it["views"] or 0), int(it.get("likes") or 0), int(it.get("comments") or 0))
        if last is None or tuple(last) != now_vals:
            await db.execute("INSERT INTO content_stats(code, at, views, likes, comments) VALUES(?,?,?,?,?)",
                             (code, dbm.now()) + now_vals)
    await db.commit()
    return n


async def record_channel(db, platform: str, followers: int | None, views: int | None = None, extra: dict | None = None):
    """Снимок подписчиков канала (раз в синхронизацию) — для графика роста аудитории."""
    if followers is None:
        return
    await db.execute("INSERT INTO channel_stats(platform, at, followers, views, extra) VALUES(?,?,?,?,?)",
                     (platform, dbm.now(), int(followers), int(views or 0), json.dumps(extra, ensure_ascii=False) if extra else None))
    await db.commit()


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
                "text": sn.get("title", "") + " " + sn.get("description", ""),
                "url": f"https://youtube.com/shorts/{v['id']}" if short else f"https://youtu.be/{v['id']}",
                "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)), "published_at": _iso_ts(sn.get("publishedAt")),
            })
    assign_codes(items, lambda it: ("yts_" if it["short"] else "yt_") + it["vid"], await keyword_map(db))
    n = await upsert_items(db, items, "youtube")
    st = ch.get("statistics", {})
    await record_channel(db, "YouTube", int(st.get("subscriberCount", 0) or 0), int(st.get("viewCount", 0) or 0))
    return {"ok": True, "title": ch.get("snippet", {}).get("title", ""), "subscribers": int(st.get("subscriberCount", 0) or 0),
            "channel_views": int(st.get("viewCount", 0) or 0), "videos": n,
            "linked": sum(1 for it in items if not it["code"].endswith(it["vid"])),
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
                              "title": v.get("title") or p.get("text", "")[:80], "codes": codes_in(text), "text": text,
                              "url": f"https://vk.com/wall{owner_id}_{p['id']}", "views": views,
                              "likes": (p.get("likes") or {}).get("count", 0), "comments": (p.get("comments") or {}).get("count", 0),
                              "published_at": p.get("date")})
            else:
                items.append({"ext_id": f"vk:{owner_id}_{p['id']}", "pid": p["id"], "platform": "VK", "kind": "Пост", "clip": False,
                              "title": (p.get("text") or "Пост без текста").split("\n")[0][:80], "codes": codes_in(text), "text": text,
                              "url": f"https://vk.com/wall{owner_id}_{p['id']}", "views": views,
                              "likes": (p.get("likes") or {}).get("count", 0), "comments": (p.get("comments") or {}).get("count", 0),
                              "published_at": p.get("date")})
        offset += 100
        if len(posts) < 100 or offset >= resp.get("count", 0):
            break
    assign_codes(items, lambda it: (("vkc_" if it["clip"] else "vk_") if it["kind"] != "Пост" else "vkp_") + str(it["pid"]),
                 await keyword_map(db))
    n = await upsert_items(db, items, "vk")
    if owner_id < 0:
        try:
            g = await fetch(VK + "groups.getById", dict(base, group_id=-owner_id, fields="members_count"))
            resp = g.get("response")
            grp = (resp.get("groups") or [None])[0] if isinstance(resp, dict) else (resp or [None])[0]
            if grp:
                title = grp.get("name") or title
                await record_channel(db, "VK", grp.get("members_count"))
        except Exception:
            pass
    return {"ok": True, "title": title, "videos": n,
            "linked": sum(1 for it in items if not it["code"].endswith("_" + str(it["pid"])))}


def _vk_err(r: dict):
    if not isinstance(r, dict):
        raise SyncError("VK не ответил — попробую позже")
    if r.get("error"):
        e = r["error"]
        code, msg = e.get("error_code"), e.get("error_msg", "")
        if code == 5:
            raise SyncError("VK: токен не подходит — создай сервисный ключ заново")
        if code == 1051 or "profile type" in msg:
            raise SyncError("VK: ключ от приложения VK ID — VK не пускает такие ключи к стене сообщества. "
                            "Создай на dev.vk.com «Мини-приложение» и вставь его сервисный ключ (см. «Как получить ключ»)")
        if code in (15, 30):
            raise SyncError("VK: стена закрыта — сделай сообщество открытым или используй его короткую ссылку")
        raise SyncError(f"VK: {msg}"[:200])


# ------------------------------------------------------------------ TikTok (Display API, вход через TikTok)
TT_AUTH = "https://www.tiktok.com/v2/auth/authorize/"
TT_TOKEN = "https://open.tiktokapis.com/v2/oauth/token/"
TT_API = "https://open.tiktokapis.com/v2/"
TT_SCOPES = "user.info.basic,video.list"
TT_FIELDS = "id,title,video_description,create_time,share_url,duration,view_count,like_count,comment_count,share_count"


def _tt_err(r):
    if not isinstance(r, dict):
        raise SyncError("TikTok не ответил — попробую позже")
    if r.get("error") and isinstance(r["error"], str):          # ошибки OAuth
        raise SyncError(f"TikTok: {r.get('error_description') or r['error']}"[:200])
    e = r.get("error")
    if isinstance(e, dict) and e.get("code") not in (None, "ok"):
        if e.get("code") in ("access_token_invalid", "access_token_expired"):
            raise SyncError("TikTok: вход устарел — нажми «Войти через TikTok» ещё раз")
        if e.get("code") == "scope_not_authorized":
            raise SyncError("TikTok: при входе не дали доступ к видео — войди ещё раз и разреши")
        raise SyncError(f"TikTok: {e.get('message') or e.get('code')}"[:200])


async def tiktok_exchange(db, http, code: str, redirect_uri: str) -> str:
    s = await dbm.get_settings(db)
    r = await http("POST", TT_TOKEN, data={"client_key": s["tt_client_key"], "client_secret": s["tt_client_secret"],
                                            "code": code, "grant_type": "authorization_code", "redirect_uri": redirect_uri},
                   headers={"Content-Type": "application/x-www-form-urlencoded"})
    _tt_err(r)
    await _tt_save(db, r)
    try:
        me = await http("GET", TT_API + "user/info/", params={"fields": "open_id,display_name"},
                        headers={"Authorization": "Bearer " + r["access_token"]})
        name = ((me.get("data") or {}).get("user") or {}).get("display_name", "")
    except Exception:
        name = ""
    await dbm.set_setting(db, "tt_user", name)
    return name


async def _tt_save(db, r: dict):
    if not r.get("access_token"):
        raise SyncError("TikTok не выдал доступ — попробуй войти ещё раз")
    await dbm.set_setting(db, "tt_access", r["access_token"])
    await dbm.set_setting(db, "tt_expires", dbm.now() + int(r.get("expires_in") or 86400))
    if r.get("refresh_token"):
        await dbm.set_setting(db, "tt_refresh", r["refresh_token"])


async def tiktok_sync(db, http, max_videos: int = 300) -> dict:
    s = await dbm.get_settings(db)
    if int(s.get("tt_expires") or 0) < dbm.now() + 2 * H:          # токен живёт сутки — продлеваем сами
        if not s.get("tt_refresh"):
            raise SyncError("TikTok: нужно войти заново")
        r = await http("POST", TT_TOKEN, data={"client_key": s["tt_client_key"], "client_secret": s["tt_client_secret"],
                                                "grant_type": "refresh_token", "refresh_token": s["tt_refresh"]},
                       headers={"Content-Type": "application/x-www-form-urlencoded"})
        _tt_err(r)
        await _tt_save(db, r)
        s = await dbm.get_settings(db)
    items, cursor = [], None
    while len(items) < max_videos:
        body = {"max_count": 20}
        if cursor:
            body["cursor"] = cursor
        r = await http("POST", TT_API + "video/list/", params={"fields": TT_FIELDS}, json=body,
                       headers={"Authorization": "Bearer " + s["tt_access"]})
        _tt_err(r)
        d = r.get("data") or {}
        for v in d.get("videos", []):
            text = (v.get("title") or "") + " " + (v.get("video_description") or "")
            items.append({"ext_id": "tt:" + str(v["id"]), "vid": str(v["id"]), "platform": "TikTok", "kind": "Шортс",
                          "title": (v.get("title") or v.get("video_description") or "Видео TikTok").split("\n")[0][:120],
                          "codes": codes_in(text), "text": text, "url": v.get("share_url") or "",
                          "views": int(v.get("view_count") or 0), "likes": int(v.get("like_count") or 0),
                          "comments": int(v.get("comment_count") or 0), "published_at": v.get("create_time")})
        if not d.get("has_more") or not d.get("cursor"):
            break
        cursor = d["cursor"]
    assign_codes(items, lambda it: "tt_" + it["vid"], await keyword_map(db))
    n = await upsert_items(db, items, "tiktok")
    return {"ok": True, "title": s.get("tt_user") or "TikTok", "videos": n,
            "linked": sum(1 for it in items if not it["code"].endswith(it["vid"]))}


# ------------------------------------------------------------------ Instagram (вход через Instagram, проф. аккаунт)
IG_AUTH = "https://www.instagram.com/oauth/authorize"
IG_TOKEN = "https://api.instagram.com/oauth/access_token"
IG_GRAPH = "https://graph.instagram.com/"
IG_SCOPES = "instagram_business_basic,instagram_business_manage_insights"
IG_INSIGHTS_LAST = 60     # статистику просмотров обновляем для 60 последних публикаций (лимиты Instagram)


def ig_v() -> str:
    return cfg.ig_api_version


def _ig_err(r):
    if not isinstance(r, dict):
        raise SyncError("Instagram не ответил — возможно, он недоступен с хостинга (нужен прокси)")
    e = r.get("error")
    if e:
        if isinstance(e, dict):
            if e.get("code") == 190:
                raise SyncError("Instagram: вход устарел — нажми «Войти через Instagram» ещё раз")
            raise SyncError(f"Instagram: {e.get('message', '')}"[:200])
        raise SyncError(f"Instagram: {r.get('error_message') or r.get('error_description') or e}"[:200])
    if r.get("error_type"):
        raise SyncError(f"Instagram: {r.get('error_message', r['error_type'])}"[:200])


async def instagram_exchange(db, http, code: str, redirect_uri: str) -> str:
    s = await dbm.get_settings(db)
    r = await http("POST", IG_TOKEN, data={"client_id": s["ig_app_id"], "client_secret": s["ig_app_secret"],
                                            "grant_type": "authorization_code", "redirect_uri": redirect_uri,
                                            "code": code.split("#")[0]})
    _ig_err(r)
    if isinstance(r.get("data"), list) and r["data"]:
        r = r["data"][0]
    if r.get("user_id"):
        await dbm.set_setting(db, "ig_user_id", str(r["user_id"]))
    short = r.get("access_token")
    if not short:
        raise SyncError("Instagram не выдал доступ — попробуй войти ещё раз")
    long = await http("GET", IG_GRAPH + "access_token", params={"grant_type": "ig_exchange_token",
                                                               "client_secret": s["ig_app_secret"], "access_token": short})
    _ig_err(long)
    await _ig_save(db, long)
    me = await http("GET", IG_GRAPH + ig_v() + "/me", params={"fields": "user_id,username", "access_token": long["access_token"]})
    name = (me or {}).get("username", "") if isinstance(me, dict) and not me.get("error") else ""
    await dbm.set_setting(db, "ig_user", name)
    return name


async def _ig_save(db, r: dict):
    if not r.get("access_token"):
        raise SyncError("Instagram не выдал долгий доступ — попробуй войти ещё раз")
    await dbm.set_setting(db, "ig_token", r["access_token"])
    await dbm.set_setting(db, "ig_expires", dbm.now() + int(r.get("expires_in") or 60 * 86400))
    await dbm.set_setting(db, "ig_token_at", dbm.now())


async def instagram_sync(db, http, max_media: int = 300) -> dict:
    s = await dbm.get_settings(db)
    tok = s["ig_token"]
    # токен живёт 60 дней — продлеваем за 10 дней до конца (Instagram разрешает продлевать токен старше суток)
    if int(s.get("ig_expires") or 0) < dbm.now() + 10 * 86400 and dbm.now() - int(s.get("ig_token_at") or 0) > 86400:
        r = await http("GET", IG_GRAPH + "refresh_access_token", params={"grant_type": "ig_refresh_token", "access_token": tok})
        _ig_err(r)
        await _ig_save(db, r)
        tok = r["access_token"]
    url = IG_GRAPH + ig_v() + "/me/media"
    params = {"fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
              "limit": 50, "access_token": tok}
    media = []
    while url and len(media) < max_media:
        r = await http("GET", url, params=params)
        _ig_err(r)
        media += r.get("data", [])
        url = (r.get("paging") or {}).get("next")
        params = None            # в ссылке next уже всё есть
    cur = await db.execute("SELECT ext_id, views FROM content WHERE synced='instagram'")
    old_views = {k: v for k, v in await cur.fetchall()}
    items = []
    for i, m in enumerate(media):
        if m.get("media_product_type") == "STORY":
            continue
        ext = "ig:" + str(m["id"])
        views = old_views.get(ext, 0) or 0
        if i < IG_INSIGHTS_LAST:
            ins = await http("GET", IG_GRAPH + ig_v() + f"/{m['id']}/insights", params={"metric": "views", "access_token": tok})
            if isinstance(ins, dict) and not ins.get("error"):
                for row in ins.get("data", []):
                    if row.get("name") == "views":
                        vals = row.get("values") or [{}]
                        views = int((row.get("total_value") or {}).get("value") or vals[0].get("value") or views)
        cap = m.get("caption") or ""
        reel = m.get("media_product_type") == "REELS"
        items.append({"ext_id": ext, "vid": str(m["id"]), "platform": "Instagram", "kind": "Reels" if reel else "Пост",
                      "title": (cap or ("Reels" if reel else "Пост")).split("\n")[0][:120], "codes": codes_in(cap), "text": cap,
                      "url": m.get("permalink") or "", "views": views, "likes": int(m.get("like_count") or 0),
                      "comments": int(m.get("comments_count") or 0), "published_at": _iso_ts((m.get("timestamp") or "").replace("+0000", "+00:00"))})
    assign_codes(items, lambda it: "ig_" + it["vid"], await keyword_map(db))
    n = await upsert_items(db, items, "instagram")
    try:
        me = await http("GET", IG_GRAPH + ig_v() + "/me", params={"fields": "followers_count", "access_token": tok})
        if isinstance(me, dict) and "followers_count" in me:
            await record_channel(db, "Instagram", me["followers_count"])
    except Exception:
        pass
    return {"ok": True, "title": s.get("ig_user") or "Instagram", "videos": n,
            "linked": sum(1 for it in items if not it["code"].endswith(it["vid"]))}


# ------------------------------------------------------------------ X (Twitter): Bearer Token + имя аккаунта
X_API = "https://api.x.com/2/"


def parse_x_user(s: str) -> str:
    s = (s or "").strip()
    m = re.search(r"(?:x|twitter)\.com/@?([A-Za-z0-9_]{1,15})", s)
    return (m.group(1) if m else s.lstrip("@").split("/")[0].split("?")[0])[:15]


def _x_err(r, status_hint: str = ""):
    if not isinstance(r, dict):
        raise SyncError("X не ответил — возможно, он недоступен с хостинга (нужен прокси)")
    if r.get("data") is not None:
        return
    e0 = (r.get("errors") or [{}])[0] if isinstance(r.get("errors"), list) else {}
    title = str(r.get("title") or e0.get("title") or "")
    detail = str(r.get("detail") or e0.get("detail") or e0.get("message") or "")
    status = r.get("status") or e0.get("status")
    if status == 401 or "Unauthorized" in title:
        raise SyncError("X: Bearer Token не подходит — скопируй его заново в console.x.com")
    if status == 402 or "Credits" in title or "credits" in detail.lower() or "client-not-enrolled" in str(r.get("type", "")):
        raise SyncError("X: на счёте API нет кредитов — пополни баланс в console.x.com (чтение платное)")
    if status == 429 or "Too Many" in title:
        raise SyncError("X: слишком много запросов — попробую позже")
    if "Not Found" in title or "Could not find user" in detail:
        raise SyncError("X: аккаунт не найден — проверь имя")
    raise SyncError(f"X: {title or detail or 'ошибка'} {detail if title else ''}".strip()[:200])


async def x_sync(db, http, bearer: str, username: str, max_posts: int = 40) -> dict:
    """Последние посты аккаунта X с показами, лайками, ответами. Повторное чтение того же поста в те же сутки
    X не тарифицирует повторно, поэтому стоимость ≈ число постов × цена чтения в день."""
    u = parse_x_user(username)
    h = {"Authorization": "Bearer " + bearer}
    r = await http("GET", X_API + f"users/by/username/{u}", params={"user.fields": "public_metrics,name"}, headers=h)
    _x_err(r)
    user = r["data"]
    await record_channel(db, "X", (user.get("public_metrics") or {}).get("followers_count"))
    r = await http("GET", X_API + f"users/{user['id']}/tweets", headers=h, params={
        "max_results": max(5, min(100, int(max_posts or 40))), "exclude": "retweets,replies",
        "tweet.fields": "created_at,public_metrics,entities"})
    if isinstance(r, dict) and r.get("data") is None and r.get("meta", {}).get("result_count") == 0:
        r = {"data": []}
    _x_err(r)
    items = []
    for t in r.get("data", []):
        urls = " ".join(x.get("expanded_url", "") for x in (t.get("entities") or {}).get("urls", []))
        text = (t.get("text") or "") + " " + urls
        m = t.get("public_metrics") or {}
        items.append({"ext_id": "x:" + t["id"], "vid": t["id"], "platform": "X", "kind": "Пост",
                      "title": (t.get("text") or "Пост").split("\n")[0][:120], "codes": codes_in(text), "text": text,
                      "url": f"https://x.com/{u}/status/{t['id']}", "views": int(m.get("impression_count") or 0),
                      "likes": int(m.get("like_count") or 0), "comments": int(m.get("reply_count") or 0),
                      "published_at": _iso_ts(t.get("created_at"))})
    assign_codes(items, lambda it: "x_" + it["vid"], await keyword_map(db))
    n = await upsert_items(db, items, "x")
    return {"ok": True, "title": "@" + u, "videos": n, "followers": (user.get("public_metrics") or {}).get("followers_count"),
            "linked": sum(1 for it in items if not it["code"].endswith(it["vid"]))}


# ------------------------------------------------------------------ Patreon: платные подписчики и доход
PT_API = "https://www.patreon.com/api/oauth2/v2/"
PT_TOKEN = "https://www.patreon.com/api/oauth2/token"
PT_UA = {"User-Agent": "OrsofeyCRM/1.0"}
PT_AUTH = "https://www.patreon.com/oauth2/authorize"
PT_SCOPES = "identity campaigns campaigns.members"


def _pt_err(r):
    if not isinstance(r, dict):
        raise SyncError("Patreon не ответил — возможно, он недоступен с хостинга (нужен прокси)")
    if r.get("errors"):
        e = r["errors"][0]
        code = str(e.get("code_name") or e.get("status") or "")
        if code in ("Unauthorized", "401") or e.get("status") == "401":
            raise SyncError("Patreon: токен устарел или не подходит — вставь новый Creator's Access Token и Refresh Token")
        if code in ("Forbidden", "403"):
            raise SyncError("Patreon: нет доступа — при создании клиента выбери API v2 и права на кампанию и подписчиков")
        raise SyncError(f"Patreon: {e.get('detail') or e.get('title') or code}"[:200])
    if r.get("error"):
        raise SyncError(f"Patreon: {r.get('error_description') or r['error']}"[:200])


async def patreon_sync(db, http) -> dict:
    s = await dbm.get_settings(db)
    tok = s.get("pt_access")
    # токен создателя живёт около месяца — продлеваем сами за неделю до конца
    exp = int(s.get("pt_expires") or 0)
    if s.get("pt_refresh") and s.get("pt_client_id") and s.get("pt_client_secret") and (not exp or exp < dbm.now() + 7 * 86400):
        r = await http("POST", PT_TOKEN, data={"grant_type": "refresh_token", "refresh_token": s["pt_refresh"],
                                               "client_id": s["pt_client_id"], "client_secret": s["pt_client_secret"]},
                       headers=dict(PT_UA, **{"Content-Type": "application/x-www-form-urlencoded"}))
        if isinstance(r, dict) and r.get("access_token"):
            tok = r["access_token"]
            await dbm.set_setting(db, "pt_access", tok)
            if r.get("refresh_token"):
                await dbm.set_setting(db, "pt_refresh", r["refresh_token"])
            await dbm.set_setting(db, "pt_expires", dbm.now() + int(r.get("expires_in") or 30 * 86400))
        elif not exp:
            pass          # продлить не вышло, но текущий токен может ещё работать — пробуем им
        else:
            _pt_err(r)
    h = dict(PT_UA, Authorization="Bearer " + tok)
    r = await http("GET", PT_API + "campaigns", headers=h,
                   params={"fields[campaign]": "creation_name,patron_count,url,vanity", "include": "tiers",
                           "fields[tier]": "title,amount_cents,patron_count"})
    _pt_err(r)
    if not r.get("data"):
        raise SyncError("Patreon: у аккаунта нет кампании (страницы автора)")
    camp = r["data"][0]
    ca = camp.get("attributes") or {}
    tiers = [{"title": (t.get("attributes") or {}).get("title", ""), "amount": ((t.get("attributes") or {}).get("amount_cents") or 0) / 100,
              "patrons": (t.get("attributes") or {}).get("patron_count") or 0}
             for t in r.get("included", []) if t.get("type") == "tier" and ((t.get("attributes") or {}).get("amount_cents") or 0) > 0]
    url = PT_API + f"campaigns/{camp['id']}/members"
    params = {"fields[member]": "patron_status,currently_entitled_amount_cents,pledge_relationship_start,last_charge_status,is_follower",
              "page[count]": 1000}
    members = []
    for _ in range(20):
        m = await http("GET", url, params=params, headers=h)
        _pt_err(m)
        members += [x.get("attributes") or {} for x in m.get("data", [])]
        url = ((m.get("links") or {}).get("next"))
        params = None
        if not url:
            break
    now = dbm.now()
    paid = [x for x in members if x.get("patron_status") == "active_patron" and (x.get("currently_entitled_amount_cents") or 0) > 0]
    mrr = sum(x.get("currently_entitled_amount_cents") or 0 for x in paid) / 100
    new_30 = sum(1 for x in paid if (_iso_ts(x.get("pledge_relationship_start")) or 0) >= now - 30 * 86400)
    left = sum(1 for x in members if x.get("patron_status") == "former_patron")
    declined = sum(1 for x in members if x.get("patron_status") == "declined_patron")
    free = max(0, int(ca.get("patron_count") or 0) - len(paid))
    # сколько ушло за 30 дней — по разнице снимков (Patreon не отдаёт дату ухода)
    cur = await db.execute("SELECT extra FROM channel_stats WHERE platform='Patreon' AND at <= ? ORDER BY at DESC LIMIT 1", (now - 30 * 86400,))
    old = await cur.fetchone()
    left_30 = max(0, left - json.loads(old[0] or "{}").get("former", left)) if old else 0
    extra = {"mrr": round(mrr, 2), "free": free, "new_30": new_30, "left_30": left_30, "former": left, "declined": declined,
             "tiers": tiers, "title": ca.get("creation_name") or ca.get("vanity") or "", "url": ca.get("url", "")}
    await record_channel(db, "Patreon", len(paid), None, extra)
    return {"ok": True, "title": extra["title"] or "Patreon", "videos": 0, "paid": len(paid), "mrr": extra["mrr"],
            "free": free, "new_30": new_30, "declined": declined}


# ------------------------------------------------------------------ Вход (OAuth)
def redirect_uri(platform: str) -> str:
    return f"{cfg.public_url}/oauth/{platform}"


def make_state(platform: str, ws: str = "main") -> str:
    from .runtime import sign
    exp = str(dbm.now() + 1800)
    return f"{exp}.{ws}.{sign(platform + exp + ws, 24)}"


def state_ws(platform: str, state: str) -> str | None:
    """Проверить state из ссылки входа соцсети; вернуть пространство CRM, откуда начали вход."""
    import hmac
    from .runtime import sign
    try:
        exp, ws, sig = state.split(".", 2)
        ok = int(exp) > dbm.now() and hmac.compare_digest(sig, sign(platform + exp + ws, 24))
        return ws if ok else None
    except Exception:
        return None


def check_state(platform: str, state: str) -> bool:
    return state_ws(platform, state) is not None


async def oauth_url(db, platform: str, ws: str = "main") -> str:
    from urllib.parse import urlencode
    s = await dbm.get_settings(db)
    if not cfg.public_url:
        raise SyncError("Сначала задай PUBLIC_URL в переменных Amvera — на этот адрес соцсеть вернёт тебя после входа")
    if platform == "tiktok":
        if not (s.get("tt_client_key") and s.get("tt_client_secret")):
            raise SyncError("Вставь Client key и Client secret приложения TikTok")
        return TT_AUTH + "?" + urlencode({"client_key": s["tt_client_key"], "response_type": "code", "scope": TT_SCOPES,
                                          "redirect_uri": redirect_uri("tiktok"), "state": make_state("tiktok", ws)})
    if platform == "instagram":
        if not (s.get("ig_app_id") and s.get("ig_app_secret")):
            raise SyncError("Вставь App ID и App secret приложения Instagram")
        return IG_AUTH + "?" + urlencode({"client_id": s["ig_app_id"], "redirect_uri": redirect_uri("instagram"),
                                          "response_type": "code", "scope": IG_SCOPES, "state": make_state("instagram", ws)})
    if platform == "patreon":
        if not (s.get("pt_client_id") and s.get("pt_client_secret")):
            raise SyncError("Вставь Client ID и Client Secret клиента Patreon")
        return PT_AUTH + "?" + urlencode({"response_type": "code", "client_id": s["pt_client_id"],
                                          "redirect_uri": redirect_uri("patreon"), "scope": PT_SCOPES,
                                          "state": make_state("patreon", ws)})
    raise SyncError("Неизвестная соцсеть")


async def patreon_exchange(db, http, code: str, redirect: str) -> str:
    s = await dbm.get_settings(db)
    r = await http("POST", PT_TOKEN, data={"code": code, "grant_type": "authorization_code", "client_id": s["pt_client_id"],
                                            "client_secret": s["pt_client_secret"], "redirect_uri": redirect},
                   headers=dict(PT_UA, **{"Content-Type": "application/x-www-form-urlencoded"}))
    _pt_err(r)
    if not r.get("access_token"):
        raise SyncError("Patreon не выдал доступ — попробуй войти ещё раз")
    await dbm.set_setting(db, "pt_access", r["access_token"])
    await dbm.set_setting(db, "pt_refresh", r.get("refresh_token", ""))
    await dbm.set_setting(db, "pt_expires", dbm.now() + int(r.get("expires_in") or 30 * 86400))
    return ""


async def oauth_callback(db, http, platform: str, code: str, state: str) -> str:
    """Соцсеть вернула человека с кодом — меняем на токен и сразу загружаем ролики."""
    if not check_state(platform, state or ""):
        raise SyncError("Ссылка входа устарела — нажми кнопку входа в CRM ещё раз")
    if platform == "tiktok":
        name = await tiktok_exchange(db, http, code, redirect_uri("tiktok"))
        await _run(db, "tt", tiktok_sync(db, http))
    elif platform == "patreon":
        name = await patreon_exchange(db, http, code, redirect_uri("patreon"))
        res = await _run(db, "pt", patreon_sync(db, http))
        name = res.get("title", "") if res.get("ok") else ""
    else:
        name = await instagram_exchange(db, http, code, redirect_uri("instagram"))
        await _run(db, "ig", instagram_sync(db, http))
    return name


# ------------------------------------------------------------------ Запуск
def proxy_url(s: dict) -> str | None:
    return (s.get("social_proxy") or cfg.social_proxy or "").strip() or None


def http_client(proxy: str | None = None):
    """http(method, url, params=, data=, json=, headers=) -> dict. Через прокси — если задан."""
    import aiohttp

    async def http(method, url, params=None, data=None, json=None, headers=None):
        async with aiohttp.ClientSession() as sess:
            async with sess.request(method, url, params={k: str(v) for k, v in params.items()} if params else None,
                                    data=data, json=json, headers=headers, proxy=proxy,
                                    timeout=aiohttp.ClientTimeout(total=40)) as r:
                try:
                    return await r.json(content_type=None)
                except Exception:
                    raise SyncError(f"Сервер ответил {r.status}, а не данными — возможно, сайт недоступен с хостинга (поможет прокси)")
    return http


async def _run(db, name: str, coro):
    try:
        res = await coro
        res["at"] = dbm.now()
    except SyncError as e:
        res = {"ok": False, "error": str(e), "at": dbm.now()}
    except Exception as e:
        log.exception("Синхронизация %s", name)
        res = {"ok": False, "error": f"Не удалось связаться ({type(e).__name__}) — проверю ещё раз через 3 часа. "
                                     f"Если повторяется — сайт недоступен с хостинга, поможет прокси", "at": dbm.now()}
    await dbm.set_setting(db, f"{name}_status", json.dumps(res, ensure_ascii=False))
    return res


async def sync_all(db, http=None, force: bool = False, only: str | None = None) -> dict:
    """Синхронизировать всё, что подключено (или только only='yt'/'vk'/'tt'/'ig'). Без force — не чаще раза в 3 часа."""
    s = await dbm.get_settings(db)
    if not force and dbm.now() - int(s.get("social_sync_at") or 0) < SYNC_EVERY:
        return {}
    if not only:
        await dbm.set_setting(db, "social_sync_at", dbm.now())
    http = http or http_client(proxy_url(s))

    async def fetch(url, params):
        return await http("GET", url, params=params)
    out = {}
    yt_key = s.get("yt_api_key") or cfg.yt_api_key
    if s.get("yt_channel") and yt_key and only in (None, "yt"):
        out["yt"] = await _run(db, "yt", youtube_sync(db, fetch, yt_key, s["yt_channel"]))
    if s.get("vk_owner") and s.get("vk_token") and only in (None, "vk"):
        out["vk"] = await _run(db, "vk", vk_sync(db, fetch, s["vk_token"], s["vk_owner"]))
    if s.get("tt_access") and only in (None, "tt"):
        out["tt"] = await _run(db, "tt", tiktok_sync(db, http))
    if s.get("ig_token") and only in (None, "ig"):
        out["ig"] = await _run(db, "ig", instagram_sync(db, http))
    if s.get("x_user") and s.get("x_bearer") and only in (None, "x"):
        out["x"] = await _run(db, "x", x_sync(db, http, s["x_bearer"], s["x_user"], int(s.get("x_max_posts") or 40)))
    if s.get("pt_access") and only in (None, "pt"):
        out["pt"] = await _run(db, "pt", patreon_sync(db, http))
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
        "yt": {"channel": s.get("yt_channel", ""), "key_set": bool(key), "key_tail": key[-4:] if key and not s.get("yt_api_key__shared") else "", "status": st("yt"),
               "shared": bool(s.get("yt_api_key__shared"))},
        "vk": {"owner": s.get("vk_owner", ""), "token_set": bool(s.get("vk_token")), "status": st("vk"),
               "shared": bool(s.get("vk_token__shared"))},
        "tt": {"client_key": "" if s.get("tt_client_key__shared") else s.get("tt_client_key", ""), "secret_set": bool(s.get("tt_client_secret")),
               "shared": bool(s.get("tt_client_key__shared")),
               "connected": bool(s.get("tt_access")), "user": s.get("tt_user", ""), "status": st("tt"),
               "redirect_uri": redirect_uri("tiktok") if cfg.public_url else ""},
        "ig": {"app_id": "" if s.get("ig_app_id__shared") else s.get("ig_app_id", ""), "secret_set": bool(s.get("ig_app_secret")),
               "shared": bool(s.get("ig_app_id__shared")),
               "connected": bool(s.get("ig_token")), "user": s.get("ig_user", ""), "status": st("ig"),
               "expires": int(s.get("ig_expires") or 0),
               "redirect_uri": redirect_uri("instagram") if cfg.public_url else ""},
        "x": {"user": s.get("x_user", ""), "key_set": bool(s.get("x_bearer")), "max_posts": int(s.get("x_max_posts") or 40), "status": st("x"),
              "shared": bool(s.get("x_bearer__shared"))},
        "pt": {"client_id": "" if s.get("pt_client_id__shared") else s.get("pt_client_id", ""), "secret_set": bool(s.get("pt_client_secret")),
               "connected": bool(s.get("pt_access")), "refresh_set": bool(s.get("pt_refresh")), "status": st("pt"),
               "shared": bool(s.get("pt_client_id__shared")),
               "oauth_ready": bool(s.get("pt_client_id") and s.get("pt_client_secret") and cfg.public_url),
               "redirect_uri": redirect_uri("patreon") if cfg.public_url else ""},
        "proxy": bool(proxy_url(s)), "proxy_shared": bool(s.get("social_proxy__shared")), "public_url": cfg.public_url,
        "next_at": int(s.get("social_sync_at") or 0) + SYNC_EVERY,
    }
