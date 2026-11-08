"""Owner-only, opt-in Telegram news polling with persistent deduplication."""
import asyncio,hashlib,os,re,time
from email.utils import parsedate_to_datetime
import aiohttp
from .news_sources import collect

def status(store,account):
    if account!='main':return {'enabled':False}
    enabled=store.read(account,'settings')['value'].get('preferences',{}).get('ai_news_telegram') is True
    with store.db() as c:
        exists=c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='news_state'").fetchone()
        row=c.execute("SELECT value FROM news_state WHERE key='last_delivery'").fetchone() if exists else None
    return {'enabled':enabled,'configured':bool(destination()[0]),'last_delivery':float(row[0]) if row else None}

def destination():
    admins=[x.strip() for x in os.environ.get('ADMIN_IDS','').split(',') if x.strip()]
    chat=os.environ.get('TELEGRAM_CHAT_ID','') or (admins[0] if len(admins)==1 else '')
    token=os.environ.get('TELEGRAM_BOT_TOKEN') or os.environ.get('BOT_TOKEN')
    return (token,chat) if token and chat in admins and re.fullmatch(r'\d{5,20}',chat) else (None,None)

def identify(item):
    title=re.sub(r'\W+',' ',str(item.get('title','')).casefold()).strip()
    return hashlib.sha256(title.encode()).hexdigest()

def recent(item,now):
    try:return 0<=now-parsedate_to_datetime(item['date']).timestamp()<=7200
    except (ValueError,KeyError,TypeError,OverflowError):return False

async def send(token,chat,text):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.post('https://api.telegram.org/bot'+token+'/sendMessage',json={
                'chat_id':chat,'text':text[:3900],'link_preview_options':{'is_disabled':True}}) as r:
                result=await r.json()
                return r.status==200 and result.get('ok') is True
    except (aiohttp.ClientError,asyncio.TimeoutError,ValueError):return False

async def cycle(store,fetch=collect,deliver=send):
    prefs=store.read('main','settings')['value'].get('preferences',{})
    if prefs.get('ai_news_telegram') is not True:return
    token,chat=destination()
    if not token:return
    with store.db() as c:
        c.execute('CREATE TABLE IF NOT EXISTS news_seen(id TEXT PRIMARY KEY,created REAL)')
        c.execute('CREATE TABLE IF NOT EXISTS news_state(key TEXT PRIMARY KEY,value TEXT)')
        baseline=c.execute("SELECT value FROM news_state WHERE key='initialized'").fetchone()
    data=await asyncio.to_thread(fetch,'artificial intelligence OR 人工智能 OR искусственный интеллект')
    items={identify(i):i for g in data['regions'] for i in g['items']}
    if not items:return
    now=time.time()
    with store.db() as c:
        c.execute('DELETE FROM news_seen WHERE created<?',(now-7*86400,))
        known={r[0] for r in c.execute('SELECT id FROM news_seen')}
    if not baseline:
        # Establish baseline without replaying yesterday's feed.
        ok=await deliver(token,chat,'Новости ИИ подключены. Буду присылать новые публикации со ссылками. Проверка каждые 2 минуты; появление зависит от индексации источников. Старую ленту не пересылаю.')
        if not ok:return
        with store.db() as c:
            c.executemany('INSERT OR IGNORE INTO news_seen VALUES(?,?)',[(k,now) for k in items])
            c.execute("INSERT OR REPLACE INTO news_state VALUES('initialized','1')")
            c.execute("INSERT OR REPLACE INTO news_state VALUES('last_delivery',?)",(str(now),))
        return
    fresh=[(key,i) for key,i in items.items() if key not in known and recent(i,now)][:3]
    if not fresh:return
    message='Новое об ИИ\n\n'+'\n\n'.join(i['title'][:450]+'\n'+i['url'][:550] for _,i in fresh)
    if await deliver(token,chat,message):
        with store.db() as c:
            c.executemany('INSERT OR IGNORE INTO news_seen VALUES(?,?)',[(key,now) for key,_ in fresh])
            c.execute("INSERT OR REPLACE INTO news_state VALUES('last_delivery',?)",(str(now),))

async def monitor(store):
    while True:
        try:await cycle(store)
        except asyncio.CancelledError:raise
        except Exception:pass  # No credentials or provider URLs in application logs.
        await asyncio.sleep(120)
