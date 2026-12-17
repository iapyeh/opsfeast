"""Optional Python 3.11+ loopback client for OpsFeast external Console 0.2.0."""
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


def run(guide, plan):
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

    grant = call(plan)
    endpoint += '/' + grant['id']
    headers['Authorization'] = 'Bearer ' + grant['token']
    try:
        emit(id=grant['id'], review_url=origin + grant['review_url'])
        status = wait('pending')
        if status['state'] != 'approved':
            emit(state=status['state'])
            return 1
        emit(reader_url=origin + status['reader_url'], waiting_for='connect')
        if sys.stdin.readline().strip() != 'connect':
            return 1
        call({'op': 'connect'})
        status = wait('connecting')
        ready(status)
        emit(effective_user=status['effective_user'])
        if plan['account'] == 'root' and status['effective_user'] != 'root':
            return 1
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
        emit(state=status['state'], cleanup=status.get('cleanup'))
        if status.get('reader_url') and status.get('cleanup') in (None, 'unknown'):
            raise RuntimeError('cleanup unknown')


if __name__ == '__main__':
    try:
        sys.exit(run(sys.argv[1], json.loads(sys.stdin.readline())))
    except (Exception, KeyboardInterrupt) as error:
        emit(error=type(error).__name__, http_status=error.code if isinstance(error, HTTPError) else None,
             action='Check the river and review page. Do not replay.')
        sys.exit(1)
