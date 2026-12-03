"""aiohttp routes mounted into CRM. Identity comes from its signed Telegram session."""
import asyncio
import json
import os
import pathlib
import re
import secrets
import time
from urllib.parse import urlsplit
import aiohttp
from aiohttp import web
from .hub_store import Store, Conflict
from . import tbank,news_alerts,workers

ROLES = {'script':'Сценарист','packaging':'Упаковщик','shorts':'Монтажёр','distribution':'Координатор','chat':'Команда'}
ROLE_GUIDES = {
    'script':'Разделяй реплики и описание кадров. Учитывай хронометраж: ориентир 2–2,5 слова речи в секунду; хук на 3 секунды — до 7 слов. Для ролика на 45 секунд суммарно не более 100 слов автора. В конце посчитай слова реплик. Не добавляй длинное вступление перед самим сценарием.',
    'packaging':'Твоя роль — заголовки, идеи обложек, описания, позиционирование и соответствие площадке. Не приписывай Упаковщику цветокоррекцию и обработку звука. Не утверждай, что изображение уже создано, если возвращаешь лишь его описание.',
    'shorts':'Предлагай короткие версии и монтажный план. Если исходное видео или расшифровка не переданы, не выдумывай найденные таймкоды. Рендеринг в этом облачном запросе недоступен.',
    'distribution':'Подготовь тексты и план публикации отдельно по площадкам. Ничего не отправлено в соцсети этим запросом.',
    'chat':'Отвечай по существу, естественным русским языком. Отделяй сведения из запроса от предположений.'}
SECRET_NAMES = {'openrouter','discord-команда','discord-сценарист','discord-монтажер','discord-упаковщик'}
STATIC = pathlib.Path(__file__).parent/'static'


def mount(app, identity, data_dir, public_url):
    """identity(request) -> await {account, subject}; must reject shared CRM viewers."""
    key = os.environ.get('STUDIO_VAULT_KEY','')
    if not key:
        # CRM remains available until the operator provisions a proper independent vault key.
        async def unavailable(request):
            return web.json_response({'error':'Студия ещё не активирована: настрой хранилище ключей на Amvera.'},status=503)
        app.router.add_route('*','/studio/{tail:.*}',unavailable)
        return
    folder = pathlib.Path(data_dir)/'studio';folder.mkdir(parents=True,exist_ok=True)
    store = Store(folder/'accounts.sqlite3',key)
    workers.init(store)
    origin = public_url.rstrip('/')
    if urlsplit(origin).scheme!='https' and not os.environ.get('STUDIO_DEV')=='1':
        raise ValueError('Облачной студии нужен PUBLIC_URL с HTTPS.')
    tasks = set()
    limits = (max(1,min(1000,int(os.environ.get('STUDIO_DAILY_REQUESTS','10')))),
              max(1,min(10000,int(os.environ.get('STUDIO_GLOBAL_REQUESTS','40')))))

    async def who(request, browser_only=False):
        auth=request.headers.get('Authorization','')
        if auth.startswith('StudioDevice ') and not browser_only:
            device=store.device(auth[len('StudioDevice '):])
            if device:
                return {'account':device['account'],'device':device['id']}
            raise web.HTTPUnauthorized(text='Устройство отключено. Подключи заново.')
        actor=await identity(request)
        if not actor:
            raise web.HTTPUnauthorized(text='Войди по новой ссылке /panel из Telegram.')
        if request.method!='GET' and request.headers.get('Origin')!=origin:
            raise web.HTTPForbidden(text='Запрос должен исходить из аккаунта студии.')
        return actor

    def reply(value,status=200):
        return web.json_response(value,status=status,headers={'Cache-Control':'no-store'})

    async def body(request):
        if request.content_type!='application/json' or request.content_length and request.content_length>300_000:
            raise ValueError('Некорректный запрос.')
        value=await request.json()
        if not isinstance(value,dict):raise ValueError('Нужен объект запроса.')
        return value

    async def api(request):
        try:
            path=request.match_info['tail']
            if path=='pair/claim' and request.method=='POST':
                b=await body(request)
                # Random 48-bit code; no account or credentials may be chosen by the claimant.
                return reply(store.claim(b.get('code',''),b.get('name','Мой компьютер')))
            if path=='billing/webhook' and request.method=='POST':
                b=await body(request)
                if not tbank.verify_notice(b):raise web.HTTPForbidden(text='Некорректная подпись банка.')
                pid=str(b.get('PaymentId',''))
                if not re.fullmatch('[0-9]{1,30}',pid):raise ValueError('Некорректный платёж.')
                payment=await tbank.payment(pid)
                with store.db() as c:
                    order=c.execute('SELECT id FROM orders WHERE provider_id=?',(pid,)).fetchone()
                if order:store.settle(order['id'],payment)
                return web.Response(text='OK',headers={'Cache-Control':'no-store'})
            actor=await who(request,browser_only=path in ('pair','revoke','secrets','worker/control','run/review'))
            account=actor['account']
            if path=='run/review' and request.method=='POST':
                b=await body(request)
                with store.db() as c:
                    row=c.execute("SELECT id FROM runs WHERE id=? AND account=? AND status='review'",(str(b.get('id','')),account)).fetchone()
                    if not row:raise ValueError('Готовый черновик не найден.')
                    c.execute('INSERT OR REPLACE INTO run_approvals VALUES(?,?)',(account,row['id']))
                return reply({'ok':True})
            if path=='worker/control' and request.method=='POST':return reply(workers.enqueue(store,account,await body(request)),202)
            if path in ('worker/poll','worker/ack') and request.method=='POST':
                if not actor.get('device'):raise web.HTTPForbidden(text='Только сопряжённый компьютер.')
                fn=workers.poll if path=='worker/poll' else workers.ack
                return reply(fn(store,account,actor['device'],await body(request)))
            if path=='account' and request.method=='GET':
                with store.db() as c:
                    row=c.execute('SELECT until FROM entitlements WHERE account=?',(account,)).fetchone()
                    approved={r[0] for r in c.execute('SELECT id FROM run_approvals WHERE account=?',(account,))}
                    runs=[dict(r)|{'approved':r['id'] in approved} for r in c.execute('SELECT * FROM runs WHERE account=? ORDER BY created DESC LIMIT 40',(account,))]
                return reply({'account':account,'workers':workers.overview(store,account),'commands':workers.commands(store,account),'news':news_alerts.status(store,account),'plan':store.plan(account),'settings':store.read(account,'settings'),
                              'projects':store.read(account,'projects'),'devices':store.devices(account),
                              'credentials':store.secrets_status(account),'runs':runs,
                              'provider':{'name':'OpenRouter Free','ready':bool(os.environ.get('OPENROUTER_API_KEY') or store.secret(account,'openrouter')),
                                          'model':'openrouter/free','paid_models':False,'quota':store.quota(account,limits[0])},
                              'subscription':{'until':row[0] if row else None,'checkout_ready':billing_ready(),
                                              'test':os.environ.get('STUDIO_BILLING_MODE','test')!='live',
                                              'price':os.environ.get('STUDIO_PRICE_RUB','')}})
            if path in ('settings','projects') and request.method=='POST':
                b=await body(request);value=b.get('value',{})
                if not isinstance(value,dict):raise ValueError('Неверный формат настроек.')
                if path=='settings' and set(value)-{'appearance','voices','connections','preferences','agent_profiles'}:
                    raise ValueError('Секреты сохраняются только в защищённое хранилище.')
                return reply(store.write(account,path,int(b.get('revision',0)),value))
            if path=='pair' and request.method=='POST':
                return reply({'code':store.pair(account),'expires_in':300})
            if path=='revoke' and request.method=='POST':
                b=await body(request);store.revoke(account,str(b.get('id','')));return reply({'ok':True})
            if path=='secrets' and request.method=='POST':
                b=await body(request);name=b.get('name')
                if name not in SECRET_NAMES:raise ValueError('Неизвестное подключение.')
                store.save_secret(account,name,b.get('value'));return reply({'ok':True})
            if path=='device/secrets' and request.method=='POST':
                if not actor.get('device'):raise web.HTTPForbidden(text='Только сопряжённое устройство.')
                b=await body(request)
                # Explicit restore/upload on the trusted computer. Never expose to a browser account response.
                if b.get('restore') is True:
                    return reply({x['name']:store.secret(account,x['name']) for x in store.secrets_status(account)})
                values=b.get('values',{})
                if not isinstance(values,dict) or set(values)-SECRET_NAMES:raise ValueError('Неизвестное подключение.')
                for name,value in values.items():store.save_secret(account,name,value)
                return reply({'ok':True})
            if path=='run' and request.method=='POST':
                b=await body(request);stage=str(b.get('stage','script'));prompt=str(b.get('prompt','')).strip()
                if stage not in ROLES or not prompt or len(prompt)>20000:raise ValueError('Добавь задачу до 20 000 символов.')
                if not(os.environ.get('OPENROUTER_API_KEY') or store.secret(account,'openrouter')):
                    return reply({'error':'Владелец ещё не подключил общий OpenRouter.'},503)
                with store.db() as c:
                    if c.execute("SELECT count(*) FROM runs WHERE account=? AND status IN ('queued','running')",(account,)).fetchone()[0]>=2:
                        raise ValueError('Дождись выполнения текущих задач.')
                if b.get('executor')=='desktop':
                    return reply(workers.enqueue(store,account,{'op':'task','stage':stage,'project':b.get('project')}),202)
                store.reserve(account,*limits);rid=secrets.token_hex(16)
                with store.db() as c:c.execute('INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (rid,account,str(b.get('project',''))[:80],stage,'queued','','','{}','',time.time()))
                task=asyncio.create_task(generate(account,rid,stage,prompt));tasks.add(task);task.add_done_callback(tasks.discard)
                return reply({'id':rid},202)
            if path=='billing/checkout' and request.method=='POST':
                if not billing_ready():return reply({'error':'Оплата ещё не активирована владельцем.'},503)
                b=await body(request);email=str(b.get('email','')).strip()
                if not re.fullmatch(r'[^\s@]{1,100}@[^\s@]{1,150}\.[^\s@]{2,30}',email):raise ValueError('Нужен email для чека.')
                oid=secrets.token_hex(16);amount=os.environ['STUDIO_PRICE_RUB']
                with store.db() as c:c.execute('INSERT INTO orders VALUES(?,?,?,?,?,?,?)',(oid,account,amount,'RUB','created',None,time.time()))
                pid,url=await tbank.checkout(oid,amount,email,origin)
                with store.db() as c:c.execute('UPDATE orders SET provider_id=? WHERE id=?',(pid,oid))
                return reply({'url':url,'order':oid})
            if path=='billing/check' and request.method=='POST':
                b=await body(request)
                with store.db() as c:order=c.execute('SELECT * FROM orders WHERE account=? AND id=?',(account,str(b.get('order','')))).fetchone()
                if not order or not order['provider_id']:raise ValueError('Платёж не найден.')
                return reply({'paid':store.settle(order['id'],await tbank.payment(order['provider_id']))})
            return reply({'error':'Метод не найден.'},404)
        except Conflict as e:return reply({'error':str(e)},409)
        except ValueError as e:
            return reply({'error':str(e)[:350]},400)
        except (TypeError,KeyError):
            return reply({'error':'Не удалось выполнить запрос. Проверь данные, квоту и актуальность версии.'},400)
        except web.HTTPException as e:return reply({'error':e.text},e.status)
        except (aiohttp.ClientError,asyncio.TimeoutError):return reply({'error':'Сервис временно недоступен. Попробуй позже.'},502)

    async def generate(account,rid,stage,prompt):
        with store.db() as c:c.execute("UPDATE runs SET status='running' WHERE id=?",(rid,))
        try:
            secret=store.secret(account,'openrouter') or os.environ.get('OPENROUTER_API_KEY','')
            instruction=(f'Ты {ROLES[stage]} в видеостудии. Отвечай на русском. Не выдумывай факты, ссылки, цифры, '
                         'операции с файлами или публикации. У тебя сейчас текстовое задание без инструментов. '
                         'Текущий облачный модуль составляет текстовые черновики; монтаж и управление программами требуют отдельного локального исполнителя. '
                         'Не обещай автоматический результат инструментов, которых сейчас у тебя нет. '
                         'Без похвалы заданию и лишних английских вставок. Верни полезный материал; отдельно укажи, что автору проверить. '
                         +ROLE_GUIDES[stage])
            payload={'model':'openrouter/free','messages':[{'role':'system','content':instruction},{'role':'user','content':prompt}],
                     'max_tokens':6000,'provider':{'max_price':{'prompt':0,'completion':0}}}
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=150)) as session:
                async with session.post('https://openrouter.ai/api/v1/chat/completions',json=payload,
                    headers={'Authorization':'Bearer '+secret,'X-Title':'Orsofey Studio'}) as response:
                    if response.status!=200:raise ValueError('Бесплатная модель временно недоступна или исчерпана квота.')
                    result=await response.json()
            text=result['choices'][0]['message']['content']
            if not isinstance(text,str) or not text.strip():raise ValueError('Пустой ответ модели.')
            finish=result['choices'][0].get('finish_reason')
            incomplete=finish not in (None,'stop')
            error='Ответ оборвался или был остановлен провайдером. Это неполный черновик: сократи задачу или повтори позже.' if incomplete else ''
            usage=dict(result.get('usage') or {},finish_reason=finish)
            with store.db() as c:c.execute("UPDATE runs SET status=?,output=?,model=?,usage=?,error=? WHERE id=?",
                ('failed' if incomplete else 'review',text,str(result.get('model','')),json.dumps(usage),error,rid))
        except asyncio.CancelledError:
            with store.db() as c:c.execute("UPDATE runs SET status='interrupted',error='Сервер перезапущен' WHERE id=?",(rid,))
            raise
        except Exception:
            with store.db() as c:c.execute("UPDATE runs SET status='failed',error='Модель недоступна. Квота не гарантируется; повтори позже.' WHERE id=?",(rid,))

    def billing_ready():
        return tbank.ready()

    async def page(request):
        name=request.match_info.get('name') or 'index.html'
        if name not in ('index.html','hub.css','hub.js','guide.html','guide.css','video-catalog.js'):raise web.HTTPNotFound()
        return web.FileResponse(STATIC/name,headers={'Cache-Control':'no-cache',
          'Content-Security-Policy':"default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})

    async def download(request):
        name=request.match_info['name']
        if name not in ('OrsofeyStudio-Android.apk','OrsofeyStudio-Desktop.zip','OrsofeyStudio-Windows-update.zip'):raise web.HTTPNotFound()
        file=pathlib.Path(__file__).parent/'downloads'/name
        if not file.is_file():raise web.HTTPNotFound()
        return web.FileResponse(file,headers={'Content-Disposition':'attachment; filename="'+name+'"','Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'})

    async def release(request):
        return web.FileResponse(pathlib.Path(__file__).parent/'releases.json',headers={'Cache-Control':'no-cache'})

    async def skin(request):
        name=request.match_info['name']
        if not re.fullmatch(r'(0[1-9]|10)\.png',name):raise web.HTTPNotFound()
        return web.FileResponse(pathlib.Path(__file__).parent/'skins'/name)

    async def cleanup(_):
        for task in tasks:task.cancel()
        if tasks:await asyncio.gather(*tasks,return_exceptions=True)
    with store.db() as c:c.execute("UPDATE runs SET status='interrupted' WHERE status IN ('queued','running')")
    app.router.add_route('*','/studio/api/{tail:.*}',api)
    app.router.add_get('/studio/releases.json',release)
    app.router.add_get('/studio/downloads/{name}',download)
    app.router.add_get('/studio/skins/{name}',skin)
    app.router.add_get('/studio/',page)
    app.router.add_get('/studio/{name}',page)
    async def startup(_):
        from .news_alerts import monitor
        task=asyncio.create_task(monitor(store));tasks.add(task);task.add_done_callback(tasks.discard)
    app.on_startup.append(startup)
    app.on_cleanup.append(cleanup)
