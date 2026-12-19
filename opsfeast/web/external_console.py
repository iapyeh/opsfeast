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

from opsfeast import Instance, host_notes
from opsfeast.console_records import RecordError, identifier
from opsfeast.console_transport import RecordTransport
from opsfeast.console_agent import Publisher, Worker
from .security import AgentCapability

BASE = '/api/v1/agent/consoles'
PENDING, IDLE, RETAIN = 1800, 1800, 300
LEASES = (1800, 3600, 14400, 28800, 86400)
FINAL = {'closed', 'failed', 'denied', 'revoked', 'expired'}


def validate(body):
    def line(value, limit):
        return (isinstance(value, str) and value.strip() and value.isprintable()
                and len(value.encode()) <= limit)

    if 'session_id' in body:
        try:
            identifier(body['session_id'])
        except RecordError:
            raise HTTPException(422, 'invalid_session_id') from None
    if (set(body) - {'session_id'} != {'client', 'purpose', 'host', 'account', 'commands'}
            or not line(body['client'], 80) or not line(body['purpose'], 400)
            or not line(body['host'], 100) or body['account'] not in ('login', 'root')
            or not isinstance(body['commands'], list) or not 1 <= len(body['commands']) <= 20
            or not all(line(cmd, 4096) for cmd in body['commands'])):
        raise HTTPException(422, 'invalid_console_plan')


class TaskApproval:
    """One human decision, shared by sequential plans until its original deadline."""
    def __init__(self, grant, deadline):
        self.source_id = grant.id
        self.capability = grant.task_capability
        self.binding = grant.binding(grant.reviewed['profile'])
        self.account = grant.plan['account']
        self.target = grant.target_info
        self.deadline = deadline
        self.revoked = False

    def active(self):
        return not self.revoked and time.monotonic() < self.deadline


class Grant:
    def __init__(self, product, transport, plan, token, task_token):
        self.id = str(uuid.uuid4())
        self.sid = plan.get('session_id') or str(uuid.uuid4())
        self.product, self.transport, self.plan = product, transport, plan
        self.capability = AgentCapability(token)
        self.task_capability = AgentCapability(task_token)
        self.task = None
        self.lock = threading.RLock()
        self.jobs = queue.Queue()
        self.state = 'pending'
        self.deadline = time.monotonic() + PENDING
        self.thread = self.publisher = self.cleanup = self.user = None
        self.lease_seconds = self.idle_until = self.expired_by = None
        self.results = []
        self.direct_note = False
        self.note_state = 'none'
        self.draft = self.note_uuid = None
        self.note_until = 0
        self.read_until = self.deadline

    def target(self, name=None):
        profile = Instance.open(self.product).profile(name)
        return profile, profile.sessions.console_target(self.plan['host'])

    def binding(self, profile):
        return {'client': self.plan['client'], 'profile': profile, 'host': self.plan['host']}

    def review(self):
        try:
            profile, target = self.target()
        except Exception:
            raise HTTPException(409, 'target_unavailable') from None
        seq = None
        if 'session_id' in self.plan:
            try:
                seq = self.transport.records.external_revision(self.sid, self.binding(profile.name))
            except RecordError as exc:
                reason = 'external_task_busy' if str(exc) == 'external_task_busy' else 'external_task_unavailable'
                raise HTTPException(409, reason) from None
            except Exception:
                raise HTTPException(503, 'river_unavailable') from None
        digest = hashlib.sha256(json.dumps([self.id, self.sid, seq, self.plan, profile.name, target],
                                           sort_keys=True).encode()).hexdigest()
        return {'profile': profile.name, 'hostname': target['hostname'],
                'login': target['username'], 'hops': target['hops'], 'revision': digest, 'session_seq': seq}, target

    def approve(self, revision, lease_seconds, *, broad=False, direct_note=False, inherited=None):
        if type(direct_note) is not bool:
            raise HTTPException(422, 'invalid_direct_note')
        if type(broad) is not bool:
            raise HTTPException(422, 'invalid_broad_approval')
        if type(lease_seconds) is not int or lease_seconds not in LEASES:
            raise HTTPException(422, 'invalid_lease_seconds')
        review, target = self.review()
        if inherited is not None:
            if (not inherited.active() or inherited.binding != self.binding(review['profile'])
                    or inherited.target != target or inherited.account != self.plan['account']):
                raise HTTPException(403, 'task_scope_mismatch')
        elif review['revision'] != revision:
            raise HTTPException(409, 'review_target_again')
        self.reviewed, self.target_info = review, target
        self.expire()
        if self.state != 'pending':
            raise HTTPException(409, 'decision_conflict')
        host = review['profile'] + ' / ' + self.plan['host']
        try:
            self.publisher = Publisher(self.transport, title='External Agent · ' + self.plan['client'],
                                       host_id=host, session_id=self.sid,
                                       external_task=(self.binding(review['profile']), review['session_seq']))
        except RecordError:
            raise HTTPException(409, 'review_session_again') from None
        except Exception:
            raise HTTPException(503, 'river_unavailable') from None
        self.direct_note = direct_note
        self.lease_seconds = lease_seconds
        self.deadline = self.read_until = (inherited.deadline if inherited else time.monotonic() + lease_seconds)
        self.task = TaskApproval(self, self.deadline) if broad else inherited
        try:
            self.publisher.block('authorization', json.dumps({
                'grant': self.id, 'session_id': self.sid, 'profile': review['profile'], 'login': review['login'],
                'approval': 'automatic' if inherited else 'broad' if broad else 'manual',
                'direct_note': self.direct_note,
                'broad_source': self.task.source_id if self.task else None,
                'remaining_seconds': max(0, int(self.deadline - time.monotonic())),
                'lease_seconds': lease_seconds, 'idle_seconds': IDLE, **self.plan}, ensure_ascii=False),
                title=('廣泛授權自動核准' if inherited else '管理員核准並開啟廣泛授權' if broad
                       else '管理員核准') + '的外部 Agent 計畫（尚未執行）', complete=True)
            self.state = 'approved'
            self.thread = threading.Thread(target=self.serve, daemon=True)
            self.thread.start()
        except Exception:
            if broad:
                self.task.revoked = True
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
                self.idle_until = None
                self.deadline = time.monotonic() + RETAIN
                self.read_until = min(self.read_until, self.deadline)
                self.jobs.put(None)

    def next_deadline(self):
        idle = self.idle_until
        return self.deadline if idle is None else min(self.deadline, idle)

    def can_submit_note(self):
        return bool(self.state == 'closed' and self.cleanup == 'confirmed' and self.results
                    and self.note_state == 'none' and time.monotonic() < self.read_until
                    and (not self.task or self.task.active()))

    def note_fields(self, body):
        if set(body) != {'title', 'content'}:
            raise HTTPException(422, 'invalid_note_input')
        fields = host_notes.validate_content(dict(body, source='console'))
        provenance = (f"External Agent / project (self-reported): {self.plan['client']}\n"
                      f"Console: /console/{self.sid}/history · Grant: {self.id}\n"
                      f"Approval: {'direct' if self.direct_note else 'reviewed'}")
        return host_notes.validate_content(dict(fields, content=provenance + '\n\n' + fields['content']))

    def save_note(self, body):
        fields = self.note_fields(body)
        profile = self.reviewed['profile']
        scope = dict(profile=profile, host_id=self.plan['host'])
        try:
            _, target = self.target(profile)
            if target != self.target_info:
                raise HTTPException(409, 'note_target_changed')
            revision = host_notes.inspect(self.product, **scope)['revision']
            self.expire()
            if not (self.can_submit_note() if self.direct_note else self.note_state == 'pending'):
                raise HTTPException(409, 'note_unavailable')
            saved = host_notes.mutate(self.product, action='create', **scope,
                                      changes=fields, expected_revision=revision)
        except (HTTPException, host_notes.HostNotesError):
            raise
        except Exception:
            # A filesystem failure may follow a successful rename. Never replay.
            self.note_state, self.draft = 'unknown', None
            raise HTTPException(503, 'note_outcome_unknown') from None
        self.note_state, self.draft = 'saved', None
        self.note_uuid = saved['note']['uuid']

    def submit_note(self, body):
        self.expire()
        if not self.can_submit_note():
            raise HTTPException(409, 'note_unavailable')
        if self.direct_note:
            self.save_note(body)
        else:
            self.note_fields(body)
            self.note_state, self.draft = 'pending', body
            self.note_until = time.monotonic() + PENDING
            # Keep the draft for human review without extending shell or output access.
            self.deadline = self.note_until + RETAIN
        return self.status()

    def expire(self):
        if self.note_state == 'pending' and time.monotonic() >= self.note_until:
            self.note_state, self.draft = 'expired', None
        if self.state not in FINAL and time.monotonic() >= self.next_deadline():
            self.expired_by = 'review' if self.state == 'pending' else (
                'idle' if self.next_deadline() < self.deadline else 'lease')
            self.stop('expired')

    def status(self):
        self.expire()
        result = {'id': self.id, 'session_id': self.sid, 'state': self.state, 'results': list(self.results),
                  'direct_note': self.direct_note, 'can_submit_note': self.can_submit_note(),
                  'note_state': self.note_state, 'note_uuid': self.note_uuid,
                  'effective_user': self.user, 'cleanup': self.cleanup,
                  'lease_seconds': self.lease_seconds, 'expired_by': self.expired_by,
                  'seconds_left': max(0, int(min(self.read_until, self.next_deadline()) - time.monotonic()))
                  if self.state not in {'expired', 'denied', 'revoked'} else 0}
        if self.task:
            result.update(broad_active=self.task.active(), broad_source=self.task.source_id,
                          auto_approved=self.id != self.task.source_id,
                          broad_seconds_left=max(0, int(self.task.deadline - time.monotonic())) if self.task.active() else 0)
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
            self.idle_until = None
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
                    op = self.jobs.get(timeout=max(.01, self.next_deadline() - time.monotonic()))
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
                        self.idle_until = time.monotonic() + IDLE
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
                cleanup = self.worker.close() if not self.worker.closed else (
                    self.results[-1].get('cleanup', 'unknown') if self.results else 'unknown')
                pub.status('External Console · ' + self.state + (' · ' + self.expired_by if self.expired_by else ''))
            except Exception:
                cleanup = 'unknown'
            finally:
                try:
                    self.release()
                    self.cleanup = cleanup
                except Exception:
                    self.cleanup = 'unknown'


def install(app, *, product, check_origin, human_authenticated, json_body):
    transport = RecordTransport(app.state.console_records, app.state.console_secrets)
    grants = {}
    lock = threading.Lock()
    # Serialize automatic approval, replacement and revocation, including
    # the worker reservation. Never hold the registry lock across store I/O.
    decisions = threading.Lock()

    def task_members(sid):
        with lock:
            return [g for g in grants.values() if g.sid == sid]

    def source(grant):
        return grant.task and grant.task.source_id == grant.id and grant.task.active()
    previous = app.router.lifespan_context

    def sweep():
        with lock:
            for key, grant in list(grants.items()):
                if not grant.lock.acquire(blocking=False):
                    continue
                try:
                    grant.expire()
                    if (grant.state in FINAL and not source(grant) and grant.deadline <= time.monotonic()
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
        authorization = request.headers.get('authorization')
        return await run_in_threadpool(submit, plan, authorization)

    def submit(plan, authorization):
        token = secrets.token_urlsafe(32)
        task_token = secrets.token_urlsafe(32) if authorization is None else None
        grant = Grant(product, transport, plan, token, task_token)
        with decisions:
            with lock:
                if len(grants) >= 64:
                    raise HTTPException(429, 'too_many_grants')
            if authorization is not None:
                original = next((g for g in task_members(grant.sid) if source(g)
                                 and g.task.capability.valid(authorization)), None)
                if original is None:
                    raise HTTPException(403, 'task_authorization_unavailable')
                with grant.lock:
                    grant.approve(None, original.lease_seconds, inherited=original.task)
            with lock:
                grants[grant.id] = grant
        return {'id': grant.id, 'token': token, 'session_id': grant.sid,
                **({'task_token': task_token} if task_token else {}),
                'auto_approved': authorization is not None,
                'note_hint': 'After confirmed cleanup check can_submit_note. Submit one sanitized summary with this grant token to /host-note. See /assets/agent.md.',
                'session_hint': 'Reuse session_id for this task after cleanup. Only when broad_active, use the original task_token for the next plan as documented. Otherwise request review. Keep credentials private.',
                'review_url': '/docs?guide=agent&request=' + grant.id}

    @app.get(BASE)
    def listing(request: Request):
        human(request)
        with lock:
            items = list(grants.values())
        rows = []
        for grant in items:
            with grant.lock:
                status = grant.status()
                if grant.state not in FINAL or source(grant) or grant.draft or status["can_submit_note"]:
                    rows.append({'id': grant.id, 'note_state': grant.note_state, 'broad_active': bool(source(grant)), 'session_id': grant.sid, 'state': grant.state, 'client': grant.plan['client']})
        return {'requests': rows}

    @app.get(BASE + '/{gid}/review')
    def inspect(gid: str, request: Request):
        human(request)
        grant = lookup(gid)
        with grant.lock:
            status = grant.status()
            issue = None
            target = getattr(grant, 'reviewed', None)
            if grant.state == 'pending':
                try:
                    target = grant.review()[0]
                except HTTPException as exc:
                    issue = exc.detail
                    target = None
            return {**status, 'draft': grant.draft, 'review_issue': issue, 'plan': grant.plan, 'target': target}

    def decide(grant, body):
        with decisions, grant.lock:
            grant.expire()
            if (grant.state == 'pending' and set(body) - {'broad', 'direct_note'} == {'revision', 'op', 'lease_seconds'}
                    and body['op'] == 'approve'):
                grant.approve(body['revision'], body['lease_seconds'], broad=body.get('broad', False),
                              direct_note=body.get('direct_note', False))
                # A fresh manual decision supersedes any earlier delegation.
                for other in task_members(grant.sid):
                    if other is not grant and source(other):
                        other.task.revoked = True
            elif body == {'op': 'reject_note'} and grant.draft:
                grant.note_state, grant.draft = 'rejected', None
            elif body.get('op') == 'save_note' and grant.draft:
                grant.save_note({k: v for k, v in body.items() if k != 'op'})
            elif body == {'op': 'deny'} and grant.state == 'pending':
                grant.stop('denied')
            elif body == {'op': 'revoke'} and (grant.state not in FINAL or grant.can_submit_note() or
                                               (grant.task and grant.task.active())):
                if grant.task:
                    grant.task.revoked = True
                    for member in task_members(grant.sid):
                        if member.task is grant.task:
                            member.stop('revoked')
                    grant.publisher.status('管理員已撤銷廣泛授權 · ' + grant.task.source_id)
                else:
                    if grant.can_submit_note():
                        grant.note_state = 'revoked'
                    grant.stop('revoked')
            else:
                raise HTTPException(409, 'decision_conflict')
            return grant.status()

    @app.post(BASE + '/{gid}/review')
    async def decision(gid: str, request: Request):
        human(request)
        if request.headers.get('x-opsfeast-review') != '1':
            raise HTTPException(403, 'review_header_required')
        return await run_in_threadpool(decide, lookup(gid), await json_body(request, 131072))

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

    @app.post(BASE + '/{gid}/host-note')
    async def submit_note(gid: str, request: Request):
        grant = lookup(gid, request)
        body = await json_body(request, 131072)

        def submit():
            with decisions, grant.lock:
                return grant.submit_note(body)
        return await run_in_threadpool(submit)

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
