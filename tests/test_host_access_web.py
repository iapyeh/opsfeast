"""Synthetic access checks. No network or native SSHScript Session."""
import asyncio
import json
import threading
import unittest
from unittest.mock import patch

import test_web_preview as web
from test_host_runtime import FakeConsole


@unittest.skipUnless(web.WEB_AVAILABLE, 'optional Web dependencies')
class AccessWebTests(unittest.IsolatedAsyncioTestCase):
    setUp = web.WebPreviewTests.setUp
    request = web.WebPreviewTests.request

    async def asyncSetUp(self):
        from opsfeast import admin, profile_settings
        from opsfeast.web.app import create_app
        profile_settings.create(self.root, self.root, name='main',
                                expected_revision=profile_settings.inspect(self.root)['revision'])
        self.file = self.root/'profiles/main/hosts.yaml'
        self.file.write_text("""hosts:
  alpha:
    connection: {local: true}
    users:
      login: {sudo: false}
      user2: {password: synthetic-secret}
      user3: {sudo: false, password: synthetic-secret}
  beta: {connection: {local: true}}
  offline: {connection: {local: true}, enabled: false}
""")
        auth = dict(username='synthetic', password='Synthetic-owner-test-001')
        admin.configure(self.root, **auth, expected_revision=0)
        self.app = create_app(self.root, agent_token='a'*64)
        self.content = (b'content-type', b'application/json')
        _, headers, _ = await self.request('/api/v1/auth/login','POST', body=json.dumps(auth).encode(),
                                           headers=[self.content],app=self.app)
        self.cookie = (b'cookie', headers[b'set-cookie'].split(b';')[0])
        _, _, raw = await self.request('/api/v1/hosts?profile=main',headers=[self.cookie],app=self.app)
        self.plan = dict(profile='main', hosts=['alpha','beta'], confirm=True, previous_id=None,
                         expected_revision=json.loads(raw)['revision'])
        self.events = []
        self.factory = self.enterContext(patch('access_check.runtime_class',
            return_value=lambda: FakeConsole('login', self.events)))

    async def call(self, plan=None, headers=None):
        status, _, raw = await self.request('/api/v1/hosts/access'+('?profile=main' if plan is None else ''),
            'GET' if plan is None else 'POST', body=json.dumps(plan).encode(),
            headers=[self.content, *([self.cookie] if headers is None else headers)], app=self.app)
        self.assertNotIn(b'synthetic-secret',raw)
        self.assertNotIn(b'password',raw.replace(b'missing_su_password',b''))
        return status,json.loads(raw)

    async def finish(self):
        for _ in range(100):
            _, data = await self.call()
            if data['run']['status']!='running':
                return data['run']
            await asyncio.sleep(.02)
        self.fail('worker did not finish')

    async def test_scope_confirmation_origin_and_revision(self):
        self.assertIsNone((await self.call())[1]['run'])
        for headers in ([], [(b'authorization',b'Bearer '+b'a'*64)]):
            self.assertEqual((await self.call(self.plan,headers))[0],401)
        self.assertEqual((await self.call(self.plan,[self.cookie,(b'origin',b'https://invalid.example')]))[0],403)
        for hosts in ([],['alpha','alpha'],['offline'],['absent'],[{}]):
            self.assertEqual((await self.call(dict(self.plan,hosts=hosts)))[0],422)
        self.assertEqual((await self.call(dict(self.plan,confirm=False)))[0],422)
        self.file.write_text(self.file.read_text()+'\n')
        self.assertEqual((await self.call(self.plan))[0],409)
        self.factory.assert_not_called()

    async def test_progress_candidate_and_duplicate_protection(self):
        release=threading.Event()
        def factory():
            release.wait(5)
            return FakeConsole('login',self.events)
        self.factory.return_value=factory
        try:
            self.assertEqual((await self.call(self.plan))[0],202)
            self.assertEqual((await self.call())[1]['run']['status'],'running')
            self.assertEqual((await self.call(self.plan))[0],409)
        finally:
            release.set()
        run=await self.finish()
        self.assertEqual(run['status'],'complete',run)
        self.assertEqual(run['hosts']['alpha']['root'],{'via':'su+sudo','user':'user2'})
        self.assertEqual(run['hosts']['beta']['root'],{'via':'sudo','user':'login'})
        self.assertTrue(any(t['reason_code']=='sudo_disabled' for t in run['hosts']['alpha']['tests']))
        self.assertEqual((await self.call(self.plan))[0],409)
        self.factory.return_value=lambda:FakeConsole('login',self.events,{'root'})
        self.assertEqual((await self.call(dict(self.plan,previous_id=run['id'])))[0],202)
        failed=await self.finish()
        self.assertIsNone(failed['hosts']['alpha']['root'])
        self.assertEqual(failed['hosts']['beta']['status'],'failed')

    async def test_error_does_not_leak_or_report_success(self):
        with patch('opsfeast.web.access_api.check_many',side_effect=RuntimeError('synthetic-secret')):
            self.assertEqual((await self.call(self.plan))[0],202)
            run=await self.finish()
        self.assertEqual(run['status'],'error')
        self.assertEqual(run['hosts']['alpha']['status'],'unknown')

    async def test_later_sudo_actor_cannot_establish_collection_root(self):
        self.file.write_text("""hosts:
  alpha:
    connection: {local: true}
    users:
      login: {sudo: false}
      user2: {password: synthetic-secret}
      user3: {password: synthetic-secret}
""")
        self.factory.return_value=lambda:FakeConsole('login',self.events,{'user2'})
        _,_,raw=await self.request('/api/v1/hosts?profile=main',headers=[self.cookie],app=self.app)
        plan=dict(self.plan,hosts=['alpha'],expected_revision=json.loads(raw)['revision'])
        self.assertEqual((await self.call(plan))[0],202)
        host=(await self.finish())['hosts']['alpha']
        self.assertTrue(any(t['user']=='user3' and t['test']=='sudo' and t['status']=='success'
                            for t in host['tests']))
        self.assertIsNone(host['root'])

    async def test_connection_category_and_cleanup_failure(self):
        self.factory.side_effect=TimeoutError('synthetic-secret')
        self.assertEqual((await self.call(self.plan))[0],202)
        run=await self.finish()
        self.assertEqual(run['hosts']['beta']['tests'][0]['reason_code'],'timeout')
        class BadCleanup(FakeConsole):
            def close(self,strict=False):
                raise RuntimeError('synthetic-secret')
        self.factory.side_effect=None
        self.factory.return_value=lambda:BadCleanup('root',self.events)
        self.assertEqual((await self.call(dict(self.plan,previous_id=run['id'])))[0],202)
        host=(await self.finish())['hosts']['beta']
        self.assertIsNone(host['root'])
        self.assertEqual(host['status'],'failed')
        self.assertTrue(any(t['test']=='cleanup' for t in host['tests']))

    async def test_single_target_validation_never_falls_back_to_bulk(self):
        for scope in (None, {}, {'test': 'su'}, {'test': 'sudo', 'user': 'user3'},
                      {'test': 'su', 'user': 'absent'}, {'test': 'connection', 'user': 'user2'},
                      {'test': 'su', 'user': 'user2', 'command': 'id'}, {'test': 'other', 'user': 'user2'}):
            self.assertEqual((await self.call(dict(self.plan, hosts=['alpha'], scope=scope)))[0], 422)
        plan = dict(self.plan, scope=dict(test='su', user='user2'))
        self.assertEqual((await self.call(plan))[0], 422)
        with patch('opsfeast.web.host_test.user_accounts', return_value=('user2', [])):
            self.assertEqual((await self.call(dict(plan, hosts=['alpha'])))[0], 422)
        self.factory.assert_not_called()

    async def test_one_saved_operation_per_confirmation(self):
        previous = None
        for mode, expected in [('connection', []), ('su', [('su', 'login', 'user2')]),
                               ('sudo', [('su', 'login', 'user2'), ('sudo', 'user2', 'root')])]:
            self.events.clear()
            scope = dict(test=mode, user=None if mode == 'connection' else 'user2')
            plan = dict(self.plan, hosts=['alpha'], scope=scope, previous_id=previous)
            self.assertEqual((await self.call(plan))[0], 202)
            run = await self.finish()
            self.assertEqual(run['scope'], scope)
            previous = run['id']
            row = run['hosts']['alpha']
            self.assertEqual(row['status'], 'success', row)
            self.assertIsNone(row['root'])
            self.assertEqual([ev[:3] for ev in self.events if ev[0] in ('su', 'sudo')], expected)
            self.assertEqual((await self.call(plan))[0], 409)

    async def test_single_sudo_su_failure_and_cleanup(self):
        self.factory.return_value = lambda: FakeConsole('login', self.events, {'user2'})
        plan = dict(self.plan, hosts=['alpha'], scope=dict(test='sudo', user='user2'))
        self.assertEqual((await self.call(plan))[0], 202)
        run = await self.finish()
        row = run['hosts']['alpha']
        self.assertEqual(row['status'], 'failed')
        self.assertEqual([(t['test'], t['status']) for t in row['tests'] if t['test'] in ('su','sudo')],
                         [('su','failed'), ('sudo','skipped')])
        self.assertFalse(any(ev[0]=='sudo' for ev in self.events))

        class BadCleanup(FakeConsole):
            def close(self, strict=False):
                raise RuntimeError('synthetic-secret')
        self.factory.return_value = lambda: BadCleanup('login', self.events)
        plan.update(previous_id=run['id'], scope=dict(test='connection', user=None))
        self.assertEqual((await self.call(plan))[0], 202)
        row = (await self.finish())['hosts']['alpha']
        self.assertEqual((row['status'], row['reason']), ('failed', 'cleanup_failed'))

    async def test_sudo_as_login_does_not_switch_and_missing_su_is_skipped(self):
        self.factory.return_value = lambda: FakeConsole('user2', self.events)
        plan = dict(self.plan, hosts=['alpha'], scope=dict(test='sudo', user='user2'))
        self.assertEqual((await self.call(plan))[0], 202)
        run = await self.finish()
        self.assertEqual(run['hosts']['alpha']['status'], 'success')
        self.assertEqual([ev[:3] for ev in self.events if ev[0] in ('su', 'sudo')],
                         [('sudo', 'user2', 'root')])
        self.events.clear()
        plan.update(previous_id=run['id'], scope=dict(test='su', user='login'))
        with patch('opsfeast.web.host_test.user_accounts', return_value=('user2', [])):
            self.assertEqual((await self.call(plan))[0], 202)
            row = (await self.finish())['hosts']['alpha']
        self.assertEqual(row['status'], 'skipped')
        self.assertTrue(any(t['reason_code']=='missing_su_password' for t in row['tests']))
        self.assertFalse(any(ev[0] in ('su', 'sudo') for ev in self.events))
