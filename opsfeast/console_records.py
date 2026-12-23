"""Console blocks 0.2.0: bounded previews, byte-range content and human replies.

This stores evidence and decisions; it never executes commands or wakes a model.
"""
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import uuid

VERSION = '0.2.0'
BLOCK_LIMIT = 32 * 1024 * 1024
SESSION_LIMIT = 64 * 1024 * 1024
BLOCKS_PER_PAGE = 2000
PREVIEW = 1024
KINDS = {'command', 'stdout', 'stderr', 'identity', 'analysis', 'authorization', 'error', 'status', 'form'}
FINISH = {'completed', 'failed', 'interrupted', 'cancelled'}

class RecordError(ValueError): pass

class ConsoleDeleteBusy(RecordError):
    def __init__(self, reason, created_at):
        super().__init__('activity_execution_in_progress')
        self.reason = reason
        self.created_at = created_at

def now(): return datetime.now(timezone.utc).isoformat(timespec='milliseconds')

def identifier(value):
    try:
        if not isinstance(value, str) or str(uuid.UUID(value)) != value: raise ValueError
    except (ValueError, AttributeError): raise RecordError('invalid_id') from None
    return value

def string(value, limit, empty=False):
    if not isinstance(value,str) or (not empty and not value.strip()) or '\x00' in value: raise RecordError('invalid_text')
    try:
        if len(value.encode())>limit: raise RecordError('text_too_large')
    except UnicodeError: raise RecordError('invalid_text') from None
    return value

def exact(body, keys):
    if not isinstance(body,dict) or set(body)!=set(keys.split()): raise RecordError('invalid_fields')

def targets(value, maximum=16):
    """Immutable, explicitly declared participants in a shared task river."""
    if not isinstance(value,list) or not 1<=len(value)<=maximum:raise RecordError('invalid_targets')
    result=[];seen=set()
    for item in value:
        exact(item,'profile host_id icon')
        profile=string(item['profile'],100);host=string(item['host_id'],100)
        if '/' in profile:raise RecordError('invalid_targets')
        icon=string(item['icon'],32)
        key=string(profile+' / '+host,200)
        if key in seen:raise RecordError('duplicate_target')
        seen.add(key);result.append({**item,'id':key})
    return result

def time_value(value):
    try:
        dt=datetime.fromisoformat(value)
        if dt.tzinfo is None: raise ValueError
        return dt
    except (ValueError,TypeError): raise RecordError('invalid_time') from None


def profile_sessions(records, profile, hosts):
    sessions = {}
    for host in hosts:
        cursor = None
        while True:
            page = records.list_sessions(profile + ' / ' + host, limit=100, before=cursor)
            sessions.update((item['session_id'], item) for item in page['sessions'])
            cursor = page['next_cursor']
            if cursor is None:
                break
    return sessions

def form_schema(value):
    exact(value,'fields choices expires_at')
    if value['expires_at'] is not None: time_value(value['expires_at'])
    fields=value['fields']; choices=value['choices']
    if not isinstance(fields,list) or len(fields)>10 or not isinstance(choices,list) or not 1<=len(choices)<=4: raise RecordError('invalid_form')
    names=set()
    for field in fields:
        exact(field,'name label type required options')
        name=string(field['name'],50)
        if not name.isascii() or not name.replace('_','').isalnum() or name in names or name in ('__proto__','constructor','prototype'): raise RecordError('invalid_form')
        names.add(name); string(field['label'],200)
        if not isinstance(field['type'],str) or field['type'] not in ('text','textarea','select','checkbox') or type(field['required']) is not bool: raise RecordError('invalid_form')
        opts=field['options']
        if not isinstance(opts,list) or len(opts)>20: raise RecordError('invalid_form')
        for option in opts: string(option,200)
        if (field['type']=='select' and (not opts or len(set(opts))!=len(opts))) or (field['type']!='select' and opts): raise RecordError('invalid_form')
    ids=set()
    for choice in choices:
        exact(choice,'id label')
        cid=string(choice['id'],50); string(choice['label'],100)
        if cid in ids: raise RecordError('invalid_form')
        ids.add(cid)
    return value

class Records:
    def __init__(self,root):
        root=Path(root)
        if root.is_symlink(): raise RecordError('invalid_storage')
        root.mkdir(parents=True,exist_ok=True,mode=0o700)
        # 0.1 data stays untouched; no compatibility reader or destructive migration.
        self.path=root/'console-blocks.sqlite3'
        if self.path.is_symlink(): raise RecordError('invalid_storage')
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS session(id TEXT PRIMARY KEY,metadata TEXT NOT NULL,seq INTEGER NOT NULL,bytes INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS block(session TEXT, id TEXT, position INTEGER, kind TEXT,title TEXT,status TEXT,revision INTEGER,content BLOB,lines INTEGER,form TEXT,response TEXT,created_at TEXT, PRIMARY KEY(session,id));
            CREATE INDEX IF NOT EXISTS block_position ON block(session, position);
            CREATE TABLE IF NOT EXISTS event(session TEXT,seq INTEGER,stored TEXT,PRIMARY KEY(session,seq));
            CREATE TABLE IF NOT EXISTS request(session TEXT,id TEXT,digest TEXT,result TEXT,PRIMARY KEY(session,id));
            CREATE TABLE IF NOT EXISTS session_target(session TEXT,target_id TEXT,PRIMARY KEY(session,target_id));
            CREATE INDEX IF NOT EXISTS session_target_host ON session_target(target_id,session);
            CREATE TABLE IF NOT EXISTS block_target(session TEXT,block TEXT,target_id TEXT,PRIMARY KEY(session,block));
            CREATE TABLE IF NOT EXISTS block_recipe_trace(session TEXT,block TEXT,trace TEXT,PRIMARY KEY(session,block));
            CREATE TABLE IF NOT EXISTS external_request(
                session TEXT, position INTEGER, details TEXT, PRIMARY KEY(session,position));
            CREATE TABLE IF NOT EXISTS session_worker(session TEXT,pid INTEGER,PRIMARY KEY(session,pid));
            CREATE TABLE IF NOT EXISTS deleted_session(id TEXT PRIMARY KEY);
            ''')
        os.chmod(self.path,0o600)
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=10)
        db.row_factory=sqlite3.Row
        try:
            with db: yield db
        finally: db.close()
    def _session(self,db,sid):
        identifier(sid)
        row=db.execute('SELECT * FROM session WHERE id=?',(sid,)).fetchone()
        if not row: raise RecordError('unknown_session')
        return row
    def _block(self,db,sid,bid):
        identifier(bid)
        row=db.execute('SELECT kind,status,revision,form,length(content) AS size FROM block WHERE session=? AND id=?',(sid,bid)).fetchone()
        if not row: raise RecordError('unknown_block')
        return row
    def _summary(self,db,sid,bid):
        # Never load whole content while building a river snapshot/SSE event.
        row=db.execute('SELECT id,position,kind,title,status,revision,length(content) AS size,lines,form,response,created_at,substr(content,1,?) AS head,substr(content,max(?,length(content)-?+1),?) AS tail FROM block WHERE session=? AND id=?',(PREVIEW,PREVIEW+1,PREVIEW,PREVIEW,sid,bid)).fetchone()
        if not row: raise RecordError('unknown_block')
        result={key:row[key] for key in ('id','position','kind','title','status','revision','size','lines','created_at')}
        result.update(head=bytes(row['head'] or b'').decode(errors='ignore'),tail=bytes(row['tail'] or b'').decode(errors='ignore') if row['size']>PREVIEW else '',form=json.loads(row['form']) if row['form'] else None,response=json.loads(row['response']) if row['response'] else None)
        source=db.execute('SELECT target_id FROM block_target WHERE session=? AND block=?',(sid,bid)).fetchone()
        if source:result['target_id']=source['target_id']
        trace=db.execute('SELECT trace FROM block_recipe_trace WHERE session=? AND block=?',(sid,bid)).fetchone()
        if trace:result['recipe_trace']=json.loads(trace['trace'])
        if row['kind'] == 'authorization':
            request = db.execute('SELECT details FROM external_request WHERE session=? AND position=?',
                                 (sid, row['position'])).fetchone()
            if request:
                result['external_request'] = json.loads(request['details'])
        if result['form'] and result['form']['expires_at']:
            result['expired']=time_value(result['form']['expires_at'])<=datetime.now(timezone.utc)
        return result
    def external_revision(self, sid, binding, *, db=None):
        """Check a previously approved external task without exposing its blocks."""
        if db is None:
            with self.db() as connection:
                connection.execute('BEGIN')
                return self.external_revision(sid, binding, db=connection)
        row = self._session(db, sid)
        metadata = json.loads(row['metadata'])
        if metadata.get('external_task') != binding:
            raise RecordError('external_task_mismatch')
        for worker in db.execute('SELECT pid FROM session_worker WHERE session=?', (sid,)):
            try:
                os.kill(worker['pid'], 0)
            except ProcessLookupError:
                continue
            except PermissionError:
                pass
            raise RecordError('external_task_busy')
        return row['seq']

    def create(self,body,*,recipe_execution=False,worker_pid=None,external_task=None,expected_seq=None):
        shared=isinstance(body,dict) and 'targets' in body
        exact(body,'session_id title host_id work_id'+(' targets' if shared else ''))
        if shared:body={**body,'targets':targets(body['targets'], 10000 if recipe_execution else 16)}
        sid=identifier(body['session_id']);string(body['title'],500);string(body['host_id'],200)
        if body['work_id'] is not None:identifier(body['work_id'])
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM deleted_session WHERE id=?',(sid,)).fetchone():
                raise RecordError('unknown_session')
            prior=db.execute('SELECT metadata FROM session WHERE id=?',(sid,)).fetchone()
            if external_task is not None:
                # Server-only metadata. Never accept this marker in a public create body.
                if shared or worker_pid is None or body['work_id'] is not None:
                    raise RecordError('invalid_external_task')
                if expected_seq is None:
                    if prior:
                        raise RecordError('session_conflict')
                elif self.external_revision(sid, external_task, db=db) != expected_seq:
                    raise RecordError('external_task_changed')
                body = {**body, 'external_task': external_task}
            if prior:
                metadata=json.loads(prior[0])
                if ('targets' in metadata)!=shared or any(metadata.get(k)!=v for k,v in body.items()): raise RecordError('session_conflict')
            else:db.execute('INSERT INTO session VALUES(?,?,0,0)',(sid,json.dumps({**body,'created_at':now(),'evidence_source':'agent_reported'})))
            if shared:
                db.executemany('INSERT OR IGNORE INTO session_target VALUES(?,?)',[(sid,t['id']) for t in body['targets']])
            if worker_pid is not None:
                db.execute('INSERT OR IGNORE INTO session_worker VALUES(?,?)', (sid, worker_pid))
        if external_task is not None:
            return {'session_id': sid}
        return self.snapshot(sid)

    def register_worker(self, sid, body):
        exact(body, 'pid')
        pid = body['pid']
        if type(pid) is not int or not 0 < pid < 2**31:
            raise RecordError('invalid_worker_pid')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            self._session(db, sid)
            db.execute('INSERT OR IGNORE INTO session_worker VALUES(?,?)', (sid, pid))
        return {'registered': True}

    def release_worker(self, sid, pid):
        with self.db() as db:
            db.execute('DELETE FROM session_worker WHERE session=? AND pid=?', (sid, pid))

    def validate_activity_deletion(self, db, sid, profile, hosts, *, execution=False):
        row = db.execute('SELECT metadata FROM session WHERE id=?', (identifier(sid),)).fetchone()
        if not row:
            return False
        metadata = json.loads(row['metadata'])
        prefix = profile + ' / '
        main = metadata['host_id']
        participants = metadata.get('targets', [])
        indexed = {row[0] for row in db.execute('SELECT target_id FROM session_target WHERE session=?', (sid,))}
        primary_in_profile = (main.startswith(prefix) and (execution or main.removeprefix(prefix) in hosts)
                              or execution and main == f'Controller ({profile})')
        shared_in_profile = (participants and (' / ' not in main or main in indexed)
                             and (execution or any(target['host_id'] in hosts for target in participants)))
        if (any(target['profile'] != profile or target['id'] != prefix + target['host_id']
                for target in participants)
                or indexed != {target['id'] for target in participants}
                or not (shared_in_profile if participants else primary_in_profile)):
            raise RecordError('activity_outside_profile')
        workers = list(db.execute('SELECT pid FROM session_worker WHERE session=?', (sid,)))
        for (pid,) in workers:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                continue
            except PermissionError:
                pass
            raise ConsoleDeleteBusy('console_worker_active', metadata['created_at'])
        for activity in [metadata.get('activity'), *metadata.get('target_activities', {}).values()]:
            if activity and activity['state'] == 'thinking' and time_value(activity['expires_at']) > datetime.now(timezone.utc):
                raise ConsoleDeleteBusy('console_activity_active', metadata['created_at'])
        for status, form in db.execute("SELECT status,form FROM block WHERE session=? AND status IN ('waiting','streaming')", (sid,)):
            if status == 'streaming' and (execution or workers):
                continue
            expires = json.loads(form).get('expires_at') if form else None
            if not expires or time_value(expires) > datetime.now(timezone.utc):
                reason = 'console_form_waiting' if status == 'waiting' else 'console_output_open'
                raise ConsoleDeleteBusy(reason, metadata['created_at'])
        return True

    def delete_activity_sessions(self, db, identifiers):
        for sid in identifiers:
            for table in ('external_request', 'block_recipe_trace', 'block_target', 'session_target', 'request', 'event', 'block', 'session_worker'):
                db.execute(f'DELETE FROM {table} WHERE session=?', (sid,))
            db.execute('DELETE FROM session WHERE id=?', (sid,))
            db.execute('INSERT INTO deleted_session VALUES(?)', (sid,))
    def cursor(self, sid, block_id=None):
        with self.db() as db:
            db.execute('BEGIN')
            seq = self._session(db, sid)['seq']
            if block_id is not None:
                self._block(db, sid, block_id)
            return seq

    def _external_request(self, db, metadata, position=None):
        binding = metadata.get('external_task')
        if not binding:
            return None
        sid = metadata['session_id']
        end = position if position is not None else 2**63 - 1
        record = db.execute('SELECT details FROM external_request WHERE session=? AND position<=? '
                            'ORDER BY position DESC LIMIT 1', (sid, end)).fetchone()
        if record:
            return json.loads(record['details'])
        # Previously recorded plans contain a purpose but no trusted peer address.
        # Read only one bounded authorization, never a command or output block.
        agent, _, project = binding['client'].partition(' / ')
        details = dict(agent=agent.strip(), project=project.strip() or None, source_ip=None, purpose=None)
        previous = db.execute("SELECT substr(content,1,65536) FROM block WHERE session=? AND position<=? "
                              "AND kind='authorization' AND title LIKE '%外部 Agent 計畫（尚未執行）' "
                              "ORDER BY position DESC LIMIT 1", (sid, end)).fetchone()
        if previous:
            try:
                plan = json.loads(previous[0])
                if (isinstance(plan, dict) and plan.get('session_id') == sid
                        and plan.get('client') == binding['client']):
                    details['purpose'] = string(plan.get('purpose'), 400)
            except (ValueError, RecordError, RecursionError):
                pass
        return details

    def snapshot(self, sid, page=None, block_id=None):
        with self.db() as db:
            db.execute('BEGIN')
            row = self._session(db, sid)
            session = {**json.loads(row['metadata']), 'bytes': row['bytes']}
            if block_id is not None:
                block = self._summary(db, sid, identifier(block_id))
                if 'external_task' in session:
                    session['external_request'] = self._external_request(db, session, block['position'])
                return {'protocol_version': VERSION, 'session': session, 'seq': row['seq'], 'blocks': [block]}
            if 'external_task' in session:
                session['external_request'] = self._external_request(db, session)
            total = db.execute('SELECT coalesce(max(position),0) FROM block WHERE session=?', (sid,)).fetchone()[0]
            pages = max(1, (total + BLOCKS_PER_PAGE - 1) // BLOCKS_PER_PAGE)
            page = pages if page is None else page
            if type(page) is not int or not 1 <= page <= pages:
                raise RecordError('unknown_page')
            first = (page - 1) * BLOCKS_PER_PAGE + 1
            ids = db.execute('SELECT id FROM block WHERE session=? AND position BETWEEN ? AND ? ORDER BY position',
                             (sid, first, first + BLOCKS_PER_PAGE - 1))
            return {'protocol_version': VERSION, 'session': session, 'seq': row['seq'],
                    'blocks': [self._summary(db, sid, block[0]) for block in ids],
                    'pagination': {'page': page, 'page_size': BLOCKS_PER_PAGE,
                                   'total_pages': pages, 'total_blocks': total}}
    def recipe_trace_snapshot(self, sid, *, target_id=None, reference=None):
        with self.db() as db:
            db.execute('BEGIN')
            seq = self._session(db, sid)['seq']
            ids = db.execute(
                'SELECT b.id FROM block AS b JOIN block_recipe_trace AS trace ON b.session=trace.session AND b.id=trace.block '
                'JOIN block_target AS target ON b.session=target.session AND b.id=target.block '
                "WHERE b.session=? AND (? IS NULL OR target.target_id=?) AND (? IS NULL OR json_extract(trace.trace,'$.reference')=?) "
                'ORDER BY b.position', (sid, target_id, target_id, reference, reference))
            return {'seq': seq, 'blocks': [self._summary(db, sid, row[0]) for row in ids]}
    def list_sessions(self,host_id,*,limit=25,before=None):
        """Bounded, exact-target history; only external approval metadata is projected.

        host_id is the worker's recorded target (``PROFILE / HOST``). Status
        counts describe stored blocks, not worker liveness or remote outcomes.
        """
        string(host_id,200)
        if type(limit) is not int or not 1<=limit<=100:raise RecordError('invalid_limit')
        with self.db() as db:
            db.execute('BEGIN')
            where="(json_extract(metadata,'$.host_id')=? OR EXISTS (SELECT 1 FROM session_target t WHERE t.session=session.id AND t.target_id=?))";args=[host_id,host_id]
            if before is not None:
                cursor=self._session(db,before)
                metadata=json.loads(cursor['metadata'])
                if metadata['host_id']!=host_id and not db.execute('SELECT 1 FROM session_target WHERE session=? AND target_id=?',(before,host_id)).fetchone():raise RecordError('invalid_cursor')
                where+=" AND (json_extract(metadata,'$.created_at'),id)<(?,?)"
                args.extend([metadata['created_at'],before])
            rows=db.execute("SELECT * FROM session WHERE "+where+" ORDER BY json_extract(metadata,'$.created_at') DESC,id DESC LIMIT ?",[*args,limit+1]).fetchall()
            items=[]
            for row in rows[:limit]:
                counts=dict(db.execute('SELECT status,count(*) FROM block WHERE session=? GROUP BY status',(row['id'],)).fetchall())
                event=db.execute('SELECT stored FROM event WHERE session=? AND seq=?',(row['id'],row['seq'])).fetchone()
                metadata=json.loads(row['metadata'])
                if 'external_task' in metadata:
                    metadata['purpose'] = self._external_request(db, metadata)['purpose']
                items.append({**metadata,'bytes':row['bytes'],'seq':row['seq'],
                              'block_count':sum(counts.values()),'block_states':counts,
                              'updated_at':json.loads(event['stored'])['received_at'] if event else metadata['created_at'],
                              'reader_url':'/console/'+row['id']})
            return {'protocol_version':VERSION,'host_id':host_id,'sessions':items,
                    'next_cursor':items[-1]['session_id'] if len(rows)>limit else None}
    def events(self,sid,after):
        with self.db() as db:
            row=self._session(db,sid)
            if type(after) is not int or not 0<=after<=row['seq']:raise RecordError('invalid_cursor')
            # Page all event types first; advance only over returned rows to avoid skipping responses.
            rows=db.execute('SELECT stored FROM event WHERE session=? AND seq>? ORDER BY seq LIMIT 100',(sid,after)).fetchall()
            return [json.loads(r[0]) for r in rows]
    def _emit(self,db,sid,kind,bid,extra=None):
        seq=self._session(db,sid)['seq']+1
        activity=json.loads(self._session(db,sid)['metadata']).get('activity')
        event={'seq':seq,'session_id':sid,'type':kind,'received_at':now(),'activity':activity,**(extra or {})}
        metadata=json.loads(self._session(db,sid)['metadata'])
        if 'target_activities' in metadata:event['target_activities']=metadata['target_activities']
        if bid is not None:event['block']=self._summary(db,sid,bid)
        db.execute('UPDATE session SET seq=? WHERE id=?',(seq,sid))
        db.execute('INSERT INTO event VALUES(?,?,?)',(sid,seq,json.dumps(event,ensure_ascii=False)))
        return {'accepted':True,'seq':seq,**({'block':event['block']} if bid is not None else {'activity':activity}),**({'target_activities':metadata['target_activities']} if 'target_activities' in metadata else {})}
    def _target(self,db,sid,target_id):
        if target_id is not None:
            string(target_id,200)
            if not db.execute('SELECT 1 FROM session_target WHERE session=? AND target_id=?',(sid,target_id)).fetchone():raise RecordError('unknown_target')
    def _set_activity(self,db,sid,state,lease_seconds,target_id=None):
        metadata=json.loads(self._session(db,sid)['metadata']);timestamp=now()
        value={'state':state,'updated_at':timestamp,
                              'expires_at':(time_value(timestamp)+timedelta(seconds=lease_seconds)).isoformat(timespec='milliseconds') if state=='thinking' else None}
        if target_id is None:metadata['activity']=value
        else:metadata.setdefault('target_activities',{})[target_id]=value
        db.execute('UPDATE session SET metadata=? WHERE id=?',(json.dumps(metadata),sid))
    def activity(self,sid,body):
        """Report a bounded agent activity lease; never execute or wake a model."""
        scoped=isinstance(body,dict) and 'target_id' in body
        exact(body,'event_id state lease_seconds'+(' target_id' if scoped else ''))
        if not isinstance(body['state'],str) or body['state'] not in ('thinking','idle'):raise RecordError('invalid_activity')
        seconds=body['lease_seconds']
        if type(seconds) is not int:raise RecordError('invalid_activity')
        if body['state']=='thinking' and not 1<=seconds<=300:raise RecordError('invalid_activity')
        if body['state']=='idle' and seconds!=0:raise RecordError('invalid_activity')
        def apply(db):
            self._target(db,sid,body.get('target_id'))
            self._set_activity(db,sid,body['state'],seconds,body.get('target_id'))
            return self._emit(db,sid,'activity.updated',None)
        return self._action(sid,body['event_id'],'activity',body,apply)
    def _action(self,sid,request_id,action,body,callback,actor='writer'):
        identifier(request_id)
        try:digest=hashlib.sha256(json.dumps([action,body,actor],sort_keys=True,allow_nan=False).encode()).hexdigest()
        except (TypeError,ValueError,UnicodeError):raise RecordError('invalid_json') from None
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');self._session(db,sid)
            prior=db.execute('SELECT digest,result FROM request WHERE session=? AND id=?',(sid,request_id)).fetchone()
            if prior:
                if prior['digest']!=digest:raise RecordError('event_conflict')
                return json.loads(prior['result'])
            if self._session(db,sid)['seq']>=100000:raise RecordError('session_event_limit')
            result=callback(db)
            db.execute('INSERT INTO request VALUES(?,?,?,?)',(sid,request_id,digest,json.dumps(result)))
            return result
    def add_block(self,sid,body,*,recipe_trace=None,external_request=None):
        scoped=isinstance(body,dict) and 'target_id' in body
        exact(body,'event_id block_id kind title text form'+(' target_id' if scoped else ''))
        bid=identifier(body['block_id']);kind=body['kind'];string(body['title'],500);string(body['text'],32768,True)
        if not isinstance(kind,str) or kind not in KINDS:raise RecordError('invalid_kind')
        form=body['form']
        if kind=='form':form_schema(form)
        elif form is not None:raise RecordError('unexpected_form')
        raw=body['text'].encode()
        if recipe_trace is not None:
            exact(recipe_trace,'id reference')
            identifier(recipe_trace['id']);string(recipe_trace['reference'],400)
            if not scoped or kind not in ('command','stdout','stderr','status'):
                raise RecordError('invalid_recipe_trace')
        if external_request is not None:
            exact(external_request, 'grant_id agent project source_ip purpose')
            identifier(external_request['grant_id'])
            string(external_request['purpose'], 400)
            string(external_request['agent'], 80)
            if kind != 'authorization':
                raise RecordError('invalid_external_request')
        def apply(db):
            self._target(db,sid,body.get('target_id'))
            if db.execute('SELECT 1 FROM block WHERE session=? AND id=?',(sid,bid)).fetchone():raise RecordError('block_exists')
            position=db.execute('SELECT coalesce(max(position),0)+1 FROM block WHERE session=?',(sid,)).fetchone()[0]
            if self._session(db,sid)['bytes']+len(raw)>SESSION_LIMIT:raise RecordError('session_limit_reached')
            if kind in ('command','analysis','status','authorization','error','form'):
                activity=json.loads(self._session(db,sid)['metadata']).get('activity')
                if body.get('target_id') is not None:self._set_activity(db,sid,'idle',0,body['target_id'])
                elif activity and activity['state']=='thinking':self._set_activity(db,sid,'idle',0)
            db.execute('INSERT INTO block VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(sid,bid,position,kind,body['title'],'waiting' if form else 'streaming',1,raw,raw.count(b'\n'),json.dumps(form) if form else None,None,now()))
            if external_request is not None:
                if 'external_task' not in json.loads(self._session(db,sid)['metadata']):
                    raise RecordError('invalid_external_request')
                db.execute('INSERT INTO external_request VALUES(?,?,?)', (sid, position, json.dumps(external_request)))
            if body.get('target_id') is not None:db.execute('INSERT INTO block_target VALUES(?,?,?)',(sid,bid,body['target_id']))
            if recipe_trace is not None:
                db.execute('INSERT INTO block_recipe_trace VALUES(?,?,?)',(sid,bid,json.dumps(recipe_trace)))
            db.execute('UPDATE session SET bytes=bytes+? WHERE id=?',(len(raw),sid))
            return self._emit(db,sid,'block.created',bid)
        fingerprint = {**body, 'recipe_trace': recipe_trace} if recipe_trace is not None else body
        if external_request is not None:
            fingerprint = {**fingerprint, 'external_request': external_request}
        return self._action(sid,body['event_id'],'create_block',fingerprint,apply)
    def append(self,sid,bid,body):
        exact(body,'event_id offset text');string(body['text'],32768,True)
        if not body['text']:raise RecordError('invalid_text')
        if type(body['offset']) is not int or body['offset']<0:raise RecordError('invalid_offset')
        raw=body['text'].encode()
        def apply(db):
            row=self._block(db,sid,bid)
            if row['status']!='streaming':raise RecordError('block_not_streaming')
            if body['offset']!=row['size']:raise RecordError('offset_conflict')
            if row['size']+len(raw)>BLOCK_LIMIT:raise RecordError('block_limit_reached')
            if self._session(db,sid)['bytes']+len(raw)>SESSION_LIMIT:raise RecordError('session_limit_reached')
            db.execute('UPDATE block SET content=CAST(content || ? AS BLOB),lines=lines+?,revision=revision+1 WHERE session=? AND id=?',(raw,raw.count(b'\n'),sid,bid))
            db.execute('UPDATE session SET bytes=bytes+? WHERE id=?',(len(raw),sid))
            return self._emit(db,sid,'block.updated',bid,{'offset':body['offset'],'added_bytes':len(raw)})
        return self._action(sid,body['event_id'],'append:'+bid,body,apply)
    def finish(self,sid,bid,body):
        exact(body,'event_id status')
        if not isinstance(body['status'],str) or body['status'] not in FINISH:raise RecordError('invalid_status')
        def apply(db):
            row=self._block(db,sid,bid)
            if row['kind']=='form' and body['status']!='cancelled':raise RecordError('form_requires_response')
            if row['status'] not in ('streaming','waiting'):raise RecordError('block_already_finished')
            db.execute('UPDATE block SET status=?,revision=revision+1 WHERE session=? AND id=?',(body['status'],sid,bid))
            return self._emit(db,sid,'block.finished',bid)
        return self._action(sid,body['event_id'],'finish:'+bid,body,apply)
    def interrupt_recipe_trace(self, sid):
        """Close only unfinished command evidence when its parent plate ends."""
        with self.db() as db:
            blocks = [row[0] for row in db.execute(
                'SELECT block.id FROM block JOIN block_recipe_trace AS trace '
                'ON block.session=trace.session AND block.id=trace.block '
                "WHERE block.session=? AND block.status='streaming'", (identifier(sid),))]
        for block in blocks:
            self.finish(sid, block, {'event_id': str(uuid.uuid4()), 'status': 'interrupted'})
    def content(self,sid,bid,offset=0,limit=16384):
        if type(offset) is not int or offset<0 or type(limit) is not int or not 256<=limit<=32768:raise RecordError('invalid_range')
        with self.db() as db:
            db.execute('BEGIN');self._session(db,sid)
            row=db.execute('SELECT length(content) size,revision,status,substr(content,?,?) chunk FROM block WHERE session=? AND id=?',(offset+1,limit,sid,identifier(bid))).fetchone()
            if not row:raise RecordError('unknown_block')
            if offset>row['size']:raise RecordError('invalid_range')
            raw=bytes(row['chunk'] or b'')
            if raw and raw[0]&0xc0==0x80:raise RecordError('invalid_utf8_offset')
            text=raw.decode(errors='ignore');next_offset=offset+len(text.encode())
            return {'text':text,'offset':offset,'next_offset':next_offset,'total_bytes':row['size'],'revision':row['revision'],'status':row['status']}
    def respond(self,sid,bid,body,actor,*,authority='administrator_cookie'):
        if authority not in ('administrator_cookie','agent_capability'):raise RecordError('invalid_authority')
        exact(body,'event_id revision choice values');string(actor,100)
        if type(body['revision']) is not int or not isinstance(body['values'],dict):raise RecordError('invalid_response')
        def apply(db):
            row=self._block(db,sid,bid)
            if row['kind']!='form' or row['status']!='waiting':raise RecordError('form_not_waiting')
            if body['revision']!=row['revision']:raise RecordError('stale_form')
            form=json.loads(row['form'])
            if form['expires_at'] and time_value(form['expires_at'])<=datetime.now(timezone.utc):raise RecordError('form_expired')
            if body['choice'] not in [c['id'] for c in form['choices']]:raise RecordError('invalid_choice')
            values=body['values']
            if set(values)!=set(f['name'] for f in form['fields']):raise RecordError('invalid_response_fields')
            for field in form['fields']:
                v=values[field['name']]
                if field['type']=='checkbox':
                    if type(v) is not bool or (field['required'] and not v):raise RecordError('invalid_field_value')
                else:
                    string(v,2000,not field['required'])
                    if field['type']=='select' and v not in field['options']:raise RecordError('invalid_field_value')
            response={'response_id':body['event_id'],'choice':body['choice'],'values':values,'actor':actor,'authority':authority,'received_at':now(),'request_revision':body['revision']}
            db.execute('UPDATE block SET response=?,status=?,revision=revision+1 WHERE session=? AND id=?',(json.dumps(response),'answered',sid,bid))
            return self._emit(db,sid,'response.created',bid,{'response':response})
        return self._action(sid,body['event_id'],'respond:'+bid,body,apply,actor=('human:' if authority=='administrator_cookie' else 'agent:')+actor)
