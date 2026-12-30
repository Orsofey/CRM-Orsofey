"""Прямая публикация в YouTube, TikTok, VK, X и Fur Affinity — без пересылки файлов в Telegram.

Каждая соцсеть подключается для публикации один раз («Разрешить публикацию» в Настройках):
  YouTube — вход через Google (OAuth, право youtube.upload). Видео и шортсы. Посты «Сообщества» API не публикует.
  TikTok  — тот же вход TikTok, но с правами Content Posting API (video.publish). Видео и фото-посты.
  VK      — вход через VK ID (права wall, photos, video, docs). Посты, фото, GIF; видео — если VK выдал приложению право video.
  X       — вход через X (OAuth 2.0: tweet.write, media). Текст, фото, GIF, видео и предупреждения для медиа.
  Fur Affinity — API нет; загрузка как из браузера по cookie аккаунта (то же делают PostyBirb и аналоги).

Функции *_publish(db, acc, t, st, s, proxy) вызываются из publish._publish_multi для каждого аккаунта:
вернуть {"url", "ext", "note"} — готово; {"wait": True} — соцсеть ещё обрабатывает файл (проверим через 30 с).
В st хранится, что уже сделано, — повторной загрузки при следующем шаге не будет.
"""
import asyncio, tempfile, subprocess
import base64, hashlib, html as _html, json, logging, os, re, secrets
from urllib.parse import urlencode
from . import db as dbm, net
from .config import cfg

log = logging.getLogger(__name__)
H = 3600


class PostError(Exception):
    pass


class NeedManual(PostError):
    """Сама CRM этот пост сюда выложить не может (нет права или API) — переводим в «вручную», а не в ошибку."""


def _redirect(platform: str) -> str:
    return f"{cfg.public_url}/oauth/{platform}"


def plain(s: str) -> str:
    return re.sub(r"</?b>", "", s or "").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def _pkce() -> tuple[str, str]:
    v = secrets.token_urlsafe(48)[:64]
    c = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    return v, c


def _skey(prefix: str, state: str) -> str:
    return prefix + hashlib.sha256(state.encode()).hexdigest()[:20]


async def _save_verifier(db, prefix: str, state: str, verifier: str):
    await dbm.set_setting(db, _skey(prefix, state), verifier)


async def _pop_verifier(db, prefix: str, state: str) -> str:
    k = _skey(prefix, state)
    v = await dbm.get_setting(db, k, "")
    if v:
        await db.execute("DELETE FROM settings WHERE key=?", (k,))
        await db.commit()
    return v


def can_publish(acc: dict) -> bool:
    """Есть ли у аккаунта права, чтобы CRM публиковала сама."""
    d, k = acc.get("data") or {}, acc.get("kind")
    if k == "yt":
        return bool(d.get("g_refresh") or d.get("g_access"))
    if k == "tt":
        sc = d.get("scope") or ""
        return bool(d.get("access")) and "video.publish" in re.split(r"[,\s]+", sc)
    if k == "vk":
        return bool(d.get("vk_access"))
    if k == "x":
        return bool(d.get("x_access"))
    if k == "fa":
        return bool(d.get("cookie"))
    return True


def _size(f: dict) -> int:
    return int(f.get("size") or (os.path.getsize(f["path"]) if f.get("path") and os.path.exists(f["path"]) else 0))


def _chunk(path: str, start: int, n: int) -> bytes:
    with open(path, "rb") as fh:
        fh.seek(start)
        return fh.read(n)


def _mime(f: dict, ptype: str) -> str:
    n = (f.get("name") or f.get("path") or "").lower()
    if ptype == "document":
        return "application/octet-stream"
    if n.endswith(".gif"):
        return "image/gif"
    if n.endswith(".png"):
        return "image/png"
    if n.endswith(".webp"):
        return "image/webp"
    if n.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if n.endswith(".mov"):
        return "video/quicktime"
    if n.endswith(".webm"):
        return "video/webm"
    return "video/mp4" if ptype in ("video", "gif") else "image/jpeg"


# ================================================================== YouTube (Google OAuth)
G_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
G_TOKEN = "https://oauth2.googleapis.com/token"
YT_API = "https://www.googleapis.com/youtube/v3/"
YT_UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
YT_SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
YT_CHUNK = 8 * 1024 * 1024          # кратно 256 КБ — так требует Google


def yt_auth_url(s: dict, state: str) -> str:
    if not (s.get("yt_client_id") and s.get("yt_client_secret")):
        raise PostError("Вставь Client ID и Client secret OAuth-клиента Google (Настройки → YouTube)")
    return G_AUTH + "?" + urlencode({"client_id": s["yt_client_id"], "redirect_uri": _redirect("youtube"), "response_type": "code",
                                     "scope": YT_SCOPES, "access_type": "offline", "prompt": "select_account consent", "state": state,
                                     "include_granted_scopes": "true"})


def _g_err(r: net.Resp, what: str) -> str:
    j = r.json() if isinstance(r.json(), dict) else {}
    e = j.get("error")
    msg = (e.get("message") if isinstance(e, dict) else j.get("error_description") or e) or r.text[:150]
    reason = ""
    if isinstance(e, dict):
        reason = ((e.get("errors") or [{}])[0] or {}).get("reason", "")
    if reason in ("quotaExceeded", "uploadLimitExceeded"):
        return "YouTube: дневной лимит загрузок исчерпан — попробуй завтра"
    if reason == "youtubeSignupRequired":
        return "YouTube: у этого Google-аккаунта нет канала — создай канал на youtube.com"
    if r.status == 401 or e == "invalid_grant":
        return "YouTube: доступ устарел — нажми «Разрешить публикацию» у канала ещё раз"
    if r.status == 403 and "insufficient" in str(msg).lower():
        return "YouTube: при входе не дали право загружать видео — войди ещё раз и поставь все галочки"
    return f"YouTube ({what}): {msg}"[:250]


async def yt_exchange(db, s: dict, code: str, proxy=None) -> dict:
    from . import social
    r = await net.request("POST", G_TOKEN, proxy=proxy, data={"code": code, "client_id": s["yt_client_id"],
                                                               "client_secret": s["yt_client_secret"], "redirect_uri": _redirect("youtube"),
                                                               "grant_type": "authorization_code"})
    j = r.json() or {}
    if not r.ok or not j.get("access_token"):
        raise PostError(_g_err(r, "вход"))
    data = {"g_access": j["access_token"], "g_expires": dbm.now() + int(j.get("expires_in") or 3600)}
    if j.get("refresh_token"):
        data["g_refresh"] = j["refresh_token"]
    ch = await net.request("GET", YT_API + "channels", params={"part": "snippet", "mine": "true"},
                           headers={"Authorization": "Bearer " + data["g_access"]}, proxy=proxy)
    items = (ch.json() or {}).get("items") or [] if ch.ok else []
    if not items:
        raise PostError("YouTube: у этого Google-аккаунта нет канала. Войди тем аккаунтом, где твой канал "
                        "(если канал на «аккаунте бренда» — выбери его в списке при входе)")
    c = items[0]
    return await social.add_account(db, "yt", ref=f"https://www.youtube.com/channel/{c['id']}",
                                    name=(c.get("snippet") or {}).get("title") or "YouTube", data=data, ext=c["id"])


async def google_token(db, acc: dict, s: dict, proxy=None) -> str:
    from . import social
    d = acc["data"]
    if d.get("g_access") and int(d.get("g_expires") or 0) > dbm.now() + 120:
        return d["g_access"]
    if not d.get("g_refresh"):
        raise PostError("YouTube: нажми «Разрешить публикацию» у канала ещё раз")
    r = await net.request("POST", G_TOKEN, proxy=proxy, data={"client_id": s.get("yt_client_id", ""), "client_secret": s.get("yt_client_secret", ""),
                                                               "refresh_token": d["g_refresh"], "grant_type": "refresh_token"})
    j = r.json() or {}
    if not r.ok or not j.get("access_token"):
        raise PostError(_g_err(r, "продление входа"))
    d["g_access"], d["g_expires"] = j["access_token"], dbm.now() + int(j.get("expires_in") or 3600)
    await social.save_account(db, acc)
    return d["g_access"]


async def yt_publish(db, acc: dict, t: dict, st: dict, s: dict, proxy=None) -> dict:
    if t["ptype"] != "video":
        raise NeedManual("YouTube: посты с фото и текстом («Сообщество») API YouTube не публикует — выложи вручную")
    f = t["flist"][0]
    size = _size(f)
    tok = await google_token(db, acc, s, proxy)
    h = {"Authorization": "Bearer " + tok}
    cap = t["cap"]
    short = t.get("kind") == "short"
    title = plain(cap.get("title") or t.get("title") or "").strip() or plain(cap.get("text", "")).split("\n")[0][:90] or "Новое видео"
    title = re.sub(r"[<>]", "", title)[:100]
    if short and "#shorts" not in title.lower() and len(title) <= 92:
        title += " #Shorts"
    tags = [x for x in re.split(r"[,\s]+", (cap.get("tags") or t.get("tags") or "").replace("#", "")) if x][:30]
    if not st.get("session"):
        meta = {"snippet": {"title": title, "description": re.sub(r"[<>]", "", cap.get("text", "")), "tags": tags,
                            "categoryId": "22"},
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
        r = await net.request("POST", YT_UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"}, json=meta, proxy=proxy,
                              headers=dict(h, **{"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": _mime(f, "video")}))
        if not r.ok or not r.headers.get("location"):
            raise PostError(_g_err(r, "загрузка"))
        st.update(session=r.headers["location"], sent=0)
    sent = int(st.get("sent") or 0)
    if sent:                                             # прошлый раз оборвалось — спросим, сколько дошло
        r = await net.request("PUT", st["session"], headers=dict(h, **{"Content-Range": f"bytes */{size}", "Content-Length": "0"}),
                              body=b"", proxy=proxy, redirects=False)
        if r.status in (200, 201):
            return await _yt_done(st, r, db, acc, t, s, proxy)
        m = re.search(r"bytes=0-(\d+)", r.headers.get("range", ""))
        sent = int(m.group(1)) + 1 if m else 0
    while sent < size:
        n = min(YT_CHUNK, size - sent)
        r = await net.request("PUT", st["session"], body=_chunk(f["path"], sent, n), proxy=proxy, timeout=900, redirects=False,
                              headers=dict(h, **{"Content-Type": _mime(f, "video"), "Content-Range": f"bytes {sent}-{sent + n - 1}/{size}"}))
        if r.status in (200, 201):
            return await _yt_done(st, r, db, acc, t, s, proxy)
        if r.status != 308:
            st["sent"] = sent
            if r.status in (404, 410):
                st.pop("session", None)
            raise PostError(_g_err(r, "загрузка"))
        m = re.search(r"bytes=0-(\d+)", r.headers.get("range", ""))
        sent = int(m.group(1)) + 1 if m else sent + n
        st["sent"] = sent
    raise PostError("YouTube не подтвердил загрузку — нажми «Повторить»")


async def yt_thumbnail(db, acc: dict, video_id: str, cover_token: str, s: dict, proxy=None):
    from . import publish
    path = publish.media_path(cover_token or "")
    if not path or os.path.getsize(path) > 2 * 1024 * 1024:
        return False
    tok = await google_token(db, acc, s, proxy)
    mime = _mime({"name": path}, "image")
    if mime not in ("image/jpeg", "image/png"):
        return False
    with open(path, "rb") as image:
        payload = image.read()
    r = await net.request("POST", "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                          params={"videoId": video_id, "uploadType": "media"},
                          headers={"Authorization": "Bearer " + tok, "Content-Type": mime},
                          body=payload, proxy=proxy, timeout=300)
    return bool(r.ok and (r.json() or {}).get("items"))


async def _yt_done(st: dict, r: net.Resp, db=None, acc=None, t=None, s=None, proxy=None) -> dict:
    j = r.json() or {}
    vid = j.get("id")
    if not vid:
        raise PostError("YouTube не вернул ролик — проверь «Творческую студию»")
    note = ""
    privacy = (j.get("status") or {}).get("privacyStatus")
    limited = privacy in ("private", "unlisted")
    if limited:
        note = ("YouTube ограничил доступ к ролику. Проверь статус аудита API. Открой ролик в Творческой студии и сделай "
                "«Открытый доступ» или подай проект на аудит")
    st["video"] = vid
    if t and t.get("cover"):
        try:
            applied = await yt_thumbnail(db, acc, vid, t["cover"], s, proxy)
        except Exception:
            applied = False
        if not applied:
            note = (note + " YouTube принял видео, но не подтвердил обложку. Проверь её в Студии.").strip()
    return {"url": f"https://youtu.be/{vid}", "ext": f"yt:{vid}", "note": note, "limited": limited}


async def yt_details(db, acc: dict, video_id: str, s: dict, proxy=None) -> dict:
    tok = await google_token(db, acc, s, proxy)
    r = await net.request("GET", YT_API + "videos", params={"part": "snippet", "id": video_id},
                          headers={"Authorization": "Bearer " + tok}, proxy=proxy)
    if not r.ok:
        raise PostError(_g_err(r, "чтение ролика"))
    items = (r.json() or {}).get("items") or []
    if not items:
        raise PostError("YouTube: ролик не найден или больше не принадлежит этому аккаунту")
    return items[0].get("snippet") or {}


async def yt_edit(db, acc: dict, st: dict, s: dict, text: str, title: str = "", cover: str = "", tags=None, proxy=None):
    video_id = st.get("video") or str(st.get("ext") or "").split(":")[-1]
    if not video_id:
        raise PostError("YouTube: не помню id ролика")
    snippet = await yt_details(db, acc, video_id, s, proxy)
    snippet["title"] = re.sub(r"[<>]", "", title or snippet.get("title") or "Видео")[:100]
    snippet["description"] = re.sub(r"[<>]", "", text)
    if tags is not None:
        snippet["tags"] = [item.lstrip("#").strip() for item in re.split(r"[\s,]+", tags or "") if item.strip()][:30]
    tok = await google_token(db, acc, s, proxy)
    body = {"id": video_id, "snippet": snippet}
    r = await net.request("PUT", YT_API + "videos", params={"part": "snippet"}, headers={"Authorization": "Bearer " + tok},
                          json=body, proxy=proxy)
    if not r.ok:
        raise PostError(_g_err(r, "редактирование"))
    if cover and not await yt_thumbnail(db, acc, video_id, cover, s, proxy):
        raise PostError("YouTube: текст сохранён, но обложка не установлена. Нужны JPEG или PNG до 2 МБ и подтверждённый канал")


# ================================================================== TikTok (Content Posting API)
TT_API = "https://open.tiktokapis.com/v2/"
TT_TOKEN = TT_API + "oauth/token/"
TT_PUBLISH_SCOPES = "video.publish"
TT_ONE = 64 * 1024 * 1024           # до 64 МБ — одним куском
TT_CHUNK = 10 * 1024 * 1024


def _tt_code(r: net.Resp) -> tuple[str, str]:
    j = r.json() if isinstance(r.json(), dict) else {}
    e = j.get("error") or {}
    return (e.get("code") or ("ok" if r.ok else str(r.status))), (e.get("message") or "")


def _tt_human(code: str, msg: str) -> str:
    return {
        "unaudited_client_can_only_post_to_private_accounts": "До аудита Direct Post TikTok разрешает отправку только в закрытый аккаунт. Видимости ролика «Только я» недостаточно. Во входящие ничего не отправлено.",
        "scope_not_authorized": "TikTok: при входе не дали право публиковать — нажми «Разрешить публикацию» и поставь галочки",
        "access_token_invalid": "TikTok: вход устарел — войди через TikTok ещё раз",
        "spam_risk_too_many_posts": "TikTok: на сегодня лимит публикаций этого аккаунта исчерпан",
        "spam_risk_user_banned_from_posting": "TikTok запретил этому аккаунту публиковать через приложения",
        "reached_active_user_cap": "TikTok: дневной лимит приложения исчерпан — попробую позже",
        "url_ownership_unverified": "TikTok: для фото нужно подтвердить домен CRM в TikTok Developer Portal (Content Posting API → "
                                    "URL properties) — файл подтверждения CRM уже раздаёт",
        "privacy_level_option_mismatch": "TikTok: этот уровень приватности аккаунту недоступен",
        "rate_limit_exceeded": "TikTok: слишком часто — попробую позже",
    }.get(code, f"TikTok: {msg or code}"[:250])


async def tt_token(db, acc: dict, s: dict, proxy=None) -> str:
    from . import social
    d = acc["data"]
    if int(d.get("expires") or 0) > dbm.now() + 600:
        return d["access"]
    if not d.get("refresh"):
        raise PostError("TikTok: войди через TikTok ещё раз")
    r = await net.request("POST", TT_TOKEN, proxy=proxy, headers={"Content-Type": "application/x-www-form-urlencoded"},
                          data={"client_key": s.get("tt_client_key", ""), "client_secret": s.get("tt_client_secret", ""),
                                "grant_type": "refresh_token", "refresh_token": d["refresh"]})
    j = r.json() or {}
    if not j.get("access_token"):
        raise PostError("TikTok: не удалось продлить вход — войди ещё раз")
    d.update(access=j["access_token"], expires=dbm.now() + int(j.get("expires_in") or 86400))
    if j.get("refresh_token"):
        d["refresh"] = j["refresh_token"]
    if j.get("scope"):
        d["scope"] = j["scope"]
    await social.save_account(db, acc)
    return d["access"]


async def tt_creator(db, acc, settings, proxy=None):
    if not can_publish(acc):
        raise PostError("TikTok: подключи Direct Post и войди заново с правом video.publish")
    token = await tt_token(db, acc, settings, proxy)
    r = await net.request("POST", TT_API + "post/publish/creator_info/query/",
                          headers={"Authorization": "Bearer " + token}, json={}, proxy=proxy)
    code, msg = _tt_code(r)
    if code != "ok":
        raise PostError(_tt_human(code, msg))
    info = (r.json() or {}).get("data") or {}
    if not info.get("privacy_level_options"):
        raise PostError("TikTok не вернул доступную аудиторию. Проверь права Direct Post")
    return {key: info.get(key) for key in ("creator_nickname", "creator_username", "privacy_level_options",
            "comment_disabled", "duet_disabled", "stitch_disabled", "max_video_post_duration_sec")}


def tt_options(info, choice, ptype, duration):
    privacy = choice.get("privacy")
    if privacy not in info["privacy_level_options"]:
        raise PostError("TikTok: выбери доступную аудиторию в редакторе")
    limit = info.get("max_video_post_duration_sec")
    if ptype == "video" and limit and (not duration or duration > limit):
        raise PostError(f"TikTok: проверь длительность, максимум {limit} сек.")
    if choice.get("partner") and privacy not in ("PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS"):
        raise PostError("TikTok: для партнёрского контента выбери всех или друзей")
    options = {"privacy_level": privacy, "brand_content_toggle": bool(choice.get("partner")),
               "brand_organic_toggle": bool(choice.get("brand"))}
    for key in (("comment", "duet", "stitch") if ptype == "video" else ("comment",)):
        options["disable_" + key] = bool(info.get(key + "_disabled")) or not choice.get(key)
    return options


def with_title(title, text):
    title, text = title.strip(), text.strip()
    if not title or text.split("\n", 1)[0].strip() == title:
        return text
    return (title + "\n\n" + text).strip()


def tt_cover_ms(choice, duration, cover):
    if choice.get("cover_image"):
        if not cover:
            raise ValueError("Добавь картинку для обложки TikTok")
        return 0
    ms = choice.get("cover_ms", 0)
    if type(ms) is not int or ms < 0 or (duration and ms >= float(duration) * 1000):
        raise ValueError("Выбери кадр в пределах видео TikTok")
    return ms


def _tt_render(src, image, dest):
    probe = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height:stream_side_data=rotation", "-of", "json", src], timeout=30)
    stream = json.loads(probe)["streams"][0]
    w, h = stream["width"], stream["height"]
    if any(abs(x.get("rotation", 0)) == 90 for x in stream.get("side_data_list", [])):
        w, h = h, w
    filt = (f"[1:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1[c];"
            "[0:v][c]overlay=enable='lt(t,0.5)'[v]")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", src, "-i", image, "-filter_complex", filt,
        "-map", "[v]", "-map", "0:a:0?", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
        "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", dest],
        check=True, timeout=3600)


async def _tt_upload(f, h, options, title, text, st, proxy):
    privacy = options["privacy_level"]
    size = _size(f)
    if size <= TT_ONE:
        chunk, count = size, 1
    else:
        chunk, count = TT_CHUNK, size // TT_CHUNK          # последний кусок забирает остаток
    src = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}
    mode = "direct"
    r = await net.request("POST", TT_API + "post/publish/video/init/", headers=h, proxy=proxy,
                          json={"post_info": {**options, "title": with_title(title, text)}, "source_info": src})
    code, msg = _tt_code(r)
    if code != "ok":
        raise PostError(_tt_human(code, msg))
    d = (r.json() or {}).get("data") or {}
    up = d.get("upload_url")
    if not up or not d.get("publish_id"):
        raise PostError("TikTok не дал адрес для загрузки — попробую позже")
    for i in range(count):
        a = i * chunk
        b = size - 1 if i == count - 1 else a + chunk - 1
        rr = await net.request("PUT", up, body=_chunk(f["path"], a, b - a + 1), proxy=proxy, timeout=900,
                               headers={"Content-Type": _mime(f, "video"), "Content-Range": f"bytes {a}-{b}/{size}"})
        if rr.status >= 300:
            raise PostError(f"TikTok не принял файл ({rr.status}) — нажми «Повторить»")
    st.update(publish_id=d.get("publish_id"), mode=mode, started=dbm.now(), privacy=privacy)
    return {"wait": True}


async def tt_publish(db, acc: dict, t: dict, st: dict, s: dict, proxy=None) -> dict:
    from . import publish
    cap = t["cap"]
    if not st.get("publish_id"):
        if t["ptype"] not in ("video", "image"):
            raise PostError("TikTok принимает только видео и фото")
        choice = cap.get("tt_options") or {}
        if acc["id"] not in choice.get("accounts", []):
            raise PostError("TikTok: профиль изменился, заново выбери аудиторию в редакторе")
        info = await tt_creator(db, acc, s, proxy)
        options = tt_options(info, choice, t["ptype"], t.get("duration"))
        privacy = options["privacy_level"]
        st["username"] = info.get("creator_username")
        text = cap.get("text", "")
        title = cap.get("title", t.get("title") or "")
        h = {"Authorization": "Bearer " + acc["data"]["access"], "Content-Type": "application/json"}
        if t["ptype"] == "image":
            if not cfg.public_url:
                raise PostError("TikTok: для фото нужен PUBLIC_URL — TikTok сам скачивает картинки с сервера CRM")
            imgs = [publish.ig_jpeg(f) for f in t["flist"][:10]]          # TikTok берёт JPEG/WEBP
            body = {"media_type": "PHOTO", "post_mode": "DIRECT_POST",
                    "post_info": {**options, "title": title, "description": text, "auto_add_music": False},
                    "source_info": {"source": "PULL_FROM_URL", "photo_cover_index": 0, "photo_images": imgs}}
            r = await net.request("POST", TT_API + "post/publish/content/init/", headers=h, json=body, proxy=proxy)
            code, msg = _tt_code(r)
            if code != "ok":
                raise PostError(_tt_human(code, msg))
            st.update(publish_id=((r.json() or {}).get("data") or {}).get("publish_id"), mode="direct", privacy=privacy,
                      started=dbm.now())
            if not st["publish_id"]:
                raise PostError("TikTok не подтвердил приём фото")
            return {"wait": True}
        f = t["flist"][0]
        try:
            options["video_cover_timestamp_ms"] = tt_cover_ms(choice, t.get("duration"), t.get("cover"))
        except ValueError as exc:
            raise PostError(str(exc)) from exc
        if choice.get("cover_image"):
            with tempfile.TemporaryDirectory() as tmp:
                dest = os.path.join(tmp, "tiktok.mp4")
                try:
                    await asyncio.to_thread(_tt_render, f["path"], publish.cover_path(t["cover"]), dest)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    raise PostError("Не удалось подготовить копию TikTok с обложкой. Выбери кадр видео.") from exc
                return await _tt_upload({"path": dest, "name": "tiktok.mp4"}, h, options, title, text, st, proxy)
        return await _tt_upload(f, h, options, title, text, st, proxy)
    tok = await tt_token(db, acc, s, proxy)
    h = {"Authorization": "Bearer " + tok}
    r = await net.request("POST", TT_API + "post/publish/status/fetch/", headers=h, json={"publish_id": st["publish_id"]}, proxy=proxy)
    code, msg = _tt_code(r)
    if code != "ok":
        raise PostError(_tt_human(code, msg))
    d = (r.json() or {}).get("data") or {}
    status = d.get("status")
    user = (acc.get("name") or "").lstrip("@")
    if status == "PUBLISH_COMPLETE":
        ids = d.get("publicaly_available_post_id") or d.get("publicly_available_post_id") or []
        pid = str(ids[0]) if ids else ""
        note = ""
        if st.get("privacy") == "PUBLIC_TO_EVERYONE" and not pid:
            if dbm.now() - st.get("started", 0) < 2700:
                return {"wait": True}
            note = "TikTok обработал публикацию, видимость в ленте пока не подтверждена"
        elif st.get("privacy") != "PUBLIC_TO_EVERYONE":
            note = "Ограниченная аудитория TikTok"
        kind = "photo" if t.get("ptype") == "image" else "video"
        user = st.get("username") or user
        url = f"https://www.tiktok.com/@{user}/{kind}/{pid}" if pid and user else f"https://www.tiktok.com/@{user}" if user else ""
        return {"url": url, "ext": f"tt:{pid or st['publish_id']}", "note": note, "limited": bool(note)}
    if status == "SEND_TO_USER_INBOX":
        return {"draft": True, "url": f"https://www.tiktok.com/@{user}" if user else "", "ext": f"tt:{st['publish_id']}",
                "note": "Ролик лежит в черновиках TikTok — открой приложение TikTok (уведомление «Входящие») и нажми «Опубликовать». "
                        "Сразу в ленту TikTok разрешит после аудита приложения"}
    if status == "FAILED":
        raise PostError(f"TikTok не опубликовал: {d.get('fail_reason') or 'ошибка обработки'}")
    if dbm.now() - int(st.get("started") or dbm.now()) > 45 * 60:
        raise PostError("TikTok слишком долго обрабатывает — проверь в приложении")
    return {"wait": True}


# ================================================================== VK (VK ID → токен пользователя)
VKID_AUTH = "https://id.vk.com/authorize"
VKID_TOKEN = "https://id.vk.com/oauth2/auth"
VK_API = "https://api.vk.com/method/"
VK_V = "5.199"
VK_SCOPES = "wall photos video docs groups"


async def vk_auth_url(db, s: dict, state: str) -> str:
    if not s.get("vk_app_id"):
        raise PostError("Вставь ID приложения VK ID (Настройки → VK)")
    verifier, challenge = _pkce()
    await _save_verifier(db, "vk_pkce_", state, verifier)
    return VKID_AUTH + "?" + urlencode({"response_type": "code", "client_id": s["vk_app_id"], "redirect_uri": _redirect("vkid"),
                                        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
                                        "scope": VK_SCOPES})


async def _vk(method: str, token: str, proxy=None, **params) -> dict:
    r = await net.request("POST", VK_API + method, data=dict(params, access_token=token, v=VK_V), proxy=proxy)
    j = r.json() or {}
    if "error" in j:
        e = j["error"] if isinstance(j["error"], dict) else {"error_msg": str(j["error"])}
        code, msg = e.get("error_code"), e.get("error_msg", "")
        if code == 5:
            raise PostError("VK: вход устарел — нажми «Разрешить публикацию» у VK ещё раз")
        if code in (15, 27, 28, 200, 203, 204) and method.startswith("video."):
            raise NeedManual("VK: приложению не выдано право «video» — VK даёт его по заявке (devsupport@corp.vk.com). "
                             "Фото и текст CRM публикует сама, а это видео выложи вручную — файл и подпись ниже")
        if code in (15, 27, 214):
            raise PostError(f"VK: нет прав публиковать в этом сообществе (нужен админ или редактор): {msg}"[:250])
        if code == 7 or "permission" in msg.lower():
            raise PostError("VK: при входе не дали права (стена, фото) — включи их в настройках приложения VK ID и войди ещё раз")
        raise PostError(f"VK: {msg or code}"[:250])
    return j.get("response")


async def vk_exchange(db, s: dict, code: str, state: str, device_id: str, proxy=None) -> dict:
    from . import social
    verifier = await _pop_verifier(db, "vk_pkce_", state)
    if not verifier:
        raise PostError("VK: ссылка входа устарела — нажми «Разрешить публикацию» ещё раз")
    data = {"grant_type": "authorization_code", "code": code, "code_verifier": verifier, "client_id": s["vk_app_id"],
            "device_id": device_id, "redirect_uri": _redirect("vkid"), "state": state}
    if s.get("vk_app_secret"):
        data["client_secret"] = s["vk_app_secret"]
    r = await net.request("POST", VKID_TOKEN, data=data, proxy=proxy)
    j = r.json() or {}
    if not j.get("access_token"):
        raise PostError(f"VK: {j.get('error_description') or j.get('error') or r.status}"[:250])
    tok = {"vk_access": j["access_token"], "vk_refresh": j.get("refresh_token", ""), "vk_device": device_id,
           "vk_expires": dbm.now() + int(j.get("expires_in") or 3600), "vk_user": str(j.get("user_id") or ""),
           "vk_scope": j.get("scope", "")}
    groups = await _vk("groups.get", tok["vk_access"], proxy, filter="admin,editor", extended=1, count=100) or {}
    gl = groups.get("items") or []
    accs = await social.accounts(db, "vk")
    linked = []
    for a in accs:                         # подходящие уже добавленные сообщества получают права публикации
        ext = str(a.get("ext") or "")
        if ext.startswith("-") and any(str(-int(g["id"])) == ext for g in gl) or (ext and ext == tok["vk_user"]):
            a["data"].update(tok)
            await social.save_account(db, a)
            linked.append(a)
    if linked:
        return linked[0]
    if gl:                                  # сообществ в CRM ещё нет — добавим первое, где человек админ
        g = gl[0]
        return await social.add_account(db, "vk", ref=f"https://vk.com/{g.get('screen_name') or 'club' + str(g['id'])}",
                                        name=g.get("name") or "VK", data=tok, ext=str(-int(g["id"])))
    return await social.add_account(db, "vk", ref=f"https://vk.com/id{tok['vk_user']}", name="VK", data=tok, ext=tok["vk_user"])


async def vk_token(db, acc: dict, s: dict, proxy=None) -> str:
    from . import social
    d = acc["data"]
    if int(d.get("vk_expires") or 0) > dbm.now() + 300:
        return d["vk_access"]
    if not d.get("vk_refresh"):
        return d["vk_access"]
    data = {"grant_type": "refresh_token", "refresh_token": d["vk_refresh"], "client_id": s.get("vk_app_id", ""),
            "device_id": d.get("vk_device", ""), "state": secrets.token_urlsafe(12)}
    if s.get("vk_app_secret"):
        data["client_secret"] = s["vk_app_secret"]
    r = await net.request("POST", VKID_TOKEN, data=data, proxy=proxy)
    j = r.json() or {}
    if not j.get("access_token"):
        raise PostError("VK: не удалось продлить вход — нажми «Разрешить публикацию» у VK ещё раз")
    d.update(vk_access=j["access_token"], vk_refresh=j.get("refresh_token", d["vk_refresh"]),
             vk_expires=dbm.now() + int(j.get("expires_in") or 3600))
    await social.save_account(db, acc)
    return d["vk_access"]


async def _vk_upload(url: str, field: str, f: dict, ptype: str, proxy=None) -> dict:
    r = await net.request("POST", url, files=[(field, f.get("name") or os.path.basename(f["path"]), f["path"], _mime(f, ptype))],
                          proxy=proxy, timeout=900)
    j = r.json()
    if not r.ok or not isinstance(j, dict) or j.get("error"):
        raise PostError(f"VK не принял файл: {(j or {}).get('error') if isinstance(j, dict) else r.status}"[:200])
    return j


async def edit_wall(db, acc, st, settings, proxy, text):
    owner, pid = map(int, st["ext"][3:].split("_"))
    if owner != int(acc.get("ext") or acc["data"].get("vk_user") or 0):
        raise PostError("VK: изменился владелец стены")
    token = await vk_token(db, acc, settings, proxy)
    result = await _vk("wall.getById", token, proxy, posts=f"{owner}_{pid}")
    posts = result.get("items") if isinstance(result, dict) else result
    if not posts or posts[0].get("id") != pid or posts[0].get("owner_id") != owner:
        raise PostError("VK: запись недоступна")
    attachments = []
    for item in posts[0].get("attachments", []):
        kind = item["type"]
        if kind not in ("photo", "doc", "video"):
            raise PostError("Измени эту запись в VK, чтобы сохранить вложения")
        media = item[kind]
        ref = f"{kind}{media['owner_id']}_{media['id']}"
        if media.get("access_key"):
            ref += "_" + media["access_key"]
        attachments.append(ref)
    if not await _vk("wall.edit", token, proxy, owner_id=owner, post_id=pid,
                     message=text, attachments=",".join(attachments)):
        raise PostError("VK не подтвердил изменение")


async def vk_video_cover(db, acc: dict, t: dict, st: dict, s: dict, proxy=None) -> bool:
    from . import publish
    path = publish.media_path(t.get("cover") or "")
    if not path or not st.get("video"):
        raise PostError("VK: не найден файл обложки или видео")
    tok = await vk_token(db, acc, s, proxy)
    owner = int(acc.get("ext") or acc["data"].get("vk_user") or 0)
    owner_id, video_id = st["video"].split("_")
    if int(owner_id) != owner:
        raise PostError("VK: видео принадлежит другому аккаунту")
    srv = await _vk("video.getThumbUploadUrl", tok, proxy, owner_id=owner)
    up = await _vk_upload(srv["upload_url"], "file", {"path": path}, "image", proxy)
    fields = ("sha", "secret", "meta", "hash", "server", "user_id", "group_id", "request_id", "album_id")
    thumb = {k: up[k] for k in fields if k in up}
    if not thumb.get("hash"):
        raise PostError("VK не подтвердил загрузку обложки")
    result = await _vk("video.saveUploadedThumb", tok, proxy, owner_id=owner, video_id=int(video_id),
                       set_thumb=1, thumb_json=json.dumps(thumb, separators=(",", ":")))
    if not isinstance(result, dict) or not result.get("photo_id"):
        raise PostError("VK не подтвердил установку обложки")
    return True


async def vk_video_details(db, acc: dict, video_ref: str, s: dict, proxy=None) -> dict:
    tok = await vk_token(db, acc, s, proxy)
    owner = int(acc.get("ext") or acc["data"].get("vk_user") or 0)
    owner_id, video_id = video_ref.split("_")
    if int(owner_id) != owner:
        raise PostError("VK: видео принадлежит другому аккаунту")
    result = await _vk("video.get", tok, proxy, videos=video_ref)
    items = (result or {}).get("items") or []
    if not items:
        raise PostError("VK: видео не найдено")
    return items[0]


async def vk_video_edit(db, acc: dict, video_ref: str, s: dict, text: str, title: str = "", proxy=None):
    current = await vk_video_details(db, acc, video_ref, s, proxy)
    tok = await vk_token(db, acc, s, proxy)
    owner_id, video_id = video_ref.split("_")
    await _vk("video.edit", tok, proxy, owner_id=owner_id, video_id=video_id,
              name=(title or current.get("title") or "Видео")[:120], description=text[:5000])


async def vk_content_details(db, acc: dict, item: dict, s: dict, proxy=None) -> dict:
    ext = item.get("ext_id") or ""
    video_ref = item.get("video_ext") or (ext if ext.startswith("vkv:") else "")
    result = {"title": item.get("title") or "", "text": ""}
    if video_ref:
        video = await vk_video_details(db, acc, video_ref.split(":", 1)[-1], s, proxy)
        result.update(title=video.get("title") or result["title"], text=video.get("description") or "")
    if ext.startswith("vk:"):
        tok = await vk_token(db, acc, s, proxy)
        response = await _vk("wall.getById", tok, proxy, posts=ext[3:])
        posts = response.get("items") if isinstance(response, dict) else response
        if not posts:
            raise PostError("VK: запись не найдена")
        result["text"] = posts[0].get("text") or result["text"]
    return result


async def vk_content_edit(db, acc: dict, item: dict, s: dict, text: str, title: str = "", cover: str = "", proxy=None):
    ext = item.get("ext_id") or ""
    video_ref = item.get("video_ext") or (ext if ext.startswith("vkv:") else "")
    if ext.startswith("vk:"):
        await edit_wall(db, acc, {"ext": ext}, s, proxy, text)
    if video_ref:
        ref = video_ref.split(":", 1)[-1]
        await vk_video_edit(db, acc, ref, s, text, title=title, proxy=proxy)
        if cover:
            await vk_video_cover(db, acc, {"cover": cover}, {"video": ref}, s, proxy)
    elif cover:
        raise PostError("VK: обложку можно установить только у видео")


async def vk_publish(db, acc: dict, t: dict, st: dict, s: dict, proxy=None) -> dict:
    tok = await vk_token(db, acc, s, proxy)
    owner = int(acc.get("ext") or acc["data"].get("vk_user") or 0)
    if not owner:
        raise PostError("VK: не знаю, куда публиковать — обнови аккаунт VK в Настройках")
    gid = -owner if owner < 0 else None
    gp = {"group_id": gid} if gid else {}
    cap = t["cap"]
    text = cap.get("text", "").strip()
    title = cap.get("title", t.get("title") or "").strip()
    if t["ptype"] == "video":
        if not st.get("video"):
            f = t["flist"][0]
            v = await _vk("video.save", tok, proxy, name=title or text[:120] or "Видео", description=text[:5000], wallpost=0, **gp)
            res = await _vk_upload(v["upload_url"], "video_file", f, "video", proxy)
            vid = res.get("video_id") or v.get("video_id")
            if not vid or int(v.get("owner_id") or owner) != owner:
                raise PostError("VK не подтвердил загрузку видео на выбранную страницу")
            st["video"] = f"{owner}_{vid}"
            return {"wait": True}
        if t.get("cover") and not st.get("cover_checked"):
            try:
                await vk_video_cover(db, acc, t, st, s, proxy)
            except Exception:
                st["cover_warning"] = "VK Видео не подтвердил обложку. Повтори установку в редакторе."
            st["cover_checked"] = True
            return {"wait": True}
    attach = ["video" + st["video"]] if t["ptype"] == "video" else []
    if t["ptype"] in ("image", "gif", "document"):
        for f in t["flist"][:10]:
            if t["ptype"] in ("gif", "document"):
                srv = await _vk("docs.getWallUploadServer", tok, proxy, **gp)
                up = await _vk_upload(srv["upload_url"], "file", f, t["ptype"], proxy)
                doc = await _vk("docs.save", tok, proxy, file=up["file"], title=(f["name"] if t["ptype"] == "document" else title or "GIF"))
                dd = doc.get("doc") if isinstance(doc, dict) else (doc[0] if doc else {})
                attach.append(f"doc{dd['owner_id']}_{dd['id']}")
            else:
                srv = await _vk("photos.getWallUploadServer", tok, proxy, **gp)
                up = await _vk_upload(srv["upload_url"], "photo", f, "image", proxy)
                ph = await _vk("photos.saveWallPhoto", tok, proxy, photo=up["photo"], server=up["server"], hash=up["hash"], **gp)
                attach.append(f"photo{ph[0]['owner_id']}_{ph[0]['id']}")
    params = {"owner_id": owner, "message": with_title(title, text),
              "guid": st.setdefault("guid", secrets.token_hex(12))}
    if gid:
        params["from_group"] = 1
    if attach:
        params["attachments"] = ",".join(attach)
    r = await _vk("wall.post", tok, proxy, **params)
    pid = (r or {}).get("post_id")
    if not pid:
        raise PostError("VK не вернул пост")
    return {"url": f"https://vk.com/wall{owner}_{pid}", "ext": f"vk:{owner}_{pid}", "note": st.get("cover_warning", "")}


# ------------------------------------------------- VK: сторис (photos.saveStoryPhoto + stories.publish)
async def vk_story_publish(db, acc: dict, t: dict, st: dict, s: dict, proxy=None) -> dict:
    """Опубликовать сторис в VK. Фото и видео — разными методами, оба через stories.publish."""
    tok = await vk_token(db, acc, s, proxy)
    owner = int(acc.get("ext") or acc["data"].get("vk_user") or 0)
    if not owner:
        raise PostError("VK: не знаю, куда публиковать — обнови аккаунт VK в Настройках")
    gid = -owner if owner < 0 else None
    gp = {"group_id": gid} if gid else {}
    cap = t["cap"]
    text = (cap.get("text") or "").strip()[:500]
    story_id = st.get("story_id")
    is_video = (t["flist"][0].get("name") or "").lower().endswith((".mp4", ".mov", ".m4v", ".webm"))
    if not story_id:
        f = t["flist"][0]
        if is_video:
            # видео-сторис: сначала загружаем в сообщество, потом stories.publish
            v = await _vk("video.save", tok, proxy, name=(cap.get("title") or text[:120] or "Сторис"),
                          description=text[:5000], wallpost=0, **gp)
            up = await _vk_upload(v["upload_url"], "video_file", f, "video", proxy)
            vid = up.get("video_id") or v.get("video_id")
            if not vid:
                raise PostError("VK не подтвердил загрузку видео")
            owner_v = up.get("owner_id") or v.get("owner_id") or owner
            story_id = f"{owner_v}_{vid}"
        else:
            srv = await _vk("photos.getMessagesUploadServer", tok, proxy, peer_id=owner, **gp)
            up = await _vk_upload(srv["upload_url"], "photo", f, "image", proxy)
            ph = await _vk("photos.saveStoryPhoto", tok, proxy, photo=up["photo"], server=up["server"],
                           hash=up["hash"], user_id=owner, **gp)
            item = ph[0] if isinstance(ph, list) and ph else ph
            if not isinstance(item, dict) or not item.get("id"):
                raise PostError("VK не принял фото для сторис")
            story_id = f"{item.get('owner_id') or owner}_{item['id']}"
        st["story_id"] = story_id
    # stories.publish: либо готовый объект (photo_id/video_id), либо текстовая история
    story = st.get("story_obj")
    if not story:
        pid = int(story_id.split("_")[1])
        story = {"photo_id": -1, "video_id": -1}
        if is_video:
            story["video_id"] = pid
        else:
            story["photo_id"] = pid
        st["story_obj"] = story
    params = {"owner_id": owner, "media_type": "photo" if story.get("photo_id", -1) != -1 else "video"}
    if story.get("photo_id", -1) != -1:
        params["photo_id"] = story["photo_id"]
    else:
        params["video_id"] = story["video_id"]
    if text:
        params["text"] = text
    if gid:
        params["from_group"] = 1
    r = await _vk("stories.publish", tok, proxy, **params)
    sid = (r or {}).get("post_id") or (r or {}).get("id")
    if not sid:
        raise PostError("VK не опубликовал сторис — проверь права на сторис сообщества")
    return {"url": f"https://vk.com/story{owner}_{sid}", "ext": f"vkst:{owner}_{sid}"}


# ================================================================== X (OAuth 2.0 с PKCE)
X_AUTH = "https://x.com/i/oauth2/authorize"
X_API = "https://api.x.com/2/"
X_SCOPES = "tweet.read tweet.write users.read media offline.access"
X_CHUNK = 4 * 1024 * 1024
X_WARNINGS = ("other", "adult_content", "nudity", "graphic_violence")
X_WARNING_NAMES = {"other": "Деликатный контент", "adult_content": "Контент для взрослых",
                   "nudity": "Обнажённое тело", "graphic_violence": "Жестокий контент"}
X_TRANSIENT_STATUSES = {429, 500, 502, 503, 504}
X_METADATA_APIS = (X_API, "https://api.twitter.com/2/")
X_METADATA_V1 = "https://upload.twitter.com/1.1/media/metadata/create.json"


def _x_basic(s: dict) -> dict:
    if not s.get("x_client_secret"):
        return {}
    raw = f"{s['x_client_id']}:{s['x_client_secret']}".encode()
    return {"Authorization": "Basic " + base64.b64encode(raw).decode()}


async def x_auth_url(db, s: dict, state: str) -> str:
    if not s.get("x_client_id"):
        raise PostError("Вставь Client ID (OAuth 2.0) приложения X (Настройки → X)")
    verifier, challenge = _pkce()
    await _save_verifier(db, "x_pkce_", state, verifier)
    return X_AUTH + "?" + urlencode({"response_type": "code", "client_id": s["x_client_id"], "redirect_uri": _redirect("x"),
                                     "scope": X_SCOPES, "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})


def _x_human(r: net.Resp, what: str) -> str:
    j = r.json() if isinstance(r.json(), dict) else {}
    detail = str(j.get("detail") or j.get("error_description") or j.get("title") or
                 ((j.get("errors") or [{}])[0] or {}).get("message") or r.text[:150] or f"HTTP {r.status}")
    if r.status == 401:
        return "X: вход устарел — нажми «Разрешить публикацию» у X ещё раз"
    if r.status == 402 or "credit" in detail.lower():
        return "X: на счёте API нет кредитов — публикация в X платная, пополни баланс в console.x.com"
    if r.status == 429:
        return "X: лимит публикаций исчерпан — попробую позже"
    if r.status == 403 and "duplicate" in detail.lower():
        return "X: такой же пост уже есть — X не даёт публиковать дубли"
    return f"X ({what}): {detail}"[:250]


async def x_exchange(db, s: dict, code: str, state: str, proxy=None) -> dict:
    from . import social
    verifier = await _pop_verifier(db, "x_pkce_", state)
    if not verifier:
        raise PostError("X: ссылка входа устарела — нажми «Разрешить публикацию» ещё раз")
    r = await net.request("POST", X_API + "oauth2/token", headers=_x_basic(s), proxy=proxy,
                          data={"code": code, "grant_type": "authorization_code", "client_id": s["x_client_id"],
                                "redirect_uri": _redirect("x"), "code_verifier": verifier})
    j = r.json() or {}
    if not j.get("access_token"):
        raise PostError(_x_human(r, "вход"))
    data = {"x_access": j["access_token"], "x_refresh": j.get("refresh_token", ""), "x_expires": dbm.now() + int(j.get("expires_in") or 7200)}
    me = await net.request("GET", X_API + "users/me", headers={"Authorization": "Bearer " + data["x_access"]}, proxy=proxy)
    u = (me.json() or {}).get("data") or {}
    if not u.get("id"):
        raise PostError(_x_human(me, "профиль"))
    return await social.add_account(db, "x", ref="@" + u.get("username", ""), name="@" + u.get("username", ""), data=data, ext=str(u["id"]))


async def x_token(db, acc: dict, s: dict, proxy=None) -> str:
    from . import social
    d = acc["data"]
    if int(d.get("x_expires") or 0) > dbm.now() + 120:
        return d["x_access"]
    if not d.get("x_refresh"):
        raise PostError("X: нажми «Разрешить публикацию» у X ещё раз")
    r = await net.request("POST", X_API + "oauth2/token", headers=_x_basic(s), proxy=proxy,
                          data={"grant_type": "refresh_token", "refresh_token": d["x_refresh"], "client_id": s.get("x_client_id", "")})
    j = r.json() or {}
    if not j.get("access_token"):
        raise PostError(_x_human(r, "продление входа"))
    d.update(x_access=j["access_token"], x_refresh=j.get("refresh_token", d["x_refresh"]),
             x_expires=dbm.now() + int(j.get("expires_in") or 7200))
    await social.save_account(db, acc)
    return d["x_access"]


def x_fit(text: str, link: str = "", limit: int = 280) -> str:
    """X считает каждую ссылку за 23 символа."""
    def weight(s):
        return len(re.sub(r"https?://\S+", "x" * 23, s))
    text = plain(text).strip()
    if link and link not in text:
        text = (text + "\n" + link).strip()
    while weight(text) > limit:
        urls = re.findall(r"https?://\S+", text)
        tail = ("\n" + urls[-1]) if urls and text.endswith(urls[-1]) else ""
        body = text[: len(text) - len(tail)] if tail else text
        body = body[: max(0, len(body) - (weight(text) - limit) - 2)].rstrip() + "…"
        text = body + tail
    return text


def x_sensitive_warning(t: dict) -> str:
    """Категория предупреждения для медиа. Пусто — обычная публикация без предупреждения."""
    if not t.get("adult") or t["ptype"] == "text":
        return ""
    warning = t["cap"].get("x_warning") or ("adult_content" if t["adult"] == "adult" else "other")
    if warning not in X_WARNINGS:
        raise PostError("X: выбери допустимый тип предупреждения для медиа")
    return warning


async def x_mark_sensitive(media_id, warning: str, headers: dict, proxy=None) -> bool:
    """Ставим предупреждение самому файлу. False — оба адреса X временно недоступны."""
    flags = {warning: True}
    payload = {"id": str(media_id), "metadata": {"sensitive_media_warning": flags}}
    for base in X_METADATA_APIS:
        r = await net.request("POST", base + "media/metadata", headers=headers, proxy=proxy, json=payload)
        if r.status in X_TRANSIENT_STATUSES:
            log.warning("X media metadata unavailable: status=%s request_id=%s", r.status,
                        r.headers.get("x-request-id", ""))
            continue
        data = ((r.json() or {}).get("data") or {}) if isinstance(r.json(), dict) else {}
        if not r.ok or not data.get("id"):
            raise PostError(_x_human(r, "маркировка медиа"))
        associated = data.get("associated_metadata") or {}
        actual = associated.get("sensitive_media_warning")
        if actual is not None and not actual.get(warning):
            raise PostError("X: сервер не подтвердил предупреждение для медиа — пост не опубликован")
        return True
    r = await net.request("POST", X_METADATA_V1, headers=headers, proxy=proxy,
                          json={"media_id": str(media_id), "sensitive_media_warning": flags})
    if r.status in X_TRANSIENT_STATUSES:
        log.warning("X v1.1 media metadata unavailable: status=%s request_id=%s", r.status,
                    r.headers.get("x-request-id", ""))
        return False
    data = r.json() if isinstance(r.json(), dict) else {}
    if not r.ok or data.get("errors"):
        log.warning("X v1.1 media metadata rejected: status=%s body=%s", r.status, r.text[:200])
        return False
    return True


async def x_sensitive_fallback(acc: dict, t: dict, media: list, headers: dict, proxy=None) -> dict:
    """Резервный способ: создать пост сразу с флагом possibly_sensitive через актуальный API v2."""
    cap = t["cap"]
    body = {"text": x_fit(cap.get("text", ""), cap.get("link", "")),
            "media": {"media_ids": [str(m["id"]) for m in media]}, "possibly_sensitive": True}
    r = await net.request("POST", X_API + "tweets", headers=headers, json=body, proxy=proxy)
    tid = str(((r.json() or {}).get("data") or {}).get("id") or "")
    if not tid:
        raise PostError(_x_human(r, "публикация 18+ через флаг поста"))
    user = (acc.get("name") or acc.get("ref") or "").lstrip("@") or "i"
    return {"url": f"https://x.com/{user}/status/{tid}", "ext": f"x:{tid}",
            "note": "X применил общее предупреждение к медиа через флаг поста; его видимость зависит от настроек зрителя"}


async def x_publish(db, acc: dict, t: dict, st: dict, s: dict, proxy=None) -> dict:
    warning = x_sensitive_warning(t)
    tok = await x_token(db, acc, s, proxy)
    h = {"Authorization": "Bearer " + tok}
    ptype = t["ptype"]
    media = st.setdefault("media", [])
    files = t["flist"][:4 if ptype == "image" else 1] if ptype != "text" else []
    for f in files:
        m = next((x for x in media if x["token"] == f["token"]), None)
        if not m or not m.get("ready"):
            if ptype == "image" and not m:
                r = await net.request("POST", X_API + "media/upload", headers=h, proxy=proxy, timeout=300,
                                      data={"media_category": "tweet_image"},
                                      files=[("media", f.get("name") or "image.jpg", f["path"], _mime(f, "image"))])
                mid = ((r.json() or {}).get("data") or {}).get("id")
                if not mid:
                    raise PostError(_x_human(r, "фото"))
                m = {"token": f["token"], "id": mid, "ready": True}
                media.append(m)
            elif not m:
                size = _size(f)
                r = await net.request("POST", X_API + "media/upload/initialize", headers=h, proxy=proxy,
                                      json={"media_type": _mime(f, ptype), "total_bytes": size,
                                            "media_category": "tweet_gif" if ptype == "gif" else "tweet_video"})
                mid = ((r.json() or {}).get("data") or {}).get("id")
                if not mid:
                    raise PostError(_x_human(r, "видео"))
                for i, a in enumerate(range(0, size, X_CHUNK)):
                    rr = await net.request("POST", X_API + f"media/upload/{mid}/append", headers=h, proxy=proxy, timeout=600,
                                           data={"segment_index": i},
                                           files=[("media", "chunk", _chunk(f["path"], a, X_CHUNK), "application/octet-stream")])
                    if rr.status >= 300:
                        raise PostError(_x_human(rr, "загрузка видео"))
                rr = await net.request("POST", X_API + f"media/upload/{mid}/finalize", headers=h, proxy=proxy)
                if rr.status >= 300:
                    raise PostError(_x_human(rr, "обработка видео"))
                pi = ((rr.json() or {}).get("data") or {}).get("processing_info") or {}
                m = {"token": f["token"], "id": mid, "ready": not pi or pi.get("state") == "succeeded", "started": dbm.now()}
                media.append(m)
            if not m.get("ready"):
                rr = await net.request("GET", X_API + "media/upload", params={"command": "STATUS", "media_id": m["id"]},
                                       headers=h, proxy=proxy)
                pi = ((rr.json() or {}).get("data") or {}).get("processing_info") or {}
                if pi.get("state") == "failed":
                    raise PostError(f"X не обработал видео: {(pi.get('error') or {}).get('message') or 'формат не подошёл'}")
                if pi and pi.get("state") != "succeeded":
                    if dbm.now() - int(m.get("started") or dbm.now()) > 30 * 60:
                        raise PostError("X слишком долго обрабатывает видео")
                    return {"wait": True}
                m["ready"] = True
        if warning and m.get("sensitive_warning") != warning:
            if not await x_mark_sensitive(m["id"], warning, h, proxy):
                return await x_sensitive_fallback(acc, t, media, h, proxy)
            m.pop("sensitive_attempts", None)
            m["sensitive_warning"] = warning
    cap = t["cap"]
    body = {"text": x_fit(cap.get("text", ""), cap.get("link", ""))}
    if media:
        body["media"] = {"media_ids": [m["id"] for m in media]}
    r = await net.request("POST", X_API + "tweets", headers=h, json=body, proxy=proxy)
    tid = ((r.json() or {}).get("data") or {}).get("id")
    if not tid:
        raise PostError(_x_human(r, "пост"))
    user = (acc.get("name") or acc.get("ref") or "").lstrip("@") or "i"
    note = f"Маркировка «{X_WARNING_NAMES[warning]}» применена ко всем медиа; её видимость зависит от настроек зрителя" \
        if warning else ""
    return {"url": f"https://x.com/{user}/status/{tid}", "ext": f"x:{tid}", "note": note}


async def delete_tweet(db, acc: dict, st: dict, s: dict, proxy=None):
    """Удалить собственный пост X через API v2."""
    tid = str(st.get("ext") or "").split(":")[1]
    if not tid:
        raise PostError("X: не помню id поста")
    tok = await x_token(db, acc, s, proxy)
    r = await net.request("DELETE", X_API + f"tweets/{tid}", headers={"Authorization": "Bearer " + tok}, proxy=proxy)
    if not r.ok:
        raise PostError(_x_human(r, "удаление поста"))


async def edit_tweet(db, acc: dict, st: dict, s: dict, proxy=None, text: str = ""):
    """Изменить текст уже опубликованного поста X (API v2: POST /2/tweets/:id)."""
    tid = str(st.get("ext") or "").split(":")[1]
    if not tid:
        raise PostError("X: не помню id поста — открой его заново")
    tok = await x_token(db, acc, s, proxy)
    r = await net.request("POST", X_API + f"tweets/{tid}", headers={"Authorization": "Bearer " + tok},
                          json={"text": x_fit(text)}, proxy=proxy)
    if not r.ok:
        raise PostError(_x_human(r, "правка поста"))
    j = (r.json() or {}).get("data") or {}
    if not j.get("id"):
        raise PostError("X не подтвердил правку")


# ================================================================== Fur Affinity (по cookie, как браузер)
FA = "https://www.furaffinity.net"
FA_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
FA_RATING = {"": "0", "mature": "2", "adult": "1"}       # General / Mature / Adult — коды формы Fur Affinity


def _inputs(html: str, form_hint: str = "") -> dict:
    """Скрытые и обычные поля формы (берём форму, где action содержит form_hint)."""
    block = html
    if form_hint:
        m = re.search(r"<form[^>]*action=[\"'][^\"']*" + re.escape(form_hint) + r"[^\"']*[\"'][^>]*>(.*?)</form>", html, re.S | re.I)
        if m:
            block = m.group(1)
    out = {}
    for tag in re.findall(r"<input[^>]+>", block, re.I):
        name = re.search(r"name=[\"']([^\"']+)", tag)
        if not name:
            continue
        typ = (re.search(r"type=[\"']([^\"']+)", tag) or [None, "text"])[1].lower()
        if typ in ("file", "submit", "button", "image"):
            continue
        if typ in ("checkbox", "radio") and not re.search(r"\bchecked\b", tag, re.I):
            continue
        val = re.search(r"value=[\"']([^\"']*)", tag)
        out[name.group(1)] = _html.unescape(val.group(1)) if val else ""
    return out


def _fa_msg(html: str) -> str:
    m = re.search(r'class="[^"]*(?:redirect-message|notice-message|section-body alignleft)[^"]*"[^>]*>(.*?)</', html or "", re.S | re.I)
    txt = re.sub(r"<[^>]+>", " ", m.group(1)) if m else ""
    return _html.unescape(re.sub(r"\s+", " ", txt)).strip()[:180]


async def fa_publish(db, acc: dict, t: dict, st: dict, s: dict, proxy=None) -> dict:
    cookie = acc["data"].get("cookie") or ""
    if not cookie:
        raise PostError("Fur Affinity: вставь cookie аккаунта (⚙ у аккаунта) — без входа загрузить нельзя")
    if t["ptype"] not in ("image", "gif"):
        raise NeedManual("Fur Affinity: CRM загружает только картинки и GIF — текст выложи журналом вручную")
    h = {"User-Agent": FA_UA, "Cookie": cookie, "Referer": FA + "/submit/"}
    f = t["flist"][0]
    r = await net.request("GET", FA + "/submit/", headers=h, proxy=proxy, timeout=60)
    if r.status in (401, 403) or "logout" not in r.text.lower():
        raise PostError("Fur Affinity: cookie не подходит или устарел — скопируй a и b заново (⚙ у аккаунта)")
    form = _inputs(r.text, "/submit/upload")
    if not form.get("key"):
        raise PostError("Fur Affinity: не нашёл форму загрузки — возможно, сайт изменился. Выложи вручную, подписи в карточке поста")
    form["submission_type"] = "submission"
    r = await net.request("POST", FA + "/submit/upload/", data=form, headers=h, proxy=proxy, timeout=900,
                          files=[("submission", f.get("name") or os.path.basename(f["path"]), f["path"], _mime(f, "image"))])
    fin = _inputs(r.text, "/submit/finalize")
    if not fin.get("key"):
        raise PostError(f"Fur Affinity не принял файл: {_fa_msg(r.text) or r.status}")
    cap = t["cap"]
    tags = [x for x in re.split(r"[\s,]+", (cap.get("tags") or t.get("tags") or "").replace("#", "")) if x][:60]
    fin.update({"title": plain(cap.get("title") or t.get("title") or "Untitled")[:60], "message": plain(cap.get("text", ""))[:60000],
                "keywords": " ".join(tags), "rating": FA_RATING.get(t.get("adult") or "", "0")})
    for k, v in (("cat", "1"), ("atype", "1"), ("species", "1"), ("gender", "0")):
        fin.setdefault(k, v)
    r = await net.request("POST", FA + "/submit/finalize/", data=fin, headers=h, proxy=proxy, timeout=120)
    m = re.search(r"/view/(\d+)", getattr(r, "url", "") or "") or re.search(r"(?:og:url|canonical)[^>]+/view/(\d+)", r.text)
    if not m:
        raise PostError(f"Fur Affinity не опубликовал: {_fa_msg(r.text) or 'неизвестная ошибка'} — выложи вручную")
    return {"url": f"{FA}/view/{m.group(1)}/", "ext": f"fa:{m.group(1)}"}


PUBLISHERS = {"yt": yt_publish, "tt": tt_publish, "vk": vk_publish, "x": x_publish, "fa": fa_publish}
