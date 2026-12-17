"""One human-reviewed ordered plan per volatile loopback capability."""
import asyncio
import hashlib
import json
import os
import queue
import secrets
import threading
import time
import uuid
from contextlib import asynccontextmanager
from urllib.parse import urlencode

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from opsfeast import Instance
from opsfeast.console_agent import Publisher, Worker
from .security import AgentCapability

BASE = '/api/v1/agent/consoles'
PENDING, LEASE, RETAIN = 300, 900, 300
FINAL = {'closed', 'failed', 'denied', 'revoked', 'expired'}


def validate(body):
    def line(value, limit):
        return (isinstance(value, str) and value.strip() and value.isprintable()
                and len(value.encode()) <= limit)

    if (set(body) != {'client', 'purpose', 'host', 'account', 'commands'}
            or not line(body['client'], 80) or not line(body['purpose'], 400)
            or not line(body['host'], 100) or body['account'] not in ('login', 'root')
            or not isinstance(body['commands'], list) or not 1 <= len(body['commands']) <= 20
            or not all(line(cmd, 4096) for cmd in body['commands'])):
        raise HTTPException(422, 'invalid_console_plan')


class RecordTransport:
    """Only Worker uses this adapter. No owner or writer token changes hands."""
    def __init__(self, records, broker):
        self.records, self.broker = records, broker

    def post(self, path, body):
        if not path:
            return self.records.create(body, worker_pid=os.getpid())
        sid, kind, *tail = path.strip('/').split('/')
        if kind == 'secret-requests':
            if not tail:
                return self.broker.create(sid, body)
            method = {'take': self.broker.take, 'cancel': self.broker.cancel}[tail[1]]
            return method(sid, tail[0], body)
        if kind == 'activity':
            return self.records.activity(sid, body)
        if kind != 'blocks':
            raise ValueError('unsupported_record')
        if not tail:
            return self.records.add_block(sid, body)
        method = {'finish': self.records.finish, 'append': self.records.append}[tail[1]]
        return method(sid, tail[0], body)


class Grant:
    def __init__(self, product, transport, plan, token):
        self.id = str(uuid.uuid4())
        self.product, self.transport, self.plan = product, transport, plan
        self.capability = AgentCapability(token)
        self.lock = threading.RLock()
        self.jobs = queue.Queue()
        self.state = 'pending'
        self.deadline = time.monotonic() + PENDING
        self.thread = self.publisher = self.cleanup = self.user = None
        self.results = []
        self.read_until = self.deadline

    def target(self, name=None):
        profile = Instance.open(self.product).profile(name)
        return profile, profile.sessions.console_target(self.plan['host'])

    def review(self):
        try:
            profile, target = self.target()
        except Exception:
            raise HTTPException(409, 'target_unavailable') from None
        digest = hashlib.sha256(json.dumps([self.id, self.plan, profile.name, target],
                                           sort_keys=True).encode()).hexdigest()
        return {'profile': profile.name, 'hostname': target['hostname'],
                'login': target['username'], 'hops': target['hops'], 'revision': digest}, target

    def approve(self, revision):
        review, target = self.review()
        if review['revision'] != revision:
            raise HTTPException(409, 'review_target_again')
        self.reviewed, self.target_info = review, target
        self.deadline = self.read_until = time.monotonic() + LEASE
        host = review['profile'] + ' / ' + self.plan['host']
        try:
            self.publisher = Publisher(self.transport, title='External Agent · ' + self.plan['client'],
                                       host_id=host)
            self.publisher.block('authorization', json.dumps({
                'grant': self.id, 'profile': review['profile'], 'login': review['login'],
                'lease_seconds': LEASE, **self.plan}, ensure_ascii=False),
                title='管理員核准的外部 Agent 計畫（尚未執行）', complete=True)
            self.state = 'approved'
            self.thread = threading.Thread(target=self.serve, daemon=True)
            self.thread.start()
        except Exception:
            self.stop('failed')
            self.release()
            raise HTTPException(503, 'river_unavailable') from None

    def release(self):
        if self.publisher:
            self.transport.records.release_worker(self.publisher.sid, os.getpid())

    def stop(self, state):
        with self.lock:
            if self.state not in FINAL:
                self.state = state
                self.deadline = time.monotonic() + RETAIN
                self.read_until = min(self.read_until, self.deadline)
                self.jobs.put(None)

    def expire(self):
        if self.state not in FINAL and time.monotonic() >= self.deadline:
            self.stop('expired')

    def status(self):
        self.expire()
        result = {'id': self.id, 'state': self.state, 'results': list(self.results),
                  'effective_user': self.user, 'cleanup': self.cleanup,
                  'seconds_left': max(0, int(self.read_until - time.monotonic()))}
        if self.publisher:
            result['reader_url'] = '/console/' + self.publisher.sid + '?' + urlencode(
                {'profile': self.reviewed['profile'], 'host_id': self.plan['host']})
        return result

    def dispatch(self, body):
        self.expire()
        if body == {'op': 'close'}:
            self.stop('closed')
        elif body == {'op': 'connect'} and self.state == 'approved':
            self.state = 'connecting'
            self.jobs.put('connect')
        elif (self.state == 'ready' and type(body.get('index')) is int
              and body == {'op': 'run', 'index': len(self.results)}
              and len(self.results) < len(self.plan['commands'])):
            self.state = 'running'
            self.jobs.put('run')
        else:
            raise HTTPException(409, 'invalid_state_or_index')
        return self.status()

    def cancelled(self):
        with self.lock:
            self.expire()
            return self.state in FINAL

    def control(self):
        if self.cancelled():
            return {'op': 'close', 'request_id': str(uuid.uuid4())}

    def open_console(self, stdout, stderr):
        profile, target = self.target(self.reviewed['profile'])
        if target != self.target_info or self.cancelled():
            raise RuntimeError('target_changed_or_cancelled')
        return profile.sessions.console(self.plan['host'], expected_fingerprint=target['fingerprint'],
                                        switch_authorizer=self.worker.authorize_switch,
                                        password_func=self.worker.password, stdout=stdout, stderr=stderr)

    def connect(self):
        result = self.worker.request({'op': 'connect', 'request_id': 'connect'}, self.control)
        identity = result['identity']
        if not identity['identity_verified'] or identity['effective_user'] != self.reviewed['login']:
            raise RuntimeError('unverified_login')
        if self.plan['account'] == 'root' and identity['effective_user'] != 'root':
            if self.cancelled():
                return
            result = self.worker.request({'op': 'sudo', 'username': 'root', 'request_id': 'sudo',
                'authorization': 'Administrator approved root for grant ' + self.id}, self.control)
            identity = result['identity']
            if (result['state'] != 'completed' or not identity['identity_verified']
                    or identity['effective_user'] != 'root'):
                raise RuntimeError('root_not_verified')
        with self.lock:
            self.user = identity['effective_user']

    def before_submit(self, event):
        # Worker emits started after its command block commits, before dispatch.
        if event['type'] == 'started' and self.cancelled():
            raise RuntimeError('grant_no_longer_active')

    def serve(self):
        # Console construction, dispatch and cleanup must share one thread.
        pub = self.publisher
        self.worker = Worker(pub, self.open_console, self.before_submit,
                             connect_source=f"profile.sessions.console({self.plan['host']!r})")
        try:
            while not self.cancelled():
                try:
                    op = self.jobs.get(timeout=max(.01, self.deadline - time.monotonic()))
                except queue.Empty:
                    continue
                if op is None or self.cancelled():
                    break
                if op == 'connect':
                    self.connect()
                else:
                    index = len(self.results)
                    result = self.worker.request({'op': 'run', 'request_id': str(index),
                        'command': self.plan['commands'][index], 'timeout': 60}, self.control)
                    pub.status(f"#{index} · {result['state']} · exitcode={result['exitcode']}")
                    with self.lock:
                        self.results.append(result)
                        if result.get('session_state') != 'ready':
                            self.stop('failed')
                pub.activity('idle')
                with self.lock:
                    if not self.cancelled():
                        self.state = 'ready'
        except Exception as exc:
            self.stop('failed')
            try:
                self.worker.stdout.finish('interrupted')
                self.worker.stderr.finish('interrupted')
                pub.status('External Console failed: ' + type(exc).__name__ + ' · 不自動重試')
            except Exception:
                pass
        finally:
            try:
                self.cleanup = self.worker.close() if not self.worker.closed else (
                    self.results[-1].get('cleanup', 'unknown') if self.results else 'unknown')
                pub.status('External Console · ' + self.state)
            except Exception:
                self.cleanup = 'unknown'
            finally:
                self.release()


def install(app, *, product, check_origin, human_authenticated, json_body):
    transport = RecordTransport(app.state.console_records, app.state.console_secrets)
    grants = {}
    lock = threading.Lock()
    previous = app.router.lifespan_context

    def sweep():
        with lock:
            for key, grant in list(grants.items()):
                if not grant.lock.acquire(blocking=False):
                    continue
                try:
                    grant.expire()
                    if (grant.state in FINAL and grant.deadline <= time.monotonic()
                            and not (grant.thread and grant.thread.is_alive())):
                        del grants[key]
                finally:
                    grant.lock.release()

    async def reap():
        while True:
            await asyncio.sleep(5)
            sweep()

    def shutdown():
        with lock:
            sessions = list(grants.values())
        for grant in sessions:
            grant.stop('revoked')
        end = time.monotonic() + 5
        for grant in sessions:
            if grant.thread and grant.thread.is_alive():
                grant.thread.join(max(0, end - time.monotonic()))

    @asynccontextmanager
    async def lifespan(application):
        async with previous(application) as state:
            timer = asyncio.create_task(reap())
            try:
                yield state
            finally:
                timer.cancel()
                await asyncio.gather(timer, return_exceptions=True)
                await run_in_threadpool(shutdown)
    app.router.lifespan_context = lifespan

    def human(request):
        check_origin(request)
        if not human_authenticated(request):
            raise HTTPException(401, 'human_login_required')

    def lookup(gid, request=None):
        with lock:
            grant = grants.get(gid)
        if request is not None:
            check_origin(request)
            if not grant or not grant.capability.valid(request.headers.get('authorization', '')):
                raise HTTPException(401, 'grant_token_required')
        if not grant:
            raise HTTPException(404, 'unknown_grant')
        return grant

    @app.post(BASE)
    async def create(request: Request):
        check_origin(request)
        plan = await json_body(request, 32768)
        validate(plan)
        token = secrets.token_urlsafe(32)
        grant = Grant(product, transport, plan, token)
        with lock:
            if len(grants) >= 64:
                raise HTTPException(429, 'too_many_grants')
            grants[grant.id] = grant
        return {'id': grant.id, 'token': token, 'review_url': '/docs?guide=agent&request=' + grant.id}

    @app.get(BASE)
    def listing(request: Request):
        human(request)
        with lock:
            items = list(grants.values())
        rows = []
        for grant in items:
            with grant.lock:
                status = grant.status()
                if grant.state not in FINAL:
                    rows.append({'id': grant.id, 'state': grant.state, 'client': grant.plan['client']})
        return {'requests': rows}

    @app.get(BASE + '/{gid}/review')
    def inspect(gid: str, request: Request):
        human(request)
        grant = lookup(gid)
        with grant.lock:
            status = grant.status()
            target = getattr(grant, 'reviewed', None)
            if grant.state == 'pending':
                try:
                    target = grant.review()[0]
                except HTTPException:
                    target = None
            return {**status, 'plan': grant.plan, 'target': target}

    def decide(grant, body):
        with grant.lock:
            grant.expire()
            if grant.state == 'pending' and set(body) == {'revision', 'op'} and body['op'] == 'approve':
                grant.approve(body['revision'])
            elif body == {'op': 'deny'} and grant.state == 'pending':
                grant.stop('denied')
            elif body == {'op': 'revoke'} and grant.state not in FINAL:
                grant.stop('revoked')
            else:
                raise HTTPException(409, 'decision_conflict')
            return grant.status()

    @app.post(BASE + '/{gid}/review')
    async def decision(gid: str, request: Request):
        human(request)
        if request.headers.get('x-opsfeast-review') != '1':
            raise HTTPException(403, 'review_header_required')
        return await run_in_threadpool(decide, lookup(gid), await json_body(request))

    @app.get(BASE + '/{gid}')
    def status(gid: str, request: Request):
        grant = lookup(gid, request)
        with grant.lock:
            return grant.status()

    @app.post(BASE + '/{gid}')
    async def send(gid: str, request: Request):
        grant = lookup(gid, request)
        body = await json_body(request)
        def dispatch():
            with grant.lock:
                return grant.dispatch(body)
        return await run_in_threadpool(dispatch)

    @app.get(BASE + '/{gid}/output/{bid}')
    def output(gid: str, bid: str, request: Request, offset: int = 0):
        grant = lookup(gid, request)
        with grant.lock:
            grant.expire()
            if time.monotonic() >= grant.read_until or grant.state in {'revoked', 'expired', 'denied'} or not any(
                    bid in (r['stdout_block'], r['stderr_block']) for r in grant.results):
                raise HTTPException(403, 'output_unavailable')
            if not 0 <= offset <= 32 * 1024 * 1024:
                raise HTTPException(422, 'invalid_range')
            return transport.records.content(grant.publisher.sid, bid, offset=offset)
