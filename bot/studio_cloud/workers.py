"""Account-scoped, leased commands for explicitly paired computers. No arbitrary shell."""
import json,secrets,time
OPS={'join','leave','stop','task','approve','approve-action','design-preview'}
ROLES={'команда','сценарист','монтажер','упаковщик','все'}
def init(store):
    with store.db() as c:c.executescript('''
    CREATE TABLE IF NOT EXISTS run_approvals(account TEXT,id TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS worker_presence(device TEXT PRIMARY KEY,account TEXT,state TEXT,updated REAL);
    CREATE TABLE IF NOT EXISTS worker_commands(id TEXT PRIMARY KEY,account TEXT,device TEXT,payload TEXT,status TEXT,result TEXT,created REAL,leased REAL);
    ''')
def overview(store,account):
    with store.db() as c:
        rows=c.execute('SELECT p.*,d.name FROM worker_presence p JOIN devices d ON p.device=d.id WHERE p.account=? AND d.revoked=0',(account,)).fetchall()
    return [{'id':r['device'],'name':r['name'],'online':time.time()-r['updated']<25,'state':json.loads(r['state'])} for r in rows]
def enqueue(store,account,body):
    op=body.get('op');role=body.get('role','все')
    if op not in OPS or role not in ROLES:raise ValueError('Неизвестное действие агента.')
    online=[w for w in overview(store,account) if w['online'] and (not body.get('device') or w['id']==body['device'])]
    if not online:raise ValueError('Компьютер-исполнитель сейчас не на связи. Открой приложение на ПК.')
    payload={'op':op,'role':role}
    if op=='task':
        stage=body.get('stage');project=str(body.get('project',''))
        if stage not in ('script','packaging','shorts','distribution','chat') or project not in store.read(account,'projects')['value']:
            raise ValueError('Проект или этап не найден в аккаунте.')
        payload.update(stage=stage,project=project)
    if op=='design-preview':
        project=str(body.get('project',''))
        if project not in store.read(account,'projects')['value']:raise ValueError('Проект не найден в аккаунте.')
        payload.update(project=project,design=body.get('design',{}),text=str(body.get('text',''))[:120])
    if op=='approve-action':
        aid=str(body.get('approval',''))
        if not any(a.get('id')==aid and a.get('status')=='pending' for w in online for a in w['state'].get('approvals',[])):raise ValueError('Запрос на подтверждение не найден.')
        payload.update(approval=aid,approve=body.get('approve') is True)
    if op=='approve':
        job=str(body.get('job',''))
        jobs=[j for w in online for j in w['state'].get('jobs',[]) if j.get('id')==job]
        if not jobs:raise ValueError('Задача не найдена у подключённого исполнителя.')
        payload['job']=job
    rid=secrets.token_hex(16)
    with store.db() as c:
        c.execute("UPDATE worker_commands SET status='expired' WHERE status IN ('queued','leased') AND created<?",(time.time()-120,))
        if c.execute("SELECT count(*) FROM worker_commands WHERE account=? AND status IN ('queued','leased')",(account,)).fetchone()[0]>=8:
            raise ValueError('Дождись выполнения предыдущих команд.')
        c.execute('INSERT INTO worker_commands VALUES(?,?,?,?,?,?,?,?)',(rid,account,online[0]['id'],json.dumps(payload),'queued','{}',time.time(),0))
    return {'id':rid,'status':'queued'}
def poll(store,account,device,body):
    state=body.get('state',{})
    if not isinstance(state,dict) or len(json.dumps(state,ensure_ascii=False).encode())>250000:raise ValueError('Слишком большой статус исполнителя.')
    # Only known display fields, never credentials, filesystem paths or executable instructions.
    safe={'voices':[{k:a.get(k,'') for k in ('role','state','error')} for a in state.get('voices',[])[:4] if isinstance(a,dict)],
          'jobs':[{k:j.get(k,'') for k in ('id','project','stage','status','output','created','approved','output_truncated')} for j in state.get('jobs',[])[:20] if isinstance(j,dict)]}
    safe['approvals']=[{k:a.get(k,'') for k in ('id','kind','title','payload','status')} for a in state.get('approvals',[])[:20] if isinstance(a,dict)]
    with store.db() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('INSERT OR REPLACE INTO worker_presence VALUES(?,?,?,?)',(device,account,json.dumps(safe),time.time()))
        command=c.execute("SELECT * FROM worker_commands WHERE account=? AND device=? AND created>? AND (status='queued' OR (status='leased' AND leased<?)) ORDER BY created LIMIT 1",(account,device,time.time()-120,time.time()-60)).fetchone()
        if command:
            c.execute("UPDATE worker_commands SET status='leased',leased=? WHERE id=?",(time.time(),command['id']))
    return {'command':{'id':command['id'],'payload':json.loads(command['payload'])} if command else None}
def ack(store,account,device,body):
    result=body.get('result',{});status='failed' if body.get('error') else 'done'
    if not isinstance(result,dict):raise ValueError('Неверный результат команды.')
    clean={'job':str(result.get('job',''))[:64],'error':str(body.get('error',''))[:350]}
    with store.db() as c:c.execute("UPDATE worker_commands SET status=?,result=? WHERE id=? AND account=? AND device=? AND status='leased'",(status,json.dumps(clean),str(body.get('id','')),account,device))
    return {'ok':True}
def commands(store,account):
    with store.db() as c:
        c.execute("UPDATE worker_commands SET status='expired' WHERE status IN ('queued','leased') AND created<?",(time.time()-120,))
        rows=c.execute('SELECT id,payload,status,result,created FROM worker_commands WHERE account=? ORDER BY created DESC LIMIT 30',(account,)).fetchall()
    return [dict(r)|{'payload':json.loads(r['payload']),'result':json.loads(r['result'])} for r in rows]
