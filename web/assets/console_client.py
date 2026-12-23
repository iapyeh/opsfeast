"""Optional Python 3.11+ loopback client for OpsFeast external Console 0.9.0."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import os
import stat
import tempfile
from pathlib import Path
import json
import re
import sys
import time
import uuid
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def emit(**event):
    # Quote control characters. Treat remote text as data, not client events.
    print(json.dumps(event), flush=True)


LIMIT = 4 * 1024 * 1024


def prepare_file(plan, upload, download):
    spec = plan.get('transfer')
    if not spec:
        if upload or download:
            raise ValueError('missing transfer')
        return None
    if upload and not download and spec['direction'] == 'upload':
        fd = os.open(upload, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as source:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('regular file required')
            data = source.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError('file too large')
        for key, value in [('size', len(data)), ('sha256', hashlib.sha256(data).hexdigest())]:
            if spec.setdefault(key, value) != value:
                raise ValueError('upload changed')
        return data
    if download and not upload and spec['direction'] == 'download':
        if os.path.lexists(download) or not Path(download).parent.is_dir():
            raise ValueError('new destination required')
        return None
    raise ValueError('explicit matching file option required')


def transfer_file(call, wait, ready, spec, payload, download):
    body = {} if download else {'data': base64.b64encode(payload).decode()}
    call(body, '/transfer')
    status = wait('running')
    ready(status)
    result, = status['results']
    if result['state'] != 'completed' or result['direction'] != spec['direction']:
        raise RuntimeError('transfer failed')
    if download:
        if 'receive' not in status['allowed']:
            raise RuntimeError('download unavailable')
        payload = base64.b64decode(call({}, '/receive')['data'], validate=True)
    if (len(payload) != result['size'] or len(payload) > min(LIMIT, spec.get('max_bytes', LIMIT))
            or hashlib.sha256(payload).hexdigest() != result['sha256']):
        raise ValueError('verification failed')
    if download:
        with tempfile.NamedTemporaryFile(dir=Path(download).parent) as tmp:
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.link(tmp.name, download)
    emit(verified=True, result=result)


def read_action(waiting_for, query):
    """A status line is read-only and never consumes a decision or next plan."""
    while True:
        line = sys.stdin.readline().strip()
        if line != 'status':
            return line
        status = query()
        if waiting_for == 'next_plan_or_done' and 'recovery' in status:
            emit(**status, waiting_for=waiting_for if status['recovery'] == 'ready' else None)
            if status['recovery'] != 'ready':
                return ''
            continue
        available = {
            'connect': 'connect' in status['allowed'],
            'host_note_or_skip': status['can_submit_note'],
            'next_plan_or_done': status.get('broad_active', False),
        }[waiting_for]
        emit(authorization=status['authorization'], waiting_for=waiting_for if available else None)
        if not available:
            return ''


def require_purpose(plan):
    purpose = plan.get('purpose')
    while not (isinstance(purpose, str) and purpose.strip() and purpose.isprintable()
               and len(purpose.encode()) <= 400):
        emit(waiting_for='purpose', action='Before submission, send {"purpose":"..."} explaining what '
             'you will do and why in the human’s language. Limit 400 UTF-8 bytes. Omit secrets. '
             'Send done to cancel.')
        line = sys.stdin.readline()
        if not line or line.strip() == 'done':
            return False
        try:
            reply = json.loads(line)
        except ValueError:
            continue
        if isinstance(reply, dict) and set(reply) == {'purpose'}:
            purpose = reply['purpose']
    plan['purpose'] = purpose
    return True


def origin_for(guide):
    if not re.fullmatch(r'http://(?:127\.0\.0\.1|localhost):[0-9]{1,5}/assets/agent\.md', guide):
        raise ValueError('expected loopback guide')
    return guide.removesuffix('/assets/agent.md')


def cache_path(guide, sid):
    # Never follow a link or accept a shared cache. Bind a local receipt
    # to the exact installation origin and immutable session UUID.
    if str(uuid.UUID(sid)) != sid:
        raise ValueError('invalid session id')
    root = Path.home() / '.opsfeast-console'
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise PermissionError('unsafe task directory')
    # Avoid accidental reuse by another conversation or project. These
    # labels are routing hints. The OS account protects the bearer.
    context = (os.environ.get('OPSFEAST_AGENT_CONTEXT') or os.environ.get('CODEX_THREAD_ID')
               or str(Path.cwd()))
    name = hashlib.sha256(json.dumps([origin_for(guide), sid, context]).encode()).hexdigest()
    return root / name


def remember(guide, task, expiry):
    path = cache_path(guide, task['session_id'])
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(dict(task_token=task['task_token'], expires_at=expiry), stream)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def recall(guide, sid):
    path = cache_path(guide, sid)
    fd = os.open(path, os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 1024):
            raise PermissionError('unsafe task file')
        saved = json.load(stream)
    if datetime.fromisoformat(saved['expires_at']) <= datetime.now(timezone.utc):
        raise TimeoutError('saved approval expired')
    return saved['task_token']


def resume_task(guide, sid):
    token = recall(guide, sid)
    origin = origin_for(guide)
    url = origin + '/api/v1/agent/consoles/tasks/' + sid
    http = build_opener(ProxyHandler({}), NoRedirect)

    def query(body=None):
        req = Request(url, data=None if body is None else json.dumps(body).encode(),
                      headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        with http.open(req, timeout=15) as response:
            return json.load(response)

    body = None
    while True:
        report = query(body)
        if report['session_id'] != sid or not report['broad']:
            raise ValueError('inactive task')
        state = report['recovery']
        emit(**{**report, 'reader_url': origin + report['reader_url']},
             waiting_for='next_plan_or_done' if state == 'ready' else 'recovery',
             options=['status', 'done'] + {
                 'close_required': ['close ' + report['grant_id']],
                 'reconcile_required': ['reconciled ' + report['grant_id']],
             }.get(state, []))
        line = sys.stdin.readline().strip()
        if not line or line == 'done':
            return None, None
        body = None
        if line == 'status':
            continue
        if state == 'ready':
            task = {**report['scope'], 'session_id': sid, 'task_token': token, 'source_status': query}
            return task, next_plan(task, line)
        op = {'close_required':'close', 'reconcile_required':'reconciled'}.get(state)
        if not op or line != op + ' ' + report['grant_id']:
            raise ValueError('invalid recovery action')
        body = {'op':op, 'grant_id':report['grant_id']}


def next_plan(task, line):
    plan = json.loads(line)
    scope = {k: task[k] for k in ('session_id', 'host', 'client', 'account')}
    if not isinstance(plan, dict) or any(plan.get(k, v) != v for k, v in scope.items()):
        raise ValueError('task scope changed')
    return {**scope, **plan}


def run(guide, plan, *, offer_note=False, upload=None, download=None, resume=None, cache=False):
    task = {}
    if resume:
        if upload or download or plan is not None:
            raise ValueError('resume requires a new command plan after status')
        task, plan = resume_task(guide, resume)
        if task is None:
            return 0
    elif cache and 'session_id' in plan and 'transfer' not in plan and cache_path(guide, plan['session_id']).exists():
        emit(action='Check --resume SESSION_ID first. If expired or revoked, use --forget SESSION_ID. No plan submitted.')
        return 1
    while True:
        if not require_purpose(plan):
            return 1
        code = run_plan(guide, plan, task, offer_note, upload, download, cache=cache)
        if code or not task.get('active'):
            return code
        emit(waiting_for='next_plan_or_done', session_id=task['session_id'])
        line = read_action('next_plan_or_done', task['source_status'])
        if not line or line == 'done':
            return 0
        plan = next_plan(task, line)


def run_plan(guide, plan, task, offer_note=False, upload=None, download=None, *, cache=False):
    origin = origin_for(guide)
    http = build_opener(ProxyHandler({}), NoRedirect)
    endpoint = origin + '/api/v1/agent/consoles'
    headers = {'Content-Type': 'application/json'}

    def call(body=None, suffix=''):
        payload = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        with http.open(Request(endpoint + suffix, data=payload, headers=headers), timeout=15) as response:
            return json.load(response)

    def wait(*states):
        while True:
            status = call()
            if status['state'] not in states:
                return status
            time.sleep(1)

    def ready(status):
        if status['state'] != 'ready':
            emit(state=status['state'], cleanup=status.get('cleanup'))
            raise RuntimeError('console unavailable')

    if cache and not task:
        book = call(suffix='/capabilities')
        if book.get('version') != '0.9.0':
            emit(error='external_console_0.9.0_required', action='Check the Web version. No plan submitted.')
            return 1
    payload = prepare_file(plan, upload, download)
    if task:
        if 'transfer' in plan:
            raise ValueError('file review required')
        headers['Authorization'] = 'Bearer ' + task['task_token']
    grant = call(plan)
    endpoint += '/' + grant['id']
    headers['Authorization'] = 'Bearer ' + grant['token']
    try:
        if (grant.get('handbook', {}).get('version') != '0.9.0' or not grant.get('session_id') or not grant.get('session_hint')
                or (offer_note and not grant.get('note_hint'))):
            emit(id=grant['id'], error='external_console_0.9.0_required',
                 action='Check the Web version. Closing this request without connecting.')
            return 1
        if plan.get('session_id', grant['session_id']) != grant['session_id']:
            emit(id=grant['id'], error='session_mismatch')
            return 1
        if not task and grant.get('task_token'):
            task.update({k: plan[k] for k in ('client', 'host', 'account')},
                        task_token=grant['task_token'], session_id=grant['session_id'], source_status=call)
        emit(id=grant['id'], handbook=grant['handbook'], allowed=grant['allowed'], auto_approved=grant.get('auto_approved', False), review_url=origin + grant['review_url'],
             session_id=grant['session_id'], purpose=plan['purpose'], session_hint=grant['session_hint'])
        status = wait('pending')
        if status['state'] != 'approved':
            emit(state=status['state'], authorization=status['authorization'])
            return 1
        if cache and status.get('broad_active') and not grant['auto_approved']:
            remember(guide, task, status['authorization']['broad']['expires_at'])
            emit(recovery_saved=True, session_id=task['session_id'], action='Restart with --resume SESSION_ID')
        emit(reader_url=origin + status['reader_url'], waiting_for='connect',
             broad_active=status.get('broad_active', False), authorization=status['authorization'],
             options=['status', 'connect', 'connect --note'])
        action = read_action('connect', call)
        if action not in ('connect', 'connect --note'):
            return 1
        offer_note = offer_note or action == 'connect --note'
        call({'op': 'connect'})
        status = wait('connecting')
        ready(status)
        emit(effective_user=status['effective_user'], authorization=status['authorization'])
        if plan['account'] == 'root' and status['effective_user'] != 'root':
            return 1
        if 'transfer' in plan:
            if plan['transfer']['direction'] not in status['allowed']:
                raise RuntimeError('transfer unavailable')
            transfer_file(call, wait, ready, plan['transfer'], payload, download)
            return 0
        for index in range(len(plan['commands'])):
            call({'op': 'run', 'index': index})
            status = wait('running')
            if len(status['results']) <= index:
                emit(state=status['state'], index=index, outcome='unknown')
                return 1
            result = status['results'][index]
            emit(index=index, result=result)
            for stream in ('stdout', 'stderr'):
                block = result[stream + '_block']
                offset = 0
                while block:
                    page = call(suffix=f'/output/{block}?offset={offset}')
                    emit(index=index, stream=stream, text=page['text'])
                    if page['next_offset'] == page['total_bytes']:
                        break
                    if page['next_offset'] <= offset:
                        raise RuntimeError('incomplete output')
                    offset = page['next_offset']
            ready(status)
            if result['state'] != 'completed' or result['exitcode'] != 0:
                return 1
        return 0
    finally:
        status = call({'op': 'close'})
        for _ in range(20):
            if status.get('cleanup') or not status.get('reader_url'):
                break
            time.sleep(.25)
            status = call()
        task['active'] = bool(task.get('task_token') and status.get('broad_active')
                              and status['state'] == 'closed' and status.get('cleanup') == 'confirmed')
        emit(state=status['state'], cleanup=status.get('cleanup'), authorization=status.get('authorization'))
        if offer_note and status.get('can_submit_note'):
            emit(waiting_for='host_note_or_skip', direct_note=status['direct_note'],
                 seconds_left=status['seconds_left'])
            line = read_action('host_note_or_skip', call)
            if line and line != 'skip':
                receipt = call(json.loads(line), '/host-note')
                emit(note_state=receipt['note_state'], note_uuid=receipt['note_uuid'],
                     authorization=receipt['authorization'],
                     review_url=origin + grant['review_url'])
        if status.get('reader_url') and status.get('cleanup') in (None, 'unknown'):
            raise RuntimeError('cleanup unknown')


if __name__ == '__main__':
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument('guide')
        parser.add_argument('--note', action='store_true', dest='offer_note')
        files = parser.add_mutually_exclusive_group()
        files.add_argument('--upload')
        files.add_argument('--download')
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--resume', metavar='SESSION_ID', help='Check a saved broad approval before another plan')
        mode.add_argument('--forget', metavar='SESSION_ID', help='Remove the local receipt only')
        mode.add_argument('--memory-only', action='store_true', help='Do not save a task credential')
        args = parser.parse_args()
        if args.forget is not None:
            cache_path(args.guide, args.forget).unlink(missing_ok=True)
            emit(forgotten=True, server_revoked=False)
            sys.exit(0)
        if args.resume == '':
            parser.error('missing session ID')
        sys.exit(run(args.guide, None if args.resume else json.loads(sys.stdin.readline()),
                     offer_note=args.offer_note, upload=args.upload, download=args.download,
                     resume=args.resume, cache=not args.memory_only))
    except (Exception, KeyboardInterrupt) as error:
        action = 'Check the river and review page. Do not replay.'
        if isinstance(error, (FileNotFoundError, TimeoutError, PermissionError, HTTPError)):
            action += (' For recovery check the original client context, file permissions and deadline.'
                       ' Only after confirming expiry or revocation remove the receipt with --forget SESSION_ID.')
        emit(error=type(error).__name__, http_status=error.code if isinstance(error, HTTPError) else None,
             action=action)
        sys.exit(1)
