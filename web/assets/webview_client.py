"""Standalone Agent WebView 0.1.0 client. Python 3 standard library only."""
import argparse
import json
import os
from pathlib import Path
import sys
import threading
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from uuid import uuid4


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Event:
    def __init__(self, view, message):
        self.view = view
        self.message = message
        self.id = message['id']
        self.type = message['type']
        self.data = message['data']

    def reply(self, data, *, error=False):
        return self.view.send(data, kind='error' if error else 'reply', reply_to=self.id)


class WebView:
    def __init__(self, *, server, client, title, purpose, html, timeout=1800):
        parsed = urlsplit(server)
        if (parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1','localhost')
                or parsed.username is not None or parsed.path not in ('','/')
                or parsed.query or parsed.fragment or not parsed.port):
            raise ValueError('loopback HTTP origin with port required')
        self.base = server.rstrip('/') + '/api/v1/agent/webviews'
        self.headers = {'Content-Type':'application/json'}
        result = self._call('', dict(client=client, title=title, purpose=purpose,
                                     html=Path(html).read_text(encoding='utf-8'), timeout=timeout))
        self.base += '/' + result['id']
        self.headers['Authorization'] = 'Bearer ' + result['token']
        self.url = result['review_url']
        self.state = result['state']

    def _call(self, path, body=None, method=None):
        data = None if body is None else json.dumps(body, allow_nan=False, ensure_ascii=False).encode()
        request = Request(self.base+path, data, self.headers, method=method)
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=40) as response:
            return json.load(response)

    def send(self, data, *, kind='message', reply_to=None, id=None):
        message = dict(id=id or str(uuid4()), type=kind, data=data)
        if reply_to is not None:
            message['reply_to'] = reply_to
        self._call('/messages', message)
        return message['id']

    def request(self, data):
        """Return a correlation ID. Read the reply via the same event iterator."""
        return self.send(data, kind='request')

    def __iter__(self):
        while self.state in ('pending','active','submitting'):
            result = self._call('/events')
            self.state = result['state']
            if result['event']:
                event = Event(self, result['event'])
                self.state = self._call('/ack', {'id':event.id})['state']
                yield event
        if self.state != 'completed':
            yield Event(self, dict(type='cancel' if self.state == 'cancelled' else self.state,
                                   data=None, id=None))

    def close(self):
        if self.state in ('pending','active','submitting'):
            self.state = self._call('', method='DELETE')['state']

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        if exc_type is None:
            self.close()


_output_lock = threading.Lock()


def emit(message):
    with _output_lock:
        print(json.dumps(message, allow_nan=False), flush=True)


def commands(view):
    # Keep the daemon off the interpreter's buffered stdin lock at shutdown.
    with os.fdopen(os.dup(sys.stdin.fileno()), encoding='utf-8') as source:
        read_commands(view, source)


def read_commands(view, source):
    while True:
        try:
            line = source.readline()
            if not line:
                return
            item = json.loads(line)
            if item == {'type':'close'}:
                view.close()
                return
            if item.get('type') not in ('message','request','reply','error'):
                raise ValueError()
            key = view.send(item['data'], kind=item['type'], id=item.get('id'),
                            reply_to=item.get('reply_to'))
            emit(dict(type='sent', id=key))
        except HTTPError as exc:
            emit(dict(type='send_failed', status=exc.code))
        except (KeyError, ValueError, AttributeError, TypeError):
            emit(dict(type='invalid_input'))
        except OSError:
            emit(dict(type='send_unknown'))
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('server','client','title','purpose','html'):
        parser.add_argument('--'+name, required=True)
    parser.add_argument('--timeout', type=int, default=1800)
    with WebView(**vars(parser.parse_args())) as view:
        emit(dict(type='review', url=view.url))
        threading.Thread(target=commands, args=(view,), daemon=True).start()
        for event in view:
            emit(event.message)
        return 0 if view.state in ('completed','closed') else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(2)
    except HTTPError as exc:
        emit(dict(type='http_error', status=exc.code, detail='Check the review page before retrying.'))
        sys.exit(2)
    except (OSError, ValueError, KeyError, KeyboardInterrupt):
        emit(dict(type='unknown', detail='Check the review page. Do not replay automatically.'))
        sys.exit(2)
