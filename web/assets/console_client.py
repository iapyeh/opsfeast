"""Optional Python 3.11+ loopback client for OpsFeast external Console 0.7.0."""
import argparse
import base64
import hashlib
import os
import stat
import tempfile
from pathlib import Path
import json
import re
import sys
import time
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


def run(guide, plan, *, offer_note=False, upload=None, download=None):
    task = {}
    while True:
        code = run_plan(guide, plan, task, offer_note, upload, download)
        if code or not task.get('active'):
            return code
        emit(waiting_for='next_plan_or_done', session_id=task['session_id'])
        line = sys.stdin.readline().strip()
        if not line or line == 'done':
            return 0
        plan = json.loads(line)
        if not isinstance(plan, dict) or any(plan.get(k, task[k]) != task[k]
                                             for k in ('session_id', 'host', 'client', 'account')):
            raise ValueError('task scope changed')
        plan = {**{k: task[k] for k in ('session_id', 'host', 'client', 'account')}, **plan}


def run_plan(guide, plan, task, offer_note=False, upload=None, download=None):
    if not re.fullmatch(r'http://(?:127\.0\.0\.1|localhost):[0-9]{1,5}/assets/agent\.md', guide):
        raise ValueError('expected loopback guide')
    origin = guide.removesuffix('/assets/agent.md')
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

    payload = prepare_file(plan, upload, download)
    if task:
        if 'transfer' in plan:
            raise ValueError('file review required')
        headers['Authorization'] = 'Bearer ' + task['task_token']
    grant = call(plan)
    endpoint += '/' + grant['id']
    headers['Authorization'] = 'Bearer ' + grant['token']
    try:
        if (grant.get('handbook', {}).get('version') != '0.7.0' or not grant.get('session_id') or not grant.get('session_hint')
                or (offer_note and not grant.get('note_hint'))):
            emit(id=grant['id'], error='external_console_0.7.0_required',
                 action='Check the Web version. Closing this request without connecting.')
            return 1
        if plan.get('session_id', grant['session_id']) != grant['session_id']:
            emit(id=grant['id'], error='session_mismatch')
            return 1
        if not task and grant.get('task_token'):
            task.update({k: plan[k] for k in ('client', 'host', 'account')},
                        task_token=grant['task_token'], session_id=grant['session_id'])
        emit(id=grant['id'], handbook=grant['handbook'], allowed=grant['allowed'], auto_approved=grant.get('auto_approved', False), review_url=origin + grant['review_url'],
             session_id=grant['session_id'], session_hint=grant['session_hint'])
        status = wait('pending')
        if status['state'] != 'approved':
            emit(state=status['state'])
            return 1
        emit(reader_url=origin + status['reader_url'], waiting_for='connect',
             broad_active=status.get('broad_active', False))
        if sys.stdin.readline().strip() != 'connect':
            return 1
        call({'op': 'connect'})
        status = wait('connecting')
        ready(status)
        emit(effective_user=status['effective_user'])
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
        emit(state=status['state'], cleanup=status.get('cleanup'))
        if offer_note and status.get('can_submit_note'):
            emit(waiting_for='host_note_or_skip', direct_note=status['direct_note'],
                 seconds_left=status['seconds_left'])
            line = sys.stdin.readline().strip()
            if line and line != 'skip':
                receipt = call(json.loads(line), '/host-note')
                emit(note_state=receipt['note_state'], note_uuid=receipt['note_uuid'],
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
        args = parser.parse_args()
        sys.exit(run(plan=json.loads(sys.stdin.readline()), **vars(args)))
    except (Exception, KeyboardInterrupt) as error:
        emit(error=type(error).__name__, http_status=error.code if isinstance(error, HTTPError) else None,
             action='Check the river and review page. Do not replay.')
        sys.exit(1)
