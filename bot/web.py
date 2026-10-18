"""Веб-сервер внутри бота: панель CRM (+ приложение на телефон), API и ссылка на скачивание с учётом перехода."""
import hmac, json, logging, os, secrets, time
from aiohttp import web
from . import api, db as dbm, runtime
from .config import cfg

log = logging.getLogger(__name__)
STATIC = os.path.join(os.path.dirname(__file__), "static")
COOKIE = "crm"
_codes: dict[str, float] = {}       # одноразовые коды входа из /panel


# ---------- Вход ----------
def make_token(ttl: int) -> str:
    exp = str(int(time.time()) + ttl)
    return f"{exp}.{runtime.sign(exp, 32)}"


def check_token(tok: str | None) -> bool:
    try:
        exp, sig = (tok or "").split(".", 1)
        return int(exp) > time.time() and hmac.compare_digest(sig, runtime.sign(exp, 32))
    except Exception:
        return False


def issue_login_code() -> str:
    now = time.time()
    for c, exp in list(_codes.items()):
        if exp < now:
            _codes.pop(c, None)
    code = f"{secrets.randbelow(10**6):06d}"
    _codes[code] = now + 600
    return code


def login_link() -> str:
    return f"{cfg.public_url}/login?t={make_token(3600)}"


def _authed(request) -> bool:
    if check_token(request.cookies.get(COOKIE)):
        return True
    auth = request.headers.get("Authorization", "")
    return auth.startswith("Bearer ") and check_token(auth[7:])


def _session_response(data: dict) -> web.Response:
    tok = make_token(90 * 86400)
    resp = web.json_response(dict(data, token=tok))
    resp.set_cookie(COOKIE, tok, max_age=90 * 86400, httponly=True, samesite="Lax", secure=cfg.public_url.startswith("https"))
    return resp


def build_app(db, bot) -> web.Application:
    routes = web.RouteTableDef()

    async def send(uid: int, text: str):
        await bot.send_message(uid, text)

    async def report():
        from . import crm, notify
        await notify.admins(bot, await crm.daily_report(db))

    ctx = api.Ctx(send=send, report=report)

    @routes.get("/health")
    async def health(_):
        return web.Response(text="ok")

    @routes.get("/login")
    async def login_get(request):
        """Вход по ссылке из /panel: ставим куку и открываем панель."""
        tok = request.query.get("t")
        if not check_token(tok):
            return web.Response(status=302, headers={"Location": "/?expired=1"})
        long_tok = make_token(90 * 86400)
        # токен ещё и в адресе (#t=…): панель сохранит его — на iPhone приложение с экрана «Домой» не видит куки Safari
        resp = web.Response(status=302, headers={"Location": f"/#t={long_tok}"})
        resp.set_cookie(COOKIE, long_tok, max_age=90 * 86400, httponly=True, samesite="Lax",
                        secure=cfg.public_url.startswith("https"))
        return resp

    @routes.post("/api/login")
    async def login_post(request):
        try:
            body = await request.json()
        except Exception:
            body = {}
        code = str(body.get("code", "")).strip()
        pwd = str(body.get("password", ""))
        if code and _codes.get(code, 0) > time.time():
            _codes.pop(code, None)
            return _session_response({"ok": True})
        if cfg.panel_password and pwd and hmac.compare_digest(pwd, cfg.panel_password):
            return _session_response({"ok": True})
        return web.json_response({"error": "Неверный или просроченный код"}, status=401)

    @routes.post("/api/logout")
    async def logout(_):
        resp = web.json_response({"ok": True})
        resp.del_cookie(COOKIE)
        return resp

    @routes.get("/go/{uid}/{sig}")
    async def go(request):
        """Ссылка «Скачать» из бота: отмечаем переход и отправляем на страницу приложения."""
        uid, sig = request.match_info["uid"], request.match_info["sig"]
        if uid.isdigit() and hmac.compare_digest(sig, runtime.sign(uid, 10)):
            try:
                await dbm.stage(db, int(uid), "download")
            except Exception as e:
                log.warning("Не записан переход к скачиванию %s: %s", uid, e)
        return web.Response(status=302, headers={"Location": cfg.app_url or "/"})

    @routes.route("*", "/api/{tail:.*}")
    async def api_any(request):
        if not _authed(request):
            return web.json_response({"error": "auth"}, status=401)
        body = {}
        if request.method == "POST":
            try:
                body = await request.json()
            except Exception:
                body = {}
        status, data = await api.handle(db, ctx, request.method, request.path, dict(request.query), body)
        return web.json_response(data, status=status, dumps=lambda o: json.dumps(o, ensure_ascii=False, default=str))

    async def static_file(name: str, ctype: str | None = None, cache: str = "no-cache"):
        path = os.path.join(STATIC, name)
        resp = web.FileResponse(path, headers={"Cache-Control": cache})
        if ctype:
            resp.content_type = ctype
        return resp

    @routes.get("/")
    async def index(_):
        return await static_file("index.html")

    @routes.get("/manifest.webmanifest")
    async def manifest(_):
        return await static_file("manifest.webmanifest", "application/manifest+json")

    @routes.get("/sw.js")
    async def sw(_):
        return await static_file("sw.js", "application/javascript")

    @routes.get("/{name:icon-[0-9a-z]+\\.png|apple-touch-icon\\.png|favicon\\.png}")
    async def icons(request):
        return await static_file(request.match_info["name"], "image/png", "public, max-age=604800")

    app = web.Application()
    app.add_routes(routes)
    return app


async def start(db, bot) -> web.AppRunner:
    app = build_app(db, bot)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
    log.info("Панель CRM: порт %s, адрес %s", cfg.port, cfg.public_url or "(PUBLIC_URL не задан)")
    return runner
