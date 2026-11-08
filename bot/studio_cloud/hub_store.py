"""Account-scoped cloud state. No desktop paths or plaintext credentials in SQLite."""
import contextlib
import hashlib
import json
import secrets
import sqlite3
import time
from cryptography.fernet import Fernet


class Conflict(ValueError):
    pass


class Store:
    def __init__(self, path, vault_key):
        self.path = str(path)
        self.vault = Fernet(vault_key.encode() if isinstance(vault_key, str) else vault_key)
        with self.db() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS documents(account TEXT,key TEXT,revision INTEGER,value TEXT,
              PRIMARY KEY(account,key));
            CREATE TABLE IF NOT EXISTS credentials(account TEXT,name TEXT,value BLOB,updated REAL,
              PRIMARY KEY(account,name));
            CREATE TABLE IF NOT EXISTS pairs(code TEXT PRIMARY KEY,account TEXT,expires REAL);
            CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,account TEXT,name TEXT,
              token_hash TEXT UNIQUE,created REAL,seen REAL,revoked INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS requests(account TEXT,day TEXT,count INTEGER,
              PRIMARY KEY(account,day));
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,account TEXT,project TEXT,stage TEXT,
              status TEXT,output TEXT,model TEXT,usage TEXT,error TEXT,created REAL);
            CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,account TEXT,amount TEXT,
              currency TEXT,status TEXT,provider_id TEXT UNIQUE,created REAL);
            CREATE TABLE IF NOT EXISTS entitlements(account TEXT PRIMARY KEY,until REAL);
            ''')

    @contextlib.contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=20)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def read(self, account, key):
        with self.db() as c:
            row = c.execute('SELECT revision,value FROM documents WHERE account=? AND key=?', (account,key)).fetchone()
        return {'revision': row['revision'], 'value': json.loads(row['value'])} if row else {'revision':0,'value':{}}

    def plan(self, account):
        if account=='main':return {'id':'owner','projects':10000,'devices':10}
        with self.db() as c:
            row=c.execute('SELECT until FROM entitlements WHERE account=?',(account,)).fetchone()
        paid=bool(row and row[0]>time.time())
        return {'id':'studio' if paid else 'free','projects':50 if paid else 3,'devices':5 if paid else 1}

    def write(self, account, key, revision, value):
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False)
        if len(raw.encode()) > 250_000:
            raise ValueError('Слишком большой документ.')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if key=='projects':
                row=c.execute('SELECT until FROM entitlements WHERE account=?',(account,)).fetchone()
                limit=10000 if account=='main' else (50 if row and row[0]>time.time() else 3)
                if len(value)>limit:
                    raise ValueError('Достигнут лимит проектов тарифа. Сохрани материалы и освободи место.')
            old = c.execute('SELECT revision FROM documents WHERE account=? AND key=?',(account,key)).fetchone()
            if (old['revision'] if old else 0) != revision:
                raise Conflict('На другом устройстве есть новая версия. Обнови данные перед сохранением.')
            c.execute('INSERT OR REPLACE INTO documents VALUES(?,?,?,?)',(account,key,revision+1,raw))
        return {'revision':revision+1,'value':value}

    def save_secret(self, account, name, value):
        if not isinstance(value,str) or not value or len(value)>4096:
            raise ValueError('Некорректный секрет.')
        # Bind the ciphertext to its tenant and name: copying rows cannot move a secret between accounts.
        raw = json.dumps([account,name,value],ensure_ascii=False).encode()
        with self.db() as c:
            c.execute('INSERT OR REPLACE INTO credentials VALUES(?,?,?,?)',
                      (account,name,self.vault.encrypt(raw),time.time()))

    def secret(self, account, name):
        with self.db() as c:
            row = c.execute('SELECT value FROM credentials WHERE account=? AND name=?',(account,name)).fetchone()
        if not row:
            return ''
        tenant, key, value = json.loads(self.vault.decrypt(row['value']))
        if tenant != account or key != name:
            raise ValueError('Хранилище не прошло проверку.')
        return value

    def secrets_status(self, account):
        with self.db() as c:
            return [dict(r) | {'saved':True} for r in c.execute(
                'SELECT name,updated FROM credentials WHERE account=? ORDER BY name',(account,))]

    def pair(self, account):
        code = secrets.token_hex(6).upper()
        with self.db() as c:
            c.execute('DELETE FROM pairs WHERE expires<?',(time.time(),))
            c.execute('INSERT INTO pairs VALUES(?,?,?)',(hashlib.sha256(code.encode()).hexdigest(),account,time.time()+300))
        return code

    def claim(self, code, name):
        digest = hashlib.sha256(str(code).strip().upper().encode()).hexdigest()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM pairs WHERE code=? AND expires>?',(digest,time.time())).fetchone()
            if not row:
                raise ValueError('Код неверный или истёк. Создай новый код в аккаунте.')
            paid=c.execute('SELECT until FROM entitlements WHERE account=?',(row['account'],)).fetchone()
            limit=10 if row['account']=='main' else (5 if paid and paid[0]>time.time() else 1)
            active=c.execute('SELECT count(*) FROM devices WHERE account=? AND revoked=0',(row['account'],)).fetchone()[0]
            if active>=limit:raise ValueError('Достигнут лимит компьютеров. Сначала отключи прежний компьютер.')
            c.execute('DELETE FROM pairs WHERE code=?',(digest,))
            did, token = secrets.token_hex(16), secrets.token_urlsafe(40)
            c.execute('INSERT INTO devices VALUES(?,?,?,?,?,?,0)',
                      (did,row['account'],str(name)[:80],hashlib.sha256(token.encode()).hexdigest(),time.time(),time.time()))
        return {'id':did,'token':token,'account':row['account']}

    def device(self, token):
        with self.db() as c:
            row = c.execute('SELECT * FROM devices WHERE token_hash=? AND revoked=0',
                            (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
            if not row:
                return None
            c.execute('UPDATE devices SET seen=? WHERE id=?',(time.time(),row['id']))
            return dict(row)

    def devices(self, account):
        with self.db() as c:
            return [dict(r) for r in c.execute(
                'SELECT id,name,created,seen,revoked FROM devices WHERE account=? ORDER BY created DESC',(account,))]

    def revoke(self, account, did):
        with self.db() as c:
            c.execute('UPDATE devices SET revoked=1 WHERE account=? AND id=?',(account,did))

    def reserve(self, account, per_account=10, global_limit=40):
        day = time.strftime('%Y-%m-%d', time.gmtime())
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM requests WHERE day<?',(day,))
            row = c.execute('SELECT count FROM requests WHERE account=? AND day=?',(account,day)).fetchone()
            total = c.execute('SELECT COALESCE(SUM(count),0) FROM requests WHERE day=?',(day,)).fetchone()[0]
            if (row[0] if row else 0)>=per_account or total>=global_limit:
                raise ValueError('Бесплатная квота студии на сегодня закончилась. Попробуй завтра или используй локальную модель.')
            c.execute('INSERT INTO requests VALUES(?,?,1) ON CONFLICT(account,day) DO UPDATE SET count=count+1',(account,day))

    def quota(self, account, limit):
        day = time.strftime('%Y-%m-%d', time.gmtime())
        with self.db() as c:
            row=c.execute('SELECT count FROM requests WHERE account=? AND day=?',(account,day)).fetchone()
        return {'used':row[0] if row else 0,'limit':limit,'resets':'00:00 UTC'}

    def settle(self, order_id, provider_payment):
        """Only caller-verified provider responses enter here; idempotent crediting."""
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM orders WHERE id=?',(order_id,)).fetchone()
            if not row or provider_payment.get('id')!=row['provider_id']:
                raise ValueError('Платёж не найден.')
            amount = provider_payment.get('amount',{})
            if amount.get('value')!=row['amount'] or amount.get('currency')!=row['currency']:
                raise ValueError('Сумма платежа не совпадает.')
            if provider_payment.get('metadata',{}).get('order')!=order_id:
                raise ValueError('Заказ платежа не совпадает.')
            if provider_payment.get('status')!='succeeded' or not provider_payment.get('paid'):
                return False
            if row['status']=='paid':
                return True
            old = c.execute('SELECT until FROM entitlements WHERE account=?',(row['account'],)).fetchone()
            until = max(time.time(),old[0] if old else 0)+30*86400
            c.execute("UPDATE orders SET status='paid' WHERE id=?",(order_id,))
            c.execute('INSERT OR REPLACE INTO entitlements VALUES(?,?)',(row['account'],until))
        return True
