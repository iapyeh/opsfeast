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
        created = await self.api(BASE, plan, headers=[])
        self.path = BASE+'/'+created['id']
        self.review = self.path+'/review'
        self.agent = [(b'authorization', ('Bearer '+created['token']).encode())]
        self.assertNotIn(created['token'], created['review_url'])
        self.revision = (await self.api(self.review, headers=self.human))['target']['revision']
        self.accept = dict(op='approve', revision=self.revision, lease_seconds=28800)
        return created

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

    @contextmanager
    def connect(self, host):
        from sshscript import Session
        self.opened += 1
        from contextlib import closing
        with closing(Session()) as session:
            yield SimpleNamespace(session=session)

    def file_plan(self, direction='download', data=b''):
        import hashlib
        spec = dict(direction=direction, path=str(self.root.resolve() / "file ' ; $ 中文"))
        if direction == 'download':
            spec.update(max_bytes=4194304)
        else:
            spec.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        return {k:v for k,v in dict(PLAN, transfer=spec).items() if k != 'commands'}

    async def test_file_boundaries(self):
        plan = self.file_plan()
        for extra in [dict(account='root'), dict(commands=['true']),
                      *[dict(transfer={**plan['transfer'], **fields}) for fields in (
                          dict(max_bytes=True), dict(max_bytes=4194305), dict(path='../x'),
                          dict(path='/a/../b'), dict(path='/a//b'), dict(direction='put'))]]:
            await self.api(BASE, {**plan, **extra}, expected=422)
        created = await self.create(plan)
        self.assertEqual(created['handbook'], await self.api(BASE+'/capabilities', headers=[]))
        self.assertEqual(created['allowed'], ['close'])
        self.assertEqual(created['authorization']['operation'], 'download')
        await self.api(self.path+'/transfer', {}, expected=409)
        await self.api(self.review, dict(self.accept, broad=True), self.human, 403)
        await self.approve()
        await self.api(self.path+'/transfer', {}, headers=[], expected=401)
        await self.api(self.path, {'op':'connect'})
        self.assertIn('download', (await self.wait('ready'))['allowed'])
        await self.api(self.path, {'op':'run','index':0}, expected=409)
        await self.api(self.path+'/transfer', {'path':'/other'}, expected=422)
        await self.api(self.review, {'op':'revoke'}, self.human)
        await self.api(self.path+'/transfer', {}, expected=409)
        await self.api(self.path+'/receive', {}, expected=409)

    async def test_file_revocation_discards_download(self):
        from pathlib import Path
        plan = self.file_plan()
        Path(plan['transfer']['path']).write_bytes(b'')
        await self.create(plan)
        await self.approve()
        await self.api(self.path, {'op':'connect'})
        await self.wait('ready')
        await self.api(self.path+'/transfer', {})
        self.assertIn('receive', (await self.wait('ready'))['allowed'])
        await self.api(self.review, {'op':'revoke'}, self.human)
        await self.api(self.path+'/receive', {}, expected=409)
        self.assertEqual((await self.api(self.path))['allowed'], [])

    async def test_file_roundtrip(self):
        import base64
        from pathlib import Path
        data = b'not-in-river\x00\xff\n'
        encoded = base64.b64encode(data).decode()
        plan = self.file_plan('upload', data)
        created = await self.create(plan)
        await self.approve()
        await self.api(self.path, {'op':'connect'})
        self.assertIn('upload', (await self.wait('ready'))['allowed'])
        for wrong in ('!', 'YWJj'):
            await self.api(self.path+'/transfer', dict(data=wrong), expected=422)
        await self.api(self.path+'/transfer', dict(data=encoded))
        await self.api(self.path+'/transfer', dict(data=encoded), expected=409)
        status = await self.wait('ready')
        self.assertEqual(status['results'][0]['size'], len(data))
        self.assertEqual(Path(plan['transfer']['path']).read_bytes(), data)
        await self.close_and_wait()
        self.opened = 0
        await self.create(dict(self.file_plan(), session_id=created['session_id']))
        await self.approve()
        await self.api(self.path, {'op':'connect'})
        await self.wait('ready')
        await self.api(self.path+'/transfer', {})
        status = await self.wait('ready')
        self.assertIn('receive', status['allowed'])
        self.assertNotIn(encoded, str(status))
        await self.api(self.path+'/receive', {}, headers=[], expected=401)
        self.assertEqual(await self.api(self.path+'/receive', {}), dict(data=encoded))
        await self.api(self.path+'/receive', {}, expected=409)
        await self.close_and_wait()
        history = str(self.records.snapshot(self.sid))
        for private in ('not-in-river', encoded, created['token']):
            self.assertNotIn(private, history)
        self.assertIn(plan['transfer']['sha256'], history)

    async def test_file_no_clobber_links_or_oversize(self):
        from pathlib import Path
        from opsfeast.web.console_files import execute
        from sshscript import Session
        path = Path(self.file_plan()['transfer']['path'])
        path.write_bytes(b'keep')
        from contextlib import closing
        with closing(Session()) as local:
            for spec in (self.file_plan('upload')['transfer'],
                         dict(self.file_plan()['transfer'], max_bytes=3)):
                with self.assertRaises(Exception):
                    execute(local, spec, b'')
            self.assertEqual(path.read_bytes(), b'keep')
            alias = path.with_name('link')
            alias.symlink_to(path)
            with self.assertRaises(Exception):
                execute(local, dict(self.file_plan()['transfer'], path=str(alias)), b'')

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

    async def test_project_label_cannot_bypass_review(self):
        await self.api(BASE, {**PLAN, 'project': True}, expected=422)
        await self.create({**PLAN, 'client': 'OpsFeast project Agent'})
        self.assertEqual((await self.api(self.path))['state'], 'pending')
        await self.api(self.path, {'op': 'connect'}, expected=409)
        self.assertEqual(self.opened, 0)
        await self.api(self.review, {'op': 'deny'}, self.human)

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

    async def test_authorization_snapshot_lifetime_and_privacy(self):
        from datetime import datetime
        with patch('opsfeast.web.external_console.time') as clock:
            clock.monotonic.return_value = 0
            first = await self.create()
            pending = first['authorization']
            self.assertEqual(pending['approval'], 'none')
            self.assertIsNone(pending['lease'])
            self.assertEqual(pending['review']['seconds_left'], 1800)
            self.assertEqual(pending['host_note'], 'unavailable')
            self.accept.update(broad=True, direct_note=True)
            await self.approve()
            status = await self.api(self.path)
            auth = status['authorization']
            self.assertEqual(auth['approval'], 'broad')
            self.assertEqual(auth['scope'], dict(client='example', profile='test', host='fixture', account='login'))
            self.assertEqual(auth['next_commands'], 'automatic_with_task_token')
            self.assertEqual(auth['next_transfer'], 'human_review')
            self.assertEqual(auth['host_note'], 'direct')
            self.assertNotIn('host_note', auth['allowed_now'])
            self.assertEqual(auth['lease'], auth['broad'])
            self.assertEqual(auth['lease']['seconds_left'], 28800)
            self.assertIsNotNone(datetime.fromisoformat(auth['lease']['expires_at']).tzinfo)
            self.assertIn('No new human click', str(auth['summary']))
            for private in (first['token'], first['task_token'], PLAN['commands'][0], 'fingerprint'):
                self.assertNotIn(private, str(auth))
            clock.monotonic.return_value = 100
            await self.close_and_wait()
            later = (await self.api(self.path))['authorization']
            self.assertEqual(later['broad']['seconds_left'], 28700)
            self.assertEqual(later['broad']['expires_at'], auth['broad']['expires_at'])
            self.assertEqual(later['host_note'], 'unavailable')
            await self.api(self.review, {'op':'revoke'}, self.human)
            revoked = (await self.api(self.path))['authorization']
            self.assertIsNone(revoked['broad'])
            self.assertEqual(revoked['next_commands'], 'human_review')
            self.assertEqual(self.opened, 0)

    async def test_purpose_required_on_every_plan_and_shown_to_reviewer(self):
        for plan in [PLAN, self.file_plan(), dict(PLAN, session_id='00000000-0000-0000-0000-000000000001')]:
            missing = {k:v for k,v in plan.items() if k != 'purpose'}
            for fields in [{}, *[dict(purpose=v) for v in ('', None, '  ', 'a\nb', '查'*134)]]:
                error = await self.api(BASE, {**missing, **fields}, expected=422)
                self.assertEqual(error['detail'], 'invalid_purpose')
        purpose = '查'*133 + 'x'
        grant = await self.create(dict(PLAN, purpose=purpose))
        self.assertIn('purpose', str(grant['handbook']['rules']))
        rows = (await self.api(BASE, headers=self.human))['requests']
        self.assertEqual([row['purpose'] for row in rows], [purpose])
        self.assertEqual((await self.api(self.review, headers=self.human))['plan']['purpose'], purpose)
        await self.api(BASE, headers=[], expected=401)
        self.assertEqual(self.opened, 0)

    async def test_client_prompts_for_missing_purpose_before_submission(self):
        import io
        from web.assets import console_client
        plan = {k:v for k,v in PLAN.items() if k != 'purpose'}
        with patch.object(console_client, 'run_plan', return_value=0) as submit, \
                patch.object(console_client, 'emit') as emit, \
                patch.object(console_client.sys, 'stdin', io.StringIO('done\n')):
            self.assertEqual(console_client.run('guide', plan), 1)
            submit.assert_not_called()
            self.assertEqual(emit.call_args.kwargs['waiting_for'], 'purpose')
            lines = 'connect\n{"purpose":"核對空間以確認能否備份"}\n'
            with patch.object(console_client.sys, 'stdin', io.StringIO(lines)):
                self.assertEqual(console_client.run('guide', plan), 0)
            self.assertEqual(submit.call_args.args[1]['purpose'], '核對空間以確認能否備份')

    async def test_requester_attribution_and_history(self):
        plan = dict(PLAN, client='Example Agent / Lab project', purpose='Check space before backup')
        await self.api(BASE, dict(plan, source_ip='192.0.2.2'), expected=422)
        await self.api(BASE, dict(plan, client=' / Lab project'), expected=422)
        first = await self.api(BASE, plan, headers=[(b'x-forwarded-for', b'192.0.2.10'),
                                                   (b'forwarded', b'for=192.0.2.11')])
        self.path = BASE + '/' + first['id']
        self.agent = [(b'authorization', ('Bearer '+first['token']).encode())]
        self.review = self.path + '/review'
        review = await self.api(self.review, headers=self.human)
        who = dict(agent='Example Agent', project='Lab project', source_ip='127.0.0.1')
        self.assertEqual(review['requester'], who)
        self.assertEqual((await self.api(BASE, headers=self.human))['requests'][0]['requester'], who)
        self.accept = dict(op='approve', revision=review['target']['revision'], lease_seconds=28800)
        await self.approve()
        await self.close_and_wait()
        block = self.records.snapshot(self.sid)['blocks'][0]
        expected = dict(**who, purpose=plan['purpose'], grant_id=first['id'])
        self.assertEqual(block['external_request'], expected)
        self.assertEqual(json.loads(block['head'])['source_ip'], who['source_ip'])
        self.assertEqual(self.records.events(self.sid, 0)[0]['block']['external_request'], expected)
        second = await self.create(dict(plan, session_id=self.sid, purpose='Check backup size'))
        await self.approve()
        await self.close_and_wait()
        self.assertEqual(self.records.snapshot(self.sid)['session']['external_request']['grant_id'], second['id'])
        old = self.records.snapshot(self.sid, block_id=block['id'])['session']
        self.assertEqual(old['external_request'], expected)
        history = self.records.list_sessions('test / fixture')['sessions']
        self.assertEqual([row['purpose'] for row in history], ['Check backup size'])
        self.assertNotIn('export EXAMPLE', str(history))
        self.assertNotIn(first['token'], str(history))

    async def test_lease_expiry(self):
        with patch('opsfeast.web.external_console.time') as clock:
            clock.monotonic.return_value = 0
            await self.create()
            clock.monotonic.return_value = 1800
            await self.api(self.review, self.accept, self.human, 409)
            self.assertEqual((await self.api(self.path))['expired_by'], 'review')
            for length in (1800, 3600, 14400, 28800, 86400):
                await self.create()
                self.accept['lease_seconds'] = length
                await self.approve()
                self.assertEqual((await self.api(self.path))['seconds_left'], length)
                clock.monotonic.return_value += length
                self.assertEqual((await self.api(self.path))['expired_by'], 'lease')
                await self.api(self.path, {'op':'connect'}, expected=409)
        self.assertEqual(self.opened, 0)

    async def test_invalid_duration(self):
        await self.create()
        await self.api(self.review, {'op':'approve','revision':self.revision}, self.human, 409)
        for value in (900, 0, True, 3600.0, '3600', 86401):
            await self.api(self.review, dict(self.accept, lease_seconds=value), self.human, 422)
        await self.api(BASE, dict(PLAN, lease_seconds=86400), expected=422)
        self.assertEqual((await self.api(self.path))['state'], 'pending')

    async def test_idle_restarts_on_completion_only(self):
        with patch('opsfeast.web.external_console.time') as clock:
            clock.monotonic.return_value = 0
            await self.create()
            await self.approve()
            await self.api(self.path, {'op':'connect'})
            ready = await self.wait('ready')
            self.assertEqual(ready['seconds_left'], 1800)
            self.assertEqual(ready['authorization']['idle']['seconds_left'], 1800)
            self.assertEqual(ready['authorization']['lease']['seconds_left'], 28800)
            clock.monotonic.return_value = 1799
            self.assertEqual((await self.api(self.path))['seconds_left'], 1)
            running = await self.api(self.path, {'op':'run','index':0})
            self.assertEqual(running['seconds_left'], 28800 - 1799)
            ready = await self.wait('ready')
            self.assertEqual(ready['seconds_left'], 1800)
            self.assertEqual(ready['authorization']['idle']['seconds_left'], 1800)
            self.assertEqual(ready['authorization']['lease']['seconds_left'], 28800 - 1799)
            clock.monotonic.return_value += 1799
            self.assertEqual((await self.api(self.path))['seconds_left'], 1)
            clock.monotonic.return_value += 1
            self.assertEqual((await self.api(self.path))['expired_by'], 'idle')
            await self.api(self.path, {'op':'run','index':1}, expected=409)

    async def test_activity_cannot_extend_maximum(self):
        with patch('opsfeast.web.external_console.time') as clock:
            clock.monotonic.return_value = 0
            await self.create()
            self.accept['lease_seconds'] = 1800
            await self.approve()
            auth = self.records.snapshot(self.sid)['blocks'][0]
            self.assertEqual(json.loads(auth['head'])['lease_seconds'], 1800)
            await self.api(self.path, {'op':'connect'})
            await self.wait('ready')
            clock.monotonic.return_value = 1799
            await self.api(self.path, {'op':'run','index':0})
            self.assertEqual((await self.wait('ready'))['seconds_left'], 1)
            clock.monotonic.return_value = 1800
            self.assertEqual((await self.api(self.path))['expired_by'], 'lease')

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

    def note_profile(self):
        (self.root/'test').mkdir()
        (self.root/'.opsfeast.yaml').write_text(json.dumps({
            'schema_version':2,'default_profile':'test','profiles':{'test':{'root':'test'}}}))
        (self.root/'test'/'hosts.yaml').write_text(
            'hosts:\n  fixture:\n    connection: {local: true}\n')

    async def note_grant(self, **options):
        self.note_profile()
        created = await self.create(dict(PLAN, commands=['printf observed']))
        self.note_path = self.path + '/host-note'
        self.note = dict(title='Observation', content='Synthetic result')
        await self.api(self.note_path, self.note, expected=409)
        await self.api(self.review, dict(self.accept, direct_note=1), self.human, 422)
        self.accept.update(options)
        await self.approve()
        await self.api(self.path, {'op':'connect'})
        await self.wait('ready')
        await self.api(self.path, {'op':'run','index':0})
        await self.wait('ready')
        await self.api(self.note_path, self.note, expected=409)
        await self.close_and_wait()
        self.assertTrue((await self.api(self.path))['can_submit_note'])
        await self.api(self.note_path, self.note, [(b'authorization', b'Bearer '+created['task_token'].encode())],401)
        await self.api(self.note_path, dict(self.note, host_id='elsewhere'), expected=422)
        await self.api(self.note_path, dict(self.note, source='user'), expected=422)
        await self.api(self.note_path, dict(self.note, content=' '), expected=422)

    def saved_notes(self):
        from opsfeast.host_notes import inspect
        return inspect(self.root, profile='test', host_id='fixture')['notes']

    async def test_note_review_edit_and_private_receipt(self):
        await self.note_grant(broad=True)
        status = await self.api(self.note_path, self.note)
        self.assertEqual(status['note_state'], 'pending')
        self.assertIsNotNone(status['authorization']['note_review'])
        self.assertEqual(status['authorization']['host_note'], 'unavailable')
        self.assertNotIn('draft', status)
        self.assertEqual(self.saved_notes(), [])
        self.assertEqual((await self.api(BASE, headers=self.human))['requests'][0]['note_state'], 'pending')
        self.assertEqual((await self.api(self.review, headers=self.human))['draft'], self.note)
        await self.api(self.note_path, self.note, expected=409)
        edit = dict(op='save_note', title='Verified', content='private edits')
        await self.api(self.review, edit, expected=401)
        await self.api(self.review, edit, self.human[:1], 403)
        await self.api(self.review, edit, self.human)
        await self.api(self.review, edit, self.human, 409)
        status = await self.api(self.path)
        self.assertNotIn('private edits', str(status))
        saved, = self.saved_notes()
        self.assertEqual(saved['uuid'], status['note_uuid'])
        self.assertEqual(saved['title'], 'Verified')
        self.assertEqual(saved['source'], 'console')
        for text in ('example', self.sid, status['id'], 'private edits'):
            self.assertIn(text, saved['content'])

    async def test_direct_note_scope_and_single_write(self):
        await self.api(BASE, dict(PLAN, direct_note=True), expected=422)
        await self.note_grant(direct_note=True)
        auth = (await self.api(self.path))['authorization']
        self.assertEqual(auth['host_note'], 'direct')
        self.assertIn('host_note', auth['allowed_now'])
        self.assertLessEqual(auth['post_close']['seconds_left'], 300)
        self.target['fingerprint'] = 'changed'
        await self.api(self.note_path, self.note, expected=409)
        self.assertEqual(self.saved_notes(), [])
        self.target['fingerprint'] = 'a'
        status = await self.api(self.note_path, self.note)
        self.assertEqual(status['note_state'], 'saved')
        self.assertEqual(status['authorization']['host_note'], 'unavailable')
        await self.api(self.note_path, self.note, expected=409)
        self.assertEqual([n['uuid'] for n in self.saved_notes()], [status['note_uuid']])

    async def test_reject_note_after_close(self):
        await self.note_grant()
        await self.api(self.note_path, self.note)
        result = await self.api(self.review, dict(op='reject_note'), self.human)
        self.assertEqual(result['note_state'], 'rejected')
        await self.api(self.note_path, self.note, expected=409)
        self.assertEqual(self.saved_notes(), [])

    async def test_revoke_direct_note_after_close(self):
        await self.note_grant(direct_note=True)
        await self.api(self.review, dict(op='revoke'), self.human)
        await self.api(self.note_path, self.note, expected=409)
        self.assertEqual(self.saved_notes(), [])

    async def test_pending_note_expires_without_extending_output(self):
        await self.note_grant()
        await self.api(self.note_path, self.note)
        import time
        now = time.monotonic()
        with patch('opsfeast.web.external_console.time') as clock:
            clock.monotonic.return_value = now + 310
            status = await self.api(self.path)
            self.assertEqual(status['seconds_left'], 0)
            self.assertEqual(status['note_state'], 'pending')
            clock.monotonic.return_value = now + 1801
            self.assertEqual((await self.api(self.path))['note_state'], 'expired')
            await self.api(self.review, dict(self.note, op='save_note'), self.human, 409)
        self.assertEqual(self.saved_notes(), [])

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
        await self.exercise_client(False)

    async def test_broad_client_keeps_token_private_across_plans(self):
        await self.exercise_client(True)

    async def test_client_files(self):
        src, dest = self.root/'source', self.root/'received'
        src.write_bytes(bytes(range(256)) * 16384)
        await self.exercise_client(False, self.file_plan('upload', src.read_bytes()), upload=str(src))
        self.opened = 0
        await self.exercise_client(False, self.file_plan(), download=str(dest))
        self.assertEqual(src.read_bytes(), dest.read_bytes())

    async def exercise_client(self, broad, file_plan=None, **options):
        import io
        from web.assets import console_client
        loop = asyncio.get_running_loop()
        events = []
        private = []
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
                private.append(response['token'])
                if response['auto_approved']:
                    self.assertTrue(broad)
                    return io.BytesIO(body)
                private.append(response['task_token'])
                self.review = path+'/'+response['id']+'/review'
                review = await self.api(self.review, headers=self.human)
                self.accept = {'op':'approve','revision':review['target']['revision'], 'lease_seconds':28800, 'broad':broad, 'direct_note':broad}
                await self.approve()
            return io.BytesIO(body)

        def open_request(req, **kwargs):
            return asyncio.run_coroutine_threadsafe(request(req), loop).result(10)

        def emit(**event):
            events.append(event)

        plan = file_plan or {**PLAN, 'commands':['printf client-ok']}
        lines = 'status\nconnect\n' if broad else 'status\nconnect --note\n'
        if not broad:
            lines += 'status\n' + json.dumps(dict(title='Note', content='Observed')) + '\n'
        if broad:
            lines += 'status\n{"purpose":"next","commands":["printf followup-ok"]}\nconnect\nstatus\ndone\n'
        with patch.object(console_client, 'build_opener', return_value=SimpleNamespace(open=open_request)), \
                patch.object(console_client, 'emit', side_effect=emit), \
                patch.object(console_client.sys, 'stdin', io.StringIO(lines)):
            code = await asyncio.to_thread(console_client.run, base+'/assets/agent.md', plan, **options)
        self.assertEqual(code,0,events)
        self.assertIn('review_url',events[0])
        self.assertEqual(events[0]['purpose'], plan['purpose'])
        self.assertEqual(events[0]['session_id'], self.sid)
        self.assertIn('session_id', events[0]['session_hint'])
        self.assertIn('reader_url',events[1])
        self.assertEqual(events[1]['authorization']['host_note'], 'direct' if broad else 'review')
        self.assertEqual(events[1]['authorization']['approval'], 'broad' if broad else 'manual')
        self.assertEqual(events[2]['waiting_for'], 'connect')
        self.assertEqual(events[2]['authorization']['allowed_now'], ['close','connect'])
        self.assertIn('files', events[0]['handbook']['skills'])
        if file_plan:
            self.assertTrue(any(e.get('verified') for e in events))
            self.assertNotIn('AAECAwQFBgc', str(events))
        else:
            self.assertIn('client-ok',str(events))
        self.assertNotIn('Bearer',str(events))
        for credential in private:
            self.assertNotIn(credential, str(events))
        if broad:
            self.assertIn('followup-ok', str(events))
            approvals = [e['authorization'] for e in events if 'reader_url' in e]
            self.assertEqual([a['host_note'] for a in approvals], ['direct', 'review'])
            self.assertEqual(events[-1]['authorization']['grant_id'], approvals[0]['grant_id'])
            self.assertEqual([e['auto_approved'] for e in events if 'id' in e], [False, True])
            self.assertEqual(self.opened, 2)
            self.assertEqual(events[-1]['waiting_for'], 'next_plan_or_done')
        else:
            self.assertEqual(events[-2]['waiting_for'],'host_note_or_skip')
            self.assertEqual(events[-1]['note_state'],'pending')

    async def close_and_wait(self):
        await self.api(self.path, {'op':'close'})
        for _ in range(200):
            if (await self.api(self.path))['cleanup']:
                return
            await asyncio.sleep(.025)
        self.fail('missing cleanup')

    async def test_followup_preserves_river_but_never_grant_or_output(self):
        first = await self.create(dict(PLAN, commands=['printf first']))
        self.assertIn('session_id', first['session_hint'])
        self.assertNotEqual(first['id'], first['session_id'])
        self.assertFalse(self.records.list_sessions('test / fixture')['sessions'])
        await self.approve()
        sid = self.sid
        self.assertEqual(first['session_id'], sid)
        async def run():
            await self.api(self.path, {'op':'connect'})
            await self.wait('ready')
            await self.api(self.path, {'op':'run','index':0})
            return (await self.wait('ready'))['results'][0]['stdout_block']
        old_block = await run()
        old_path, old_token = self.path, self.agent
        await self.close_and_wait()
        before = self.records.snapshot(sid)
        second = await self.create(dict(PLAN, session_id=sid, purpose='Next step', commands=['printf second']))
        self.assertEqual(second['session_id'], sid)
        self.assertNotEqual(first['id'], second['id'])
        self.assertNotEqual(old_token, self.agent)
        self.assertEqual(self.records.snapshot(sid), before)
        status = await self.api(self.path)
        self.assertEqual(status['session_id'], sid)
        self.assertEqual(status['results'], [])
        self.assertNotIn('reader_url', status)
        await self.api(self.path, {'op':'connect'}, expected=409)
        await self.api(self.path, headers=old_token, expected=401)
        approved = await self.api(self.review, self.accept, self.human)
        self.assertIn('/console/'+sid+'?', approved['reader_url'])
        new_block = await run()
        await self.api(self.path+'/output/'+old_block, expected=403)
        await self.api(old_path+'/output/'+new_block, headers=old_token, expected=403)
        self.assertIn('second', (await self.api(self.path+'/output/'+new_block))['text'])
        await self.close_and_wait()
        after = self.records.snapshot(sid)
        self.assertEqual(after['blocks'][:len(before['blocks'])], before['blocks'])
        self.assertEqual(len(self.records.list_sessions('test / fixture')['sessions']), 1)
        approvals = [json.loads(b['head'])['grant'] for b in after['blocks'] if b['kind']=='authorization']
        self.assertEqual(approvals, [first['id'], second['id']])
        self.assertEqual(self.opened, 2)

    async def test_reject_foreign_missing_or_busy_sessions(self):
        import uuid
        for invalid in (True, None, 'not-a-uuid', '../host', {}):
            await self.api(BASE, dict(PLAN, session_id=invalid), expected=422)
        await self.create()
        await self.approve()
        sid = self.sid
        async def reject(reason, **changes):
            result = await self.api(BASE, {**PLAN, 'session_id':sid, **changes}, headers=[])
            review = BASE+'/'+result['id']+'/review'
            data = await self.api(review, headers=self.human)
            self.assertIsNone(data['target'])
            self.assertEqual(data['review_issue'], reason)
            await self.api(review, self.accept, self.human, 409)
            await self.api(review, {'op':'deny'}, self.human)
        await reject('external_task_busy')
        await self.close_and_wait()
        before = self.records.snapshot(sid)
        other = str(uuid.uuid4())
        self.records.create(dict(session_id=other, host_id='test / fixture',
                                 title='External Agent · example', work_id=None))
        for change in ({'client':'another'}, {'host':'another'}, {'session_id':other},
                       {'session_id':str(uuid.uuid4())}):
            await reject('external_task_unavailable', **change)
        self.profile.name = 'different'
        await reject('external_task_unavailable')
        self.assertEqual(before, self.records.snapshot(sid))
        self.assertEqual(self.opened, 0)

    async def test_stale_continuation_requires_another_review(self):
        await self.create()
        await self.approve()
        await self.close_and_wait()
        plan = dict(PLAN, session_id=self.sid)
        await self.create(plan)
        stale_review, stale_body = self.review, self.accept
        await self.create(plan)
        await self.approve()
        await self.close_and_wait()
        await self.api(stale_review, stale_body, self.human, 409)
        self.assertEqual((await self.api(stale_review, headers=self.human))['state'], 'pending')
        self.assertEqual(self.opened, 0)

    async def test_client_refuses_version_or_record_mismatch_before_review(self):
        import io
        from web.assets import console_client
        base = 'http://localhost:9999'
        for extra in ({}, {'session_id':'different', 'session_hint':'keep'},
                      {'session_id':'00000000-0000-0000-0000-000000000001', 'session_hint':'keep'}):
            calls, events = [], []
            def open_request(req, **kwargs):
                calls.append(json.loads(req.data))
                if len(calls) == 1:
                    return io.BytesIO(json.dumps(dict(id='request', token='private-token',
                                                      review_url='/review', **extra)).encode())
                return io.BytesIO(b'{"state":"closed"}')
            plan = dict(PLAN, session_id='00000000-0000-0000-0000-000000000001')
            with patch.object(console_client, 'build_opener', return_value=SimpleNamespace(open=open_request)), \
                    patch.object(console_client, 'emit', side_effect=lambda **e: events.append(e)):
                self.assertEqual(console_client.run(base+'/assets/agent.md', plan,
                    offer_note=extra.get('session_id') == plan['session_id']), 1)
            self.assertEqual(calls, [plan, {'op':'close'}])
            self.assertNotIn('private-token', str(events))
            self.assertIn('error', events[0])

    async def test_broad_is_human_only_and_optional(self):
        await self.api(BASE, dict(PLAN, broad=True), expected=422)
        first = await self.create()
        await self.api(self.review, dict(self.accept, broad=True), expected=401)
        await self.api(self.review, dict(self.accept, broad=1), self.human, 422)
        await self.approve()
        await self.close_and_wait()
        header = [(b'authorization', b'Bearer '+first['task_token'].encode())]
        await self.api(BASE, dict(PLAN, session_id=self.sid), header, 403)
        self.assertEqual(self.opened, 0)

    async def test_broad_followup_token_scope_audit_and_revoke(self):
        first = await self.create()
        self.accept.update(broad=True, direct_note=True)
        await self.approve()
        original = self.review
        await self.close_and_wait()
        header = [(b'authorization', b'Bearer '+first['task_token'].encode())]
        followup = dict(PLAN, session_id=self.sid, purpose='more', commands=['printf next'])
        await self.api(BASE, dict(self.file_plan(), session_id=self.sid), header, 403)
        listing = await self.api(BASE, headers=self.human)
        self.assertTrue(listing['requests'][0]['broad_active'])
        self.assertNotIn(first['task_token'], str(listing))
        await self.api(BASE, followup, self.agent, 403)
        await self.api(self.path, headers=header, expected=401)
        for changes in ({'host':'elsewhere'}, {'account':'root'}, {'client':'other'},
                        {'session_id':'00000000-0000-0000-0000-000000000009'}):
            bad = {**followup, **changes}
            await self.api(BASE, bad, header, 403 if 'session_id' in changes or 'account' in changes else 409)
        self.target['fingerprint'] = 'different'
        await self.api(BASE, followup, header, 403)
        self.target['fingerprint'] = 'a'
        pending = await self.api(BASE, followup, [])
        self.assertFalse(pending['auto_approved'])
        detail = await self.api(BASE+'/'+pending['id']+'/review', headers=self.human)
        self.assertEqual(detail['review_reason'],'missing_task_credential')
        await self.api(BASE+'/'+pending['id']+'/review', {'op':'deny'}, self.human)
        second = await self.api(BASE, followup, header)
        self.assertTrue(second['auto_approved'])
        self.assertNotIn('task_token', second)
        self.path = BASE+'/'+second['id']
        self.agent = [(b'authorization', b'Bearer '+second['token'].encode())]
        status = await self.api(self.path)
        self.assertEqual(status['state'], 'approved')
        self.assertEqual(status['broad_source'], first['id'])
        self.assertFalse(status['direct_note'])
        self.assertEqual(status['authorization']['host_note'], 'review')
        self.assertEqual(status['authorization']['approval'], 'automatic')
        self.assertEqual(self.opened, 0)
        await self.api(BASE, followup, header, 409)
        snapshot = self.records.snapshot(self.sid)
        decisions = [json.loads(b['head'])['approval'] for b in snapshot['blocks'] if b['kind']=='authorization']
        self.assertEqual(decisions, ['broad', 'automatic'])
        for token in (first['task_token'], first['token'], second['token']):
            self.assertNotIn(token, str(snapshot))
        await self.api(original, {'op':'revoke'}, self.human)
        self.assertEqual((await self.api(self.path))['state'], 'revoked')
        await self.api(self.path, {'op':'connect'}, expected=409)
        await self.api(BASE, followup, header, 403)
        self.assertEqual((await self.api(BASE, headers=self.human))['requests'], [])

    async def test_resume_interrupted_grant_and_reconcile_exact_worker(self):
        first = await self.create()
        self.accept.update(broad=True, direct_note=True)
        await self.approve()
        path = BASE+'/tasks/'+self.sid
        headers = [(b'authorization', b'Bearer '+first['task_token'].encode())]
        await self.api(path, expected=403)
        await self.api(path, headers=[], expected=403)
        report = await self.api(path, headers=headers)
        self.assertEqual(report['recovery'], 'close_required')
        self.assertNotIn('results', report)
        self.assertNotIn(first['task_token'], str(report))
        await self.api(path, dict(op='close', grant_id=self.sid), headers, 409)
        with patch('opsfeast.web.external_console.Worker.close', side_effect=RuntimeError('cleanup failed')):
            await self.api(path, dict(op='close', grant_id=first['id']), headers)
            for _ in range(100):
                report = await self.api(path, headers=headers)
                if report['cleanup']:
                    break
                await asyncio.sleep(.02)
        self.assertEqual(report['recovery'], 'reconcile_required')
        follow = dict(PLAN, session_id=self.sid, commands=['printf next'])
        await self.api(BASE, follow, headers, 409)
        ack = dict(op='reconciled', grant_id=first['id'])
        await self.api(path, dict(ack,grant_id=self.sid), headers, 409)
        report = await self.api(path, ack, headers)
        self.assertEqual(report['cleanup'], 'unknown')
        self.assertTrue(report['reconciled'])
        self.assertEqual(report['recovery'], 'ready')
        self.assertIn('已核對中斷紀錄',str(self.records.snapshot(self.sid)))
        await self.api(path, ack, headers, 409)
        second = await self.api(BASE, follow, headers)
        self.assertTrue(second['auto_approved'])
        current = await self.api(path, headers=headers)
        self.assertEqual(current['grant_id'],second['id'])
        self.assertEqual(current['broad']['expires_at'],report['broad']['expires_at'])
        self.assertFalse(current['reconciled'])
        self.assertEqual(self.opened,0)
        await self.api(self.review, {'op':'revoke'}, self.human)
        await self.api(path, headers=headers, expected=403)

    async def test_cli_process_loss_and_resume_without_second_review(self):
        import os
        import socket
        import sys
        import uvicorn
        from web.assets import console_client
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        guide = f'http://127.0.0.1:{sock.getsockname()[1]}/assets/agent.md'
        server = uvicorn.Server(uvicorn.Config(self.app, lifespan='off', proxy_headers=False,
                                               log_level='error', access_log=False))
        serving = asyncio.create_task(server.serve(sockets=[sock]))
        children = []

        async def launch(*args):
            child = await asyncio.create_subprocess_exec(
                sys.executable, '-B', '-u', console_client.__file__, guide, *args,
                env={**os.environ, 'HOME':str(self.root)}, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            children.append(child)
            return child

        async def read(child):
            line = await asyncio.wait_for(child.stdout.readline(),10)
            self.assertTrue(line)
            self.assertNotIn(b'"task_token":',line)
            return json.loads(line)

        try:
            for _ in range(200):
                if server.started:
                    break
                await asyncio.sleep(.01)
            self.assertTrue(server.started)
            first = await launch()
            first.stdin.write(json.dumps(dict(PLAN,commands=['printf never-run'])).encode()+b'\n')
            request = await read(first)
            self.review = BASE+'/'+request['id']+'/review'
            detail = await self.api(self.review,headers=self.human)
            self.accept = dict(op='approve', revision=detail['target']['revision'],lease_seconds=1800,broad=True)
            await self.approve()
            self.assertTrue((await read(first))['recovery_saved'])
            self.assertEqual((await read(first))['waiting_for'],'connect')
            first.kill()
            await first.wait()
            second = await launch('--resume',self.sid)
            current = await read(second)
            self.assertEqual(current['recovery'],'close_required')
            second.stdin.write(('close '+current['grant_id']+'\n').encode())
            current = await read(second)
            for _ in range(100):
                if current['recovery'] == 'ready':
                    break
                await asyncio.sleep(.03)
                second.stdin.write(b'status\n')
                current = await read(second)
            self.assertEqual(current['recovery'],'ready')
            second.stdin.write(b'{"purpose":"next","commands":["printf new-plan"]}\n')
            followup = await read(second)
            self.assertTrue(followup['auto_approved'])
            self.assertEqual(followup['session_id'],self.sid)
            self.assertEqual((await read(second))['waiting_for'],'connect')
            second.stdin.write(b'connect\ndone\n')
            output, errors = await asyncio.wait_for(second.communicate(),15)
            self.assertEqual(second.returncode,0)
            self.assertFalse(errors)
            self.assertIn(b'new-plan',output)
            self.assertNotIn(b'never-run',output)
            self.assertEqual(self.opened,1)
        finally:
            for child in children:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
            server.should_exit = True
            await serving
            sock.close()

    async def test_restart_client_with_private_receipt(self):
        import io
        from web.assets import console_client as client
        base = 'http://localhost:9999'
        guide = base+'/assets/agent.md'
        loop = asyncio.get_running_loop()
        events = []
        submitted = []

        async def request(req):
            path = req.full_url.removeprefix(base)
            headers = [(k.lower().encode(),v.encode()) for k,v in req.header_items()]
            code, _, body = await self.request(path,req.get_method(),app=self.app,
                                               body=req.data or b'',headers=headers)
            self.assertEqual(code,200)
            if path == BASE:
                response = json.loads(body)
                submitted.append(response)
                if len(submitted) == 1:
                    self.review = BASE+'/'+response['id']+'/review'
                    review = await self.api(self.review,headers=self.human)
                    self.accept = dict(op='approve',revision=review['target']['revision'],
                                       lease_seconds=1800,broad=True)
                    await self.approve()
            return io.BytesIO(body)

        def open_request(req, **kwargs):
            return asyncio.run_coroutine_threadsafe(request(req),loop).result(10)

        with patch.object(client.Path,'home',return_value=self.root), \
                patch.object(client,'build_opener',return_value=SimpleNamespace(open=open_request)), \
                patch.object(client,'emit',side_effect=lambda **e:events.append(e)):
            with patch.object(client.sys,'stdin',io.StringIO('connect\n')):
                code = await asyncio.to_thread(client.run,guide,dict(PLAN,commands=['false']),cache=True)
            self.assertEqual(code,1)
            receipt = client.cache_path(guide,self.sid)
            self.assertEqual(receipt.stat().st_mode & 0o777,0o600)
            self.assertNotIn(submitted[0]['token'],receipt.read_text())
            self.assertEqual(client.run(guide,dict(PLAN,session_id=self.sid),cache=True),1)
            lines = 'status\n{"purpose":"new","commands":["printf resumed"]}\nconnect\nstatus\ndone\n'
            with patch.object(client.sys,'stdin',io.StringIO(lines)):
                code = await asyncio.to_thread(client.run,guide,None,resume=self.sid,cache=True)
            self.assertEqual(code,0)
            self.assertEqual([g['auto_approved'] for g in submitted],[False,True])
            self.assertIn('resumed',str(events))
            self.assertNotIn(submitted[0]['task_token'],str(events))
            self.assertNotIn(submitted[1]['token'],str(events))
            self.assertEqual(self.opened,2)
            with self.assertRaises(FileNotFoundError):
                client.recall(guide.replace('9999','9998'),self.sid)
            with patch.dict(client.os.environ, OPSFEAST_AGENT_CONTEXT='different-agent'):
                with self.assertRaises(FileNotFoundError):
                    client.recall(guide,self.sid)
            client.remember(guide, dict(session_id=self.sid,task_token='expired'), '2000-01-01T00:00:00+00:00')
            with self.assertRaises(TimeoutError):
                client.recall(guide,self.sid)
            receipt.chmod(0o644)
            with self.assertRaises(PermissionError):
                client.recall(guide,self.sid)
            receipt.unlink()
            receipt.symlink_to(self.root/'anywhere')
            with self.assertRaises(OSError):
                client.recall(guide,self.sid)

    async def test_broad_deadline_is_never_renewed(self):
        with patch('opsfeast.web.external_console.time') as clock:
            clock.monotonic.return_value = 0
            first = await self.create()
            self.accept.update(broad=True, lease_seconds=1800)
            await self.approve()
            await self.close_and_wait()
            clock.monotonic.return_value = 1750
            header = [(b'authorization', b'Bearer '+first['task_token'].encode())]
            followup = dict(PLAN, session_id=self.sid)
            second = await self.api(BASE, followup, header)
            path = BASE+'/'+second['id']
            token = [(b'authorization', b'Bearer '+second['token'].encode())]
            status = await self.api(path, headers=token)
            self.assertEqual(status['seconds_left'], 50)
            self.assertEqual(status['authorization']['broad']['seconds_left'], 50)
            self.assertEqual(status['authorization']['lease'], (await self.api(self.path))['authorization']['lease'])
            clock.monotonic.return_value = 1800
            await self.api(BASE+'/tasks/'+self.sid,headers=header,expected=403)
            await self.api(BASE, followup, header, 403)
            expired = await self.api(path, headers=token)
            self.assertEqual(expired['state'], 'expired')
            self.assertIsNone(expired['authorization']['broad'])
            self.assertEqual(expired['authorization']['lease']['seconds_left'], 0)
            self.assertEqual(expired['authorization']['next_commands'], 'human_review')

    async def test_manual_replacement_cancels_delegation(self):
        first = await self.create()
        self.accept.update(broad=True)
        await self.approve()
        await self.close_and_wait()
        followup = dict(PLAN, session_id=self.sid)
        await self.create(followup)
        await self.approve()
        await self.close_and_wait()
        header = [(b'authorization', b'Bearer '+first['task_token'].encode())]
        await self.api(BASE, followup, header, 403)
