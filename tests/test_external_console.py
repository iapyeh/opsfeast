"""Real Web routes and records. Native local Bash only, no network or real sudo."""
import asyncio
from contextlib import contextmanager
from dataclasses import dataclass
import getpass
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_web_preview as fixtures

BASE = '/api/v1/agent/consoles'
PLAN = dict(client='example', purpose='verify', host='fixture', account='login',
            commands=['export EXAMPLE=hello', 'echo "$EXAMPLE"; echo warn >&2; false'])


@unittest.skipUnless(fixtures.WEB_AVAILABLE, 'Web requirements missing')
class ExternalConsoleTests(unittest.IsolatedAsyncioTestCase):
    setUp = fixtures.WebPreviewTests.setUp
    request = fixtures.WebPreviewTests.request

    async def asyncSetUp(self):
        from opsfeast import admin
        from opsfeast.web.app import create_app
        from opsfeast.web.external_console import Grant
        admin.configure(self.root, username='synthetic', password='fixture', expected_revision=0)
        self.app = create_app(self.root, agent_token='x'*32)
        self.records = self.app.state.console_records
        self.target = dict(hostname='synthetic.invalid', username=getpass.getuser(), hops=1, fingerprint='a')
        self.profile = SimpleNamespace(name='test', sessions=self)
        mock = patch.object(Grant, 'target', side_effect=lambda *a:(self.profile, self.target.copy()))
        mock.start()
        self.addCleanup(mock.stop)
        self.target_patch = mock
        self.life = self.app.router.lifespan_context(self.app)
        await self.life.__aenter__()
        self.addAsyncCleanup(self.life.__aexit__, None, None, None)
        self.agent = []
        _, headers, _ = await self.request('/api/v1/auth/login', 'POST', app=self.app,
            body=b'{"username":"synthetic","password":"fixture"}', headers=[(b'content-type', b'application/json')])
        self.human = [(b'cookie', headers[b'set-cookie'].split(b';')[0]), (b'x-opsfeast-review', b'1')]
        self.opened = 0

    @contextmanager
    def console(self, host, **kw):
        from sshscript import Session, Console
        self.opened += 1
        with Session() as session, Console(session, terminal=False, get_pty=True,
                stdout=kw['stdout'], stderr=kw['stderr']) as console:
            yield console

    async def api(self, url, body=None, headers=None, expected=200):
        status, _, raw = await self.request(url, 'GET' if body is None else 'POST',
            headers=[(b'content-type', b'application/json')] + (self.agent if headers is None else headers),
            app=self.app, body=json.dumps(body).encode())
        self.assertEqual(status, expected, raw)
        return json.loads(raw)

    async def create(self, plan=PLAN):
        created = await self.api(BASE, plan)
        self.path = BASE+'/'+created['id']
        self.review = self.path+'/review'
        self.agent = [(b'authorization', ('Bearer '+created['token']).encode())]
        self.assertNotIn(created['token'], created['review_url'])
        self.revision = (await self.api(self.review, headers=self.human))['target']['revision']
        self.accept = dict(op='approve', revision=self.revision)

    async def approve(self):
        data = await self.api(self.review, self.accept, self.human)
        self.sid = data['reader_url'].split('?')[0].split('/')[-1]
        self.assertEqual(data['state'], 'approved')
        self.assertEqual(self.opened, 0)

    async def wait(self, state):
        for _ in range(200):
            data = await self.api(self.path)
            if data['state'] == state:
                return data
            if data['state'] == 'failed':
                break
            await asyncio.sleep(.05)
        self.fail((data, [b['head'] for b in self.records.snapshot(self.sid)['blocks']]))

    async def test_bash_history_and_output(self):
        await self.create()
        await self.approve()
        await self.api(self.path, {'op':'connect'})
        await self.wait('ready')
        await self.api(self.path, {'op':'run','index':0,'command':'unexpected'}, expected=409)
        for index in range(2):
            await self.api(self.path, {'op':'run','index':index})
            await self.api(self.path, {'op':'run','index':index}, expected=409)
            data = await self.wait('ready')
        result = data['results'][1]
        self.assertEqual(result['exitcode'], 1)
        output = ''
        for key in ('stdout_block','stderr_block'):
            if result[key]:
                output += (await self.api(self.path+'/output/'+result[key]))['text']
        self.assertIn('hello', output)
        self.assertIn('warn', output)
        blocks = self.records.snapshot(self.sid)['blocks']
        self.assertEqual(len([b for b in blocks if b['kind']=='command']), 3)
        self.assertIn('exitcode=1', str(blocks))
        self.assertIn(self.sid, str(self.records.list_sessions('test / fixture')))
        await self.api(self.path+'/output/'+blocks[0]['id'], expected=403)
        await self.api(self.path, {'op':'close'})
        await self.api(self.path, {'op':'connect'}, expected=409)
        self.assertEqual(self.opened,1)

    async def test_authority_and_scope(self):
        await self.api(BASE, {**PLAN, 'commands':['echo x\ntrue']}, expected=422)
        await self.api(BASE, PLAN, [(b'origin', b'https://evil.invalid')], 403)
        await self.create()
        await self.api(self.path, headers=self.human, expected=401)
        await self.api(self.review, self.accept, expected=401)
        await self.api(self.review, self.accept, [(b'authorization',b'Bearer '+b'x'*32)], 401)
        await self.api(self.review, self.accept, self.human[:1], 403)
        await self.api(self.path, {'op':'connect'}, expected=409)
        self.target['fingerprint'] = 'changed'
        await self.api(self.review, self.accept, self.human, 409)
        await self.api(self.review, {'op':'deny'}, self.human)
        await self.api(self.review, self.accept, self.human, 409)
        self.assertEqual((await self.api(self.path))['state'], 'denied')
        self.assertEqual(self.opened,0)

    async def test_revocation_and_target_change(self):
        await self.create()
        await self.approve()
        await self.api(self.review, {'op':'revoke'}, self.human)
        await self.api(self.path, {'op':'connect'}, expected=409)
        previous = self.agent
        await self.create()
        await self.api(self.path, headers=previous, expected=401)
        await self.approve()
        self.target['hostname'] = 'changed.invalid'
        await self.api(self.path, {'op':'connect'})
        await self.wait('failed')
        self.assertEqual(self.opened,0)

    async def test_verified_root(self):
        @dataclass
        class Environment:
            host: str = 'fixture'
            effective_user: str = 'ops'
            identity_verified: bool = True

        @contextmanager
        def fake(host, **kw):
            env = Environment()
            def submit(source):
                self.assertIn('sudo', source)
                self.assertTrue(kw['switch_authorizer'](SimpleNamespace(
                    kind='sudo', username='root', environment=env)))
                env.effective_user = 'root'
                return SimpleNamespace(state='completed', result=None, error_type=None)
            yield SimpleNamespace(environments=[env], submit=submit, session_reuse='confirmed', prompt='fixture> ')
        self.console = fake
        self.target['username'] = 'ops'
        await self.create({**PLAN, 'account':'root'})
        await self.approve()
        await self.api(self.path, {'op':'connect'})
        self.assertEqual((await self.wait('ready'))['effective_user'], 'root')
        await self.api(self.review, {'op':'revoke'}, self.human)
        await self.api(self.path, {'op':'run','index':0}, expected=409)

    async def test_lease_expiry(self):
        await self.create()
        with patch('opsfeast.web.external_console.LEASE', .1):
            await self.approve()
        await self.wait('expired')
        await self.api(self.path, {'op':'connect'}, expected=409)
        self.assertEqual(self.opened, 0)

    async def test_record_failure_blocks_dispatch(self):
        await self.create()
        await self.approve()
        await self.api(self.path, {'op':'connect'})
        await self.wait('ready')
        original = self.records.add_block
        def fail_command(sid, body):
            if body['kind'] == 'command':
                raise OSError('fixture_disk_full')
            return original(sid, body)
        with patch.object(self.records, 'add_block', side_effect=fail_command):
            await self.api(self.path, {'op':'run','index':0})
            self.assertEqual((await self.wait('failed'))['results'], [])
        await self.api(self.path, {'op':'run','index':0}, expected=409)

    async def test_real_profile_review_without_connection(self):
        self.target_patch.stop()
        (self.root/'lab').mkdir()
        (self.root/'.opsfeast.yaml').write_text(json.dumps({
            'schema_version':2,'default_profile':'lab','profiles':{'lab':{'root':'lab'}}}))
        (self.root/'lab'/'hosts.yaml').write_text(
            'hosts:\n  fixture:\n    connection: {hostname: 192.0.2.1, user: operator, allow_agent: true}\n')
        await self.create()
        review = await self.api(self.review, headers=self.human)
        self.assertEqual(review['target']['login'], 'operator')
        self.assertEqual(review['target']['hostname'], '192.0.2.1')
        self.assertEqual(review['target']['profile'], 'lab')
        self.assertNotIn('hostname', str(await self.api(self.path)))
        await self.api(self.review, {'op':'deny'}, self.human)

    async def test_reusable_client_with_local_shell(self):
        import io
        from web.assets import console_client
        loop = asyncio.get_running_loop()
        events = []
        base = 'http://localhost:9999'

        # Adapt only the HTTP transport. Browser decisions use the isolated
        # administrator fixture, never an owner token or a real installation.
        async def request(req):
            path = req.full_url.removeprefix(base)
            headers = [(k.lower().encode(),v.encode()) for k,v in req.header_items()]
            code, _, body = await self.request(path, req.get_method(), app=self.app,
                                               body=req.data or b'', headers=headers)
            self.assertEqual(code,200,body)
            if path == BASE:
                response = json.loads(body)
                self.review = path+'/'+response['id']+'/review'
                review = await self.api(self.review, headers=self.human)
                self.accept = {'op':'approve','revision':review['target']['revision']}
                await self.approve()
            return io.BytesIO(body)

        def open_request(req, **kwargs):
            return asyncio.run_coroutine_threadsafe(request(req), loop).result(10)

        def emit(**event):
            events.append(event)

        plan = {**PLAN, 'commands':['printf client-ok']}
        with patch.object(console_client, 'build_opener', return_value=SimpleNamespace(open=open_request)), \
                patch.object(console_client, 'emit', side_effect=emit), \
                patch.object(console_client.sys, 'stdin', io.StringIO('connect\n')):
            code = await asyncio.to_thread(console_client.run, base+'/assets/agent.md', plan)
        self.assertEqual(code,0,events)
        self.assertIn('review_url',events[0])
        self.assertIn('reader_url',events[1])
        self.assertIn('client-ok',str(events))
        self.assertNotIn('Bearer',str(events))
        self.assertEqual(events[-1]['state'],'closed')
