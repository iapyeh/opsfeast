"""Single-process, volatile Agent WebView transport. No Console or host authority."""
import asyncio
import hmac
import json
import re
import secrets
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse

from .note_bundle_preview import PreviewListener

BASE = '/api/v1/agent/webviews'
MIB = 1024 * 1024
LIVE = ('pending', 'active', 'submitting')
ID = re.compile(r'[A-Za-z0-9_-]{1,80}')


def require(condition, detail='invalid_request', status=422):
    if not condition:
        raise HTTPException(status, detail)


def token():
    return secrets.token_urlsafe(32)


def size(value):
    try:
        return len(json.dumps(value, ensure_ascii=False, allow_nan=False,
                              separators=(',', ':')).encode())
    except (ValueError, RecursionError):
        raise HTTPException(422, 'invalid_json') from None


class Frames(PreviewListener):
    """An approved document can be fetched only once, as an iframe."""
    def serve(self, request, *, body):
        grant = None
        if (request.command == 'GET' and request.headers.get('Sec-Fetch-Dest') == 'iframe'
                and request.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'):
            with self.lock:
                grant = self.grants.pop(request.path, None)
        if not grant or grant[0] <= time.monotonic():
            request.send_error(404)
            return
        _, parent, content = grant
        request.send_response(200)
        request.send_header('Content-Type', 'text/html; charset=utf-8')
        request.send_header('Content-Security-Policy',
            "default-src 'none'; sandbox allow-scripts allow-forms; script-src 'unsafe-inline'; "
            "style-src 'unsafe-inline'; img-src data: blob:; font-src data:; "
            "base-uri 'none'; form-action 'none'; frame-ancestors " + parent)
        request.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=(), usb=()')
        request.send_header('X-Content-Type-Options', 'nosniff')
        request.send_header('Referrer-Policy', 'no-referrer')
        request.send_header('Cache-Control', 'no-store')
        request.send_header('Content-Length', str(len(content)))
        request.end_headers()
        request.wfile.write(content)


class Session:
    # Mutations run synchronously on the ASGI event loop, including each decision.
    def __init__(self, owner, body, peer):
        self.owner = owner
        self.id = str(uuid.uuid4())
        self.agent = token()
        self.viewer = ''
        self.path = '/' + token()
        self.state = 'pending'
        self.plan = dict(body, peer=peer, created=datetime.now(timezone.utc).isoformat())
        self.end = self.deadline = time.monotonic() + 600
        self.last = {}
        self.queues = {'agent': [], 'viewer': []}
        self.seen = set()
        self.waiting = set()
        self.polls = set()
        self.changed = asyncio.Event()
        self.timer = None
        self.schedule()

    def touch(self, role):
        if self.state == 'active':
            self.last[role] = time.monotonic()
            self.deadline = min(self.end, self.idle, min(self.last.values()) + 300)
            self.schedule()

    def schedule(self):
        if self.timer:
            self.timer.cancel()
        self.timer = asyncio.get_running_loop().call_later(
            max(0, self.deadline - time.monotonic()), self.expire)

    def expire(self):
        if self.state in LIVE:
            self.finish('expired')
        else:
            self.owner.items.pop(self.id, None)

    def notify(self):
        self.changed.set()
        self.changed = asyncio.Event()

    def finish(self, state):
        with self.owner.frames.lock:
            self.owner.frames.grants.pop(self.path, None)
        self.state = state
        self.plan.clear()
        for queue in self.queues.values():
            queue.clear()
        self.seen.clear()
        self.waiting.clear()
        self.last.clear()
        # Only terminal status and authentication remain for a final poll.
        self.deadline = time.monotonic() + 60
        self.schedule()
        self.notify()

    def status(self):
        limit = min(self.end, self.idle) if self.state == 'active' else self.deadline
        return dict(state=self.state, remaining=max(0, int(limit-time.monotonic()))
                    if self.state in LIVE else 0)

    def approve(self, origin):
        try:
            sdk = self.owner.sdk.read_text(encoding='utf-8').replace('__PARENT__', json.dumps(origin))
            base = self.owner.frames.origin()
        except OSError:
            raise HTTPException(503, 'webview_unavailable') from None
        self.viewer = token()
        self.state = 'active'
        self.end = time.monotonic() + self.plan['timeout']
        self.idle = time.monotonic() + 1800
        self.last = dict(agent=time.monotonic(), viewer=time.monotonic())
        self.touch('viewer')
        html = self.plan.pop('html')
        content = ('<!doctype html><meta charset="utf-8"><script>' + sdk + '</script>' + html).encode()
        with self.owner.frames.lock:
            self.owner.frames.grants[self.path] = (min(self.deadline, time.monotonic()+60), origin, content)
        self.notify()
        return dict(self.status(), viewer=self.viewer, url=base+self.path)

    def send(self, role, message):
        kind = message.get('type')
        key = message.get('id')
        require(isinstance(key, str) and ID.fullmatch(key))
        reply = kind in ('reply', 'error')
        require(set(message) == ({'type','id','data','reply_to'} if reply else {'type','id','data'}))
        require(kind in ('message', 'request', 'reply', 'error') or
                (role == 'viewer' and kind in ('ready', 'submit')))
        require(self.state == 'active', 'inactive', 409)
        require((role, key) not in self.seen, 'duplicate', 409)
        require(len(self.seen) < 16384, 'session_limit', 429)
        other = 'viewer' if role == 'agent' else 'agent'
        queue = self.queues[other]
        length = size(message)
        require(length <= MIB, 'message_too_large', 413)
        require(len(queue) < 64 and sum(n for _, n in queue)+length <= 4*MIB, 'queue_full', 429)
        if reply:
            ref = message['reply_to']
            require(isinstance(ref, str) and (other, ref) in self.waiting, 'unknown_request', 409)
            self.waiting.remove((other, ref))
        if kind == 'request':
            self.waiting.add((role, key))
        self.seen.add((role, key))
        queue.append((message, length))
        if kind == 'submit':
            self.state = 'submitting'
            self.deadline = min(self.end, time.monotonic() + 300)
            self.schedule()
        else:
            self.idle = time.monotonic() + 1800
            self.touch(role)
        self.notify()

    async def poll(self, role, wait):
        require(role not in self.polls, 'already_waiting', 409)
        self.touch(role)
        self.polls.add(role)
        try:
            until = time.monotonic() + wait
            while self.state in LIVE and not self.queues[role] and time.monotonic() < until:
                try:
                    await asyncio.wait_for(self.changed.wait(), until-time.monotonic())
                except asyncio.TimeoutError:
                    break
            queue = self.queues[role]
            return dict(self.status(), event=queue[0][0] if queue else None)
        finally:
            self.polls.remove(role)


class WebViews:
    def __init__(self, app, root, human, check_origin, json_body):
        self.items = {}
        self.frames = Frames()
        self.sdk = root/'assets/webview-sdk.js'

        async def read(request, limit):
            try:
                return await json_body(request, limit)
            except RecursionError:
                raise HTTPException(422, 'invalid_json') from None

        def lookup(sid):
            view = self.items.get(sid)
            require(view, 'gone', 410)
            if view.state in LIVE and time.monotonic() >= view.deadline:
                view.expire()
            return view

        def reviewer(request):
            check_origin(request)
            require(human(request) and request.headers.get('x-opsfeast-review') == '1',
                    'human_review_required', 403)

        def access(request, sid):
            check_origin(request)
            view = lookup(sid)
            if 'x-webview-viewer' in request.headers:
                reviewer(request)
                require(view.viewer and hmac.compare_digest(view.viewer.encode(),
                        request.headers['x-webview-viewer'].encode()), 'forbidden', 403)
                return view, 'viewer'
            require(hmac.compare_digest(request.headers.get('authorization','').encode(),
                    ('Bearer '+view.agent).encode()), 'forbidden', 403)
            return view, 'agent'

        @app.get(BASE)
        async def capabilities():
            # Discovery never enumerates requests or exposes pending user data.
            return dict(version='0.1.0', review='per_document', persistent=False,
                        guide='/assets/webview.md', client='/assets/webview_client.py')

        @app.post(BASE)
        async def create(request: Request):
            check_origin(request)
            require('origin' not in request.headers and 'sec-fetch-site' not in request.headers,
                    'native_client_required', 403)
            body = await read(request, 12*MIB)
            body.setdefault('timeout', 1800)
            require(set(body) == {'client','title','purpose','html','timeout'})
            require(type(body['timeout']) is int and 1 <= body['timeout'] <= 28800)
            for field, limit in [('client',120), ('title',200), ('purpose',1000), ('html',5*MIB)]:
                value = body[field]
                require(isinstance(value, str) and value.strip() and size(value) <= 12*MIB
                        and len(value.encode()) <= limit)
                if field != 'html':
                    require(value.isprintable())
            require(len(self.items) < 16, 'capacity', 429)
            view = Session(self, body, request.client.host if request.client else 'unknown')
            self.items[view.id] = view
            return dict(id=view.id, token=view.agent, state=view.state,
                        review_url=str(request.base_url)+'webviews/'+view.id)

        @app.get('/webviews/{sid}')
        async def page(sid: str, request: Request):
            if not human(request):
                return RedirectResponse('/login?next='+quote('/webviews/'+sid, safe=''), 303)
            policy = ("default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
                      "frame-ancestors 'none'; frame-src " + self.frames.origin())
            return FileResponse(root/'webview.html', headers={'Content-Security-Policy':policy})

        @app.get(BASE+'/{sid}/review')
        async def review(sid: str, request: Request):
            reviewer(request)
            view = lookup(sid)
            return dict(view.status(), **view.plan)

        @app.post(BASE+'/{sid}/review')
        async def decide(sid: str, request: Request):
            body = await read(request, 8192)
            reviewer(request)
            view = lookup(sid)
            if body == {'op':'revoke'} and view.state in ('active','submitting'):
                view.finish('revoked')
            else:
                require(view.state == 'pending', 'already_decided', 409)
                if body == {'op':'approve'}:
                    return view.approve(str(request.base_url).rstrip('/'))
                require(body == {'op':'reject'})
                view.finish('rejected')
            return view.status()

        @app.get(BASE+'/{sid}')
        async def status(sid: str, request: Request):
            return access(request, sid)[0].status()

        @app.get(BASE+'/{sid}/events')
        async def events(sid: str, request: Request, wait: int = 25):
            require(0 <= wait <= 30)
            view, role = access(request, sid)
            result = await view.poll(role, wait)
            if role == 'viewer':
                reviewer(request)
            return result

        @app.post(BASE+'/{sid}/messages')
        async def send(sid: str, request: Request):
            access(request, sid)
            body = await read(request, 2*MIB)
            view, role = access(request, sid)
            view.send(role, body)
            return view.status()

        @app.post(BASE+'/{sid}/ack')
        async def ack(sid: str, request: Request):
            body = await read(request, 8192)
            view, role = access(request, sid)
            queue = view.queues[role]
            require(queue and body == {'id':queue[0][0]['id']}, 'wrong_ack', 409)
            message, _ = queue.pop(0)
            if message['type'] == 'submit':
                view.finish('completed')
            return view.status()

        @app.delete(BASE+'/{sid}')
        async def close(sid: str, request: Request):
            view, role = access(request, sid)
            if view.state in LIVE:
                view.finish('closed' if role == 'agent' else 'cancelled')
            return view.status()

    async def shutdown(self):
        for view in list(self.items.values()):
            view.finish('closed')
            view.timer.cancel()
        self.items.clear()
        await asyncio.to_thread(self.frames.close)
