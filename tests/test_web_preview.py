"""Public tests for the optional, data-free Web preview."""
import asyncio
import importlib.util
import json
import tempfile
from pathlib import Path
import unittest

WEB_AVAILABLE = importlib.util.find_spec("fastapi") is not None


@unittest.skipUnless(WEB_AVAILABLE, "optional requirements-web.txt is not installed")
class WebPreviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / ".opsfeast-data.json").write_text('{"schema_version":"0.1.0","kind":"opsfeast-installation-data"}')

    async def request(self, path, method="GET", host="127.0.0.1", body=b"", headers=(), token=None, app=None):
        from opsfeast.web.app import create_app
        from urllib.parse import urlsplit
        parsed=urlsplit(path)
        messages = []
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            await asyncio.Event().wait()

        async def send(message):
            messages.append(message)

        scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
                 "http_version": "1.1", "method": method, "scheme": "http", "path": parsed.path,
                 "raw_path": parsed.path.encode(), "query_string": parsed.query.encode(), "root_path": "",
                 "headers": [(b"host", host.encode()), *headers], "server": ("127.0.0.1", 8740),
                 "client": ("127.0.0.1", 12345)}
        await (app or create_app(self.root, edit_token=token))(scope, receive, send)
        response = next(m for m in messages if m["type"] == "http.response.start")
        body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
        return response["status"], dict(response["headers"]), body

    async def test_external_handbook_links(self):
        from opsfeast.web.app import create_app
        app = create_app(data_root=self.root)
        status, _, raw = await self.request('/api/v1/agent/consoles/capabilities', app=app)
        self.assertEqual(status, 200)
        book = json.loads(raw)
        self.assertEqual(book['version'], '0.9.0')
        for url in [book['guide'], book['client'], *book['skills'].values()]:
            path, _, fragment = url.partition('#')
            code, _, content = await self.request(path, app=app)
            self.assertEqual(code, 200, url)
            if fragment:
                self.assertIn(('## ' + fragment.replace('-', ' ')).encode(), content.lower())
            if url == book['skills']['files']:
                self.assertIn('--download', json.loads(content)['content'])

    async def test_pages_and_local_assets(self):
        from opsfeast.web.app import PAGES
        for path in PAGES:
            with self.subTest(path=path):
                status, headers, body = await self.request(path)
                self.assertEqual(status, 200)
                self.assertIn(b"text/html", headers[b"content-type"])
                self.assertIn(b'type="module"', body)
                self.assertIn(b'lang="zh-TW"', body)
        for path in ("/assets/workbench.css", "/assets/design-tokens.css", "/assets/ui-icons.mjs", "/assets/host-accounts.mjs", "/assets/workbench.js", "/assets/mark.svg",
                     "/assets/i18n.mjs", "/assets/locales/zh-TW.mjs", "/assets/site-settings.mjs", "/assets/site-assets.mjs", "/assets/workspace.mjs", "/assets/locales/workspace-zh-TW.mjs"):
            self.assertEqual((await self.request(path))[0], 200)

    async def test_public_agent_guide(self):
        from opsfeast.web.security import login_destination
        review = '/docs?guide=agent&tab=review'
        self.assertEqual(login_destination(review), review)
        self.assertEqual(login_destination(review+'&redirect=x'), '/workspace')
        for route in ('/docs?guide=agent', '/docs?guide=agent&tab=use', review,
                      '/assets/agent-guide.mjs', '/assets/agent-approval.mjs'):
            self.assertEqual((await self.request(route))[0], 200)
        status, _, guide = await self.request('/assets/agent.md')
        self.assertEqual(status, 200)
        self.assertIn(b'OpsFeast external Console 0.9.0', guide)
        self.assertNotIn(str(self.root).encode(), guide)
        self.assertEqual((await self.request('/assets/agent.md', 'POST'))[0], 405)

    async def test_external_skill_discovery_without_login(self):
        from opsfeast.web.app import create_app, WEB_ROOT
        app = create_app(WEB_ROOT.parent, data_root=self.root)
        for skill in ('opsfeast-external-agent','opsfeast-console-files'):
            path = f'skills/{skill}/SKILL.md'
            status, _, raw = await self.request('/api/v1/library/content?path='+path, app=app)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw),dict(path=path, content=(WEB_ROOT.parent/path).read_text()))
        for url in ('/api/v1/agent/consoles/capabilities','/api/v1/agent/webviews'):
            status, _, raw = await self.request(url, app=app)
            self.assertEqual(status, 200)
            info = json.loads(raw)
            for key in ('guide','client'):
                self.assertEqual((await self.request(info[key], app=app))[0], 200)
        self.assertFalse(app.state.webviews.items)

    async def test_no_private_file_or_arbitrary_spa_fallback(self):
        for path in ("/AGENTS.local.md", "/hosts.yaml", "/.git/config", "/missing", "/assets/../index.html"):
            with self.subTest(path=path):
                self.assertEqual((await self.request(path))[0], 404)

    async def test_no_operation_endpoint(self):
        self.assertEqual((await self.request("/operations", "POST"))[0], 405)
        self.assertEqual((await self.request("/login", "POST"))[0], 405)
        self.assertEqual((await self.request("/api/v1/operations", "POST"))[0], 404)

    async def test_host_restriction_and_headers(self):
        self.assertEqual((await self.request("/", host="untrusted.example"))[0], 400)
        _, headers, _ = await self.request("/")
        self.assertIn(b"frame-ancestors 'none'", headers[b"content-security-policy"])
        self.assertEqual(headers[b"cache-control"], b"no-store")

    async def test_explicit_preview_contract(self):
        status, _, body = await self.request("/api/v1/preview")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["data_source"], "installation_presentation")
        self.assertFalse(data["operations_enabled"])
        self.assertTrue(data["profile_configuration_enabled"])
        self.assertEqual(data["authentication"], "single_administrator")

    async def test_first_use_status_is_nonsecret_and_authoritative(self):
        from opsfeast.web.app import create_app
        app=create_app(self.root,edit_token='synthetic-setup-capability')
        status,_,body=await self.request('/api/v1/setup',app=app)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body),{'schema_version':'0.1.0','admin_configured':False,
            'authenticated':False,'edit_unlocked':False,'local_unlock_available':True,'agent_control_available':False})
        self.assertNotIn(b'synthetic-setup-capability',body)
        self.assertEqual((await self.request('/api/v1/setup',headers=[(b'origin',b'https://untrusted.example')],app=app))[0],403)

    async def test_sarif_conversion(self):
        from opsfeast.web.app import create_app
        from opsfeast.web.security import login_destination
        from test_package_sarif import fixture
        app = create_app(self.root, agent_token='a' * 32)
        self.assertEqual(login_destination('/sarif'), '/sarif')
        self.assertEqual((await self.request('/sarif', app=app))[0], 200)
        endpoint = '/api/v1/reports/sarif'
        auth = [(b'authorization', b'Bearer ' + b'a'*32)]
        headers = auth + [(b'content-type', b'application/json')]
        async def post(body, h=headers):
            return await self.request(endpoint, 'POST', body=body, headers=h, app=app)
        self.assertEqual((await post(b'{}', []))[0], 401)
        self.assertEqual((await post(b'{}', auth))[0], 415)
        self.assertEqual((await post(b'{}', headers+[(b'origin', b'https://external.example')]))[0], 403)
        self.assertEqual((await post(b'{}'))[0], 422)
        self.assertEqual((await post(b'x' * (16*1024*1024+1)))[0], 413)
        status, meta, body = await post(json.dumps(fixture()).encode())
        self.assertEqual(status, 200)
        self.assertEqual(meta[b'x-sarif-affected'], b'1')
        self.assertEqual(meta[b'content-type'], b'application/sarif+json')
        self.assertEqual(json.loads(body)['version'], '2.1.0')

    async def test_host_notes_admin_origin_crud_merge_and_conflicts(self):
        from opsfeast import admin, profile_settings
        from opsfeast.web.app import create_app
        profile_settings.create(self.root,self.root,name='main',expected_revision=profile_settings.inspect(self.root)['revision'])
        (self.root/'profiles/main/hosts.yaml').write_text('hosts: {sample: {connection: {local: true}}}\n')
        app=create_app(self.root,edit_token='synthetic-notes-token')
        endpoint='/api/v1/host-notes?profile=main&host_id=sample'
        content=(b'content-type',b'application/json')
        async def call(method='GET',data=None,headers=(),path=endpoint):
            return await self.request(path,method,body=json.dumps(data).encode() if data is not None else b'',headers=[content,*headers],app=app)
        for method in ('GET','POST','PATCH','DELETE'):
            self.assertEqual((await call(method,headers=[(b'authorization',b'Bearer synthetic-notes-token')]))[0],401)
        password='Synthetic-notes-password-001'
        admin.configure(self.root,username='synthetic',password=password,expected_revision=0)
        _,headers,_=await self.request('/api/v1/auth/login','POST',body=json.dumps({'username':'synthetic','password':password}).encode(),headers=[content],app=app)
        cookie=(b'cookie',headers[b'set-cookie'].split(b';')[0])
        self.assertEqual((await call(headers=[cookie,(b'origin',b'https://untrusted.example')]))[0],403)
        state=json.loads((await call(headers=[cookie]))[2])
        body={'profile':'main','host_id':'sample','expected_revision':state['revision'],'changes':{'title':'Test','content':'<script>plain text</script>','source':'agent'}}
        status,_,raw=await call('POST',body,[cookie]);self.assertEqual(status,200,raw)
        first=json.loads(raw);self.assertEqual(first['note']['source'],'user')
        self.assertEqual((await call('POST',body,[cookie]))[0],409)
        body['expected_revision']=first['revision']
        status,_,raw=await call('POST',body,[cookie]);self.assertEqual(status,200)
        second=json.loads(raw)
        body['expected_revision']=second['revision'];body['note_uuid']=first['note']['uuid']
        status,_,raw=await call('PATCH',body,[cookie]);self.assertEqual(status,200)
        updated=json.loads(raw)
        body.update(expected_revision=updated['revision'],remove=[second['note']['uuid']],confirmation=[second['note']['uuid']])
        status,_,raw=await call('POST',body,[cookie],path='/api/v1/host-notes/merge');self.assertEqual(status,200,raw)
        merged=json.loads(raw)
        deletion={'profile':'main','host_id':'sample','expected_revision':merged['revision'],'note_uuid':first['note']['uuid'],'confirmation':'wrong'}
        self.assertEqual((await call('DELETE',deletion,[cookie]))[0],422)
        deletion['confirmation']=first['note']['uuid']
        self.assertEqual((await call('DELETE',deletion,[cookie]))[0],200)
        self.assertEqual(json.loads((await call(headers=[cookie]))[2])['notes'],[])
        self.assertEqual((await call('POST',dict(body,unexpected=True),[cookie]))[0],422)

    async def test_secrets_human_lifecycle(self):
        try:
            import ruamel.yaml
            import cryptography
        except ImportError:
            self.skipTest('optional host writer unavailable')
        from unittest.mock import patch
        from opsfeast import admin, profile_settings, host_secrets
        from opsfeast.web.app import create_app
        profile_settings.create(self.root, self.root, name='main', expected_revision=profile_settings.inspect(self.root)['revision'])
        path = self.root / 'profiles/main/hosts.yaml'
        path.write_text('hosts: {demo: {connection: {hostname: demo.example, user: alice}, users: {alice: {sudo: false}}}}')
        self.enterContext(patch.object(host_secrets, 'PROVIDER', 'private-file'))
        self.enterContext(patch.object(Path, 'home', return_value=self.root))
        owner = 'synthetic-owner-for-password-management'
        app = create_app(self.root, agent_token=owner)
        content = (b'content-type', b'application/json')
        bearer = (b'authorization', ('Bearer ' + owner).encode())
        login = dict(username='operator', password='Synthetic-login-private')
        admin.configure(self.root, **login, expected_revision=0)
        _, headers, _ = await self.request('/api/v1/auth/login', 'POST', body=json.dumps(login).encode(), headers=[content], app=app)
        cookie = (b'cookie', headers[b'set-cookie'].split(b';')[0])

        async def call(action, expected=200, auth=(cookie,), **data):
            status, headers, body = await self.request('/api/v1/secrets/' + action, 'POST',
                body=json.dumps(dict(profile='main', **data)).encode(), headers=[content, *auth], app=app)
            self.assertEqual(status, expected, body[:90] if expected != 200 else action)
            self.assertEqual(headers[b'cache-control'], b'no-store')
            if expected != 200 or action not in ('reveal', 'copy'):
                self.assertNotIn(b'Synthetic-', body)
            return json.loads(body)

        await call('list', 401, (bearer,))
        original = await call('list')
        target = dict(host='demo', user='alice', field='password', admin_password=login['password'],
                      expected_revision=original['revision'])
        await call('add', 403, (cookie, (b'origin', b'https://untrusted.example')), password='Synthetic-A', **target)
        await call('add', password='Synthetic-A', **target)
        self.assertNotIn('Synthetic-', path.read_text())
        await call('reveal', 409, **target)
        current = await call('list')
        self.assertEqual(len(current['rows']), 1)
        target['expected_revision'] = current['revision']
        await call('reveal', 401, (cookie, bearer), **target)
        await call('copy', 403, **dict(target, admin_password='incorrect'))
        await call('reveal', 422, **dict(target, reference='someone-else'))
        for op in ('reveal', 'copy'):
            self.assertEqual((await call(op, **target))['password'], 'Synthetic-A')
        result = await call('check', admin_password=login['password'], expected_revision=current['revision'])
        self.assertEqual(result['checks'][0]['state'], 'verified')
        await call('update', password='Synthetic-B', **target)
        previous = path.parent / '.opsfeast-secrets' / current['rows'][0]['reference']
        self.assertFalse(previous.exists())
        updated = await call('list')
        target['expected_revision'] = updated['revision']
        self.assertEqual((await call('reveal', **target))['password'], 'Synthetic-B')
        record = path.parent / '.opsfeast-secrets' / updated['rows'][0]['reference']
        record.write_bytes(b'corrupted')
        await call('reveal', 422, **target)
        result = await call('check', admin_password=login['password'], expected_revision=updated['revision'])
        self.assertEqual(result['checks'][0]['state'], 'unavailable')
        await call('delete', **target)
        self.assertFalse(record.exists())
        self.assertEqual((await call('list'))['rows'], [])
        self.assertIn('sudo: false', path.read_text())
        audit = (self.root / 'host-secret-audit.jsonl').read_text()
        self.assertNotIn('Synthetic-', audit)
        self.assertNotIn('incorrect', audit)
        self.assertIn('"outcome": "denied"', audit)
        self.assertIn('"action": "copy"', audit)
        self.assertIn('"user": "alice"', audit)
        for _ in range(4):
            await call('reveal', 403, **dict(target, admin_password='bad'))
        await call('reveal', 429, **target)

    async def test_host_yaml_transfer_is_human_only_and_preview_bound(self):
        from unittest.mock import patch
        from opsfeast import admin, profile_settings, host_secrets, host_conversion
        from opsfeast.web.app import create_app
        try:
            import cryptography
        except ImportError:
            self.skipTest('optional Web encryption unavailable')
        profile_settings.create(self.root, self.root, name='main', expected_revision=profile_settings.inspect(self.root)['revision'])
        path = self.root / 'profiles/main/hosts.yaml'
        path.write_text('hosts: {demo: {connection: {hostname: demo.example}, users: {alice: {password: Synthetic-test}}}}')
        self.enterContext(patch.object(host_secrets, 'PROVIDER', 'private-file'))
        self.enterContext(patch.object(Path, 'home', return_value=self.root))
        owner = 'synthetic-owner-transfer-testing-only'
        app = create_app(self.root, agent_token=owner)
        content = (b'content-type', b'application/json')
        login = dict(username='operator', password='Synthetic-login-private')
        admin.configure(self.root, **login, expected_revision=0)
        _, headers, _ = await self.request('/api/v1/auth/login', 'POST', body=json.dumps(login).encode(), headers=[content], app=app)
        cookie = (b'cookie', headers[b'set-cookie'].split(b';')[0])
        common = dict(profile='main', expected_revision=host_conversion.preview(self.root, 'main')['revision'])

        async def call(action, expected=200, auth=(cookie,), **data):
            status, headers, body = await self.request('/api/v1/hosts/transfer/' + action, 'POST',
                body=json.dumps({**common, **data}).encode(), headers=[content, *auth], app=app)
            self.assertEqual(status, expected, action)
            self.assertEqual(headers[b'cache-control'], b'no-store')
            if action == 'export' and status == 200:
                self.assertIn(b'attachment', headers[b'content-disposition'])
                if data['plaintext']:
                    return body
            self.assertNotIn(b'Synthetic-', body)
            return json.loads(body) if action != 'export' else body

        pwd = login['password']
        bearer = (b'authorization', ('Bearer ' + owner).encode())
        await call('export', 401, auth=(bearer,), plaintext=True, admin_password=pwd)
        await call('export', 403, plaintext=True, admin_password='bad')
        await call('export', 422, plaintext='false', admin_password=pwd)
        await call('export', plaintext=False, admin_password=pwd)
        full = await call('export', plaintext=True, admin_password=pwd)
        self.assertIn(b'Synthetic-test', full)
        options = dict(mode='replace', convert=True, text=full.decode())
        plan = await call('preview', **options)
        self.assertEqual(plan['converted'], 1)
        await call('import', 403, **options, preview_id=plan['preview_id'], admin_password='bad')
        await call('import', 409, **options, preview_id='invalid', admin_password=pwd)
        await call('import', **options, preview_id=plan['preview_id'], admin_password=pwd)
        self.assertIn('secret:', path.read_text())
        await call('export', 409, plaintext=True, admin_password=pwd)
        common['expected_revision'] = host_conversion.preview(self.root, 'main')['revision']
        self.assertIn(b'Synthetic-test', await call('export', plaintext=True, admin_password=pwd))
        self.assertNotIn(b'secret:', await call('export', plaintext=False, admin_password=pwd))
        audit = (self.root/'host-secret-audit.jsonl').read_text()
        self.assertIn('export_plaintext', audit)
        self.assertIn('denied', audit)
        self.assertNotIn('Synthetic-', audit)

    async def test_host_secret_conversion(self):
        try:
            import ruamel.yaml
            import cryptography
        except ImportError:
            self.skipTest('optional host writer unavailable')
        from unittest.mock import patch
        from opsfeast import admin, profile_settings, host_secrets
        from opsfeast.web.app import create_app
        profile_settings.create(self.root, self.root, name='main', expected_revision=profile_settings.inspect(self.root)['revision'])
        path = self.root / 'profiles/main/hosts.yaml'
        path.write_text('hosts: {demo: {connection: {local: true}, users: {alice: {password: sample-private-value}}}}')
        owner = 'synthetic-owner-for-secret-conversion'
        app = create_app(self.root, agent_token=owner)
        content = (b'content-type', b'application/json')
        endpoint = '/api/v1/hosts/secrets/'
        async def call(action, data, *headers):
            return await self.request(endpoint + action, 'POST', body=json.dumps(data).encode(), headers=[content, *headers], app=app)
        data = {'profile': 'main'}
        self.assertEqual((await call('preview', data))[0], 401)
        bearer = (b'authorization', ('Bearer ' + owner).encode())
        self.assertEqual((await call('preview', data, bearer))[0], 401)
        login = dict(username='synthetic', password='Synthetic-host-api-password-001')
        admin.configure(self.root, **login, expected_revision=0)
        _, headers, _ = await self.request('/api/v1/auth/login', 'POST', body=json.dumps(login).encode(), headers=[content], app=app)
        cookie = (b'cookie', headers[b'set-cookie'].split(b';')[0])
        self.assertEqual((await call('preview', data, cookie, bearer))[0], 401)
        status, _, body = await call('preview', data, cookie)
        self.assertEqual(status, 200)
        self.assertNotIn(b'sample-private-value', body)
        payload = dict(data, source='hosts.yaml', expected_revision=json.loads(body)['revision'])
        self.assertEqual((await call('convert', payload, cookie, (b'origin', b'https://untrusted.example')))[0], 403)
        with patch.object(host_secrets, 'PROVIDER', 'private-file'), patch.object(Path, 'home', return_value=self.root):
            status, _, body = await call('convert', payload, cookie)
            self.assertEqual(status, 200, body)
            self.assertNotIn(b'sample-private-value', body)
            self.assertEqual((await call('convert', payload, cookie))[0], 409)
        self.assertIn('secret:', path.read_text())

    async def test_real_host_api_requires_admin_revision_and_delete_confirmation(self):
        try:__import__('ruamel.yaml')
        except ImportError:self.skipTest('optional host writer unavailable')
        from opsfeast import admin,profile_settings
        from opsfeast.web.app import create_app
        state=profile_settings.inspect(self.root)
        profile_settings.create(self.root,self.root,name='main',expected_revision=state['revision'])
        path=self.root/'profiles/main/hosts.yaml'
        path.write_text('hosts:\n  original:\n    connection: {local: true}\n    group: prod\ngroups:\n  prod: {label: Production}\n')
        app=create_app(self.root,edit_token='synthetic-host-api-token')
        content=(b'content-type',b'application/json')
        async def call(method='GET',data=None,headers=()):
            return await self.request('/api/v1/hosts?profile=main',method,body=json.dumps(data).encode() if data is not None else b'',headers=[content,*headers],app=app)
        for method in ('GET','POST','PATCH','DELETE'):
            self.assertEqual((await call(method,headers=[(b'authorization',b'Bearer synthetic-host-api-token')]))[0],401)
        password='Synthetic-host-api-password-001'
        admin.configure(self.root,username='synthetic',password=password,expected_revision=0)
        status,headers,_=await self.request('/hosts?profile=main',app=app)
        self.assertEqual(status,303)
        self.assertEqual(headers[b'location'],b'/login?next=%2Fhosts%3Fprofile%3Dmain')
        status,headers,_=await self.request('/api/v1/auth/login','POST',body=json.dumps({'username':'synthetic','password':password}).encode(),headers=[content],app=app)
        cookie=(b'cookie',headers[b'set-cookie'].split(b';')[0]);self.assertEqual(status,200)
        state=json.loads((await call(headers=[cookie]))[2]);self.assertEqual([host['host_id'] for host in state['hosts']],['original'])
        payload={'profile':'main','host_id':'new','expected_revision':state['revision'],'changes':{'connection':{'local':True},'group':['prod']}}
        self.assertEqual((await call('POST',payload,[cookie,(b'origin',b'https://untrusted.example')]))[0],403)
        self.assertEqual((await call('POST',payload,[cookie]))[0],200)
        self.assertEqual((await call('POST',payload,[cookie]))[0],409)
        state=json.loads((await call(headers=[cookie]))[2])
        account_payload={'profile':'main','host_id':'new','expected_revision':state['revision'],'changes':{'users':{'auditor':{'sudo':False}}}}
        self.assertEqual((await call('PATCH',account_payload))[0],401)
        self.assertEqual((await call('PATCH',account_payload,[cookie,(b'origin',b'https://untrusted.example')]))[0],403)
        self.assertEqual((await call('PATCH',account_payload,[cookie]))[0],200)
        self.assertEqual((await call('PATCH',account_payload,[cookie]))[0],409)
        state=json.loads((await call(headers=[cookie]))[2])
        self.assertEqual(state['schema_version'],'0.3.0')
        self.assertEqual(next(host for host in state['hosts'] if host['host_id']=='new')['users'],[{'name':'auditor','sudo':False,'has_password':False}])
        deletion={'profile':'main','host_id':'new','expected_revision':state['revision'],'confirmation':'wrong'}
        self.assertEqual((await call('DELETE',deletion,[cookie]))[0],422)
        self.assertIn('new',[host['host_id'] for host in json.loads((await call(headers=[cookie]))[2])['hosts']])
        deletion['confirmation']='new'
        self.assertEqual((await call('DELETE',deletion,[cookie]))[0],200)
        self.assertEqual([host['host_id'] for host in json.loads((await call(headers=[cookie]))[2])['hosts']],['original'])

        proxy={'profile':'main','host_id':'jump','expected_revision':json.loads((await call(headers=[cookie]))[2])['revision']}
        command='proxy --header Synthetic-private'
        status,_,receipt=await call('POST',dict(proxy,changes={'connection':{'hostname':'jump.invalid','proxy_command':command}}),[cookie])
        self.assertEqual(status,200)
        self.assertNotIn(command.encode(),receipt)
        async def reveal(headers):
            return await self.request('/api/v1/hosts/proxy-command','POST',body=json.dumps(proxy).encode(),headers=[content,*headers],app=app)
        self.assertEqual((await reveal([]))[0],401)
        self.assertEqual((await reveal([cookie,(b'origin',b'https://untrusted.example')]))[0],403)
        self.assertEqual((await reveal([cookie]))[0],409)
        listing=(await call(headers=[cookie]))[2]
        self.assertNotIn(command.encode(),listing)
        proxy['expected_revision']=json.loads(listing)['revision']
        status,headers,body=await reveal([cookie])
        self.assertEqual(status,200)
        self.assertEqual(headers[b'cache-control'],b'no-store')
        self.assertEqual(json.loads(body),{'proxy_command':command})

    async def test_settings_catalog_matches_shared_service_without_private_data(self):
        from opsfeast.settings import catalog
        status,_,body=await self.request('/api/v1/settings/catalog')
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body),catalog())
        for category in ('hosts','recipes','parameters','retention'):
            self.assertEqual((await self.request('/settings/'+category))[0],200)
            self.assertEqual((await self.request('/api/v1/settings/'+category,'PUT'))[0],404)
        self.assertNotIn('data_root',json.loads(body))

    async def test_settings_auth_origin_and_conflict(self):
        from opsfeast.site import DEFAULT
        self.assertEqual((await self.request('/api/v1/site/settings'))[0], 401)
        token = 'synthetic-test-capability'
        auth = [(b'authorization', ('Bearer '+token).encode()), (b'content-type', b'application/json')]
        payload = json.dumps({'settings':dict(DEFAULT, site_name='synthetic'), 'expected_revision':0}).encode()
        self.assertEqual((await self.request('/api/v1/site/settings', 'PUT', body=payload, headers=auth))[0], 401)
        self.assertEqual((await self.request('/api/v1/site/settings', 'PUT', body=payload, headers=auth+[(b'origin',b'https://untrusted.example')], token=token))[0], 403)
        self.assertEqual((await self.request('/api/v1/site/settings', 'PUT', body=payload, headers=auth, token=token))[0], 200)
        self.assertEqual((await self.request('/api/v1/site/settings', 'PUT', body=payload, headers=auth, token=token))[0], 409)
        status, _, body = await self.request('/api/v1/site')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)['site_name'], 'synthetic')
        self.assertNotIn('identity', json.loads(body))

    async def test_site_edit_session_survives_navigation_but_not_lock_expiry_or_restart(self):
        from opsfeast.web.app import create_app
        from opsfeast import admin
        from unittest.mock import patch
        token='synthetic-edit-session'
        app=create_app(self.root,edit_token=token)
        auth=[(b'authorization',('Bearer '+token).encode())]
        self.assertEqual((await self.request('/api/v1/site/unlock','POST',app=app))[0],401)
        self.assertEqual((await self.request('/api/v1/site/unlock','POST',headers=auth+[(b'origin',b'https://untrusted.example')],app=app))[0],403)
        status,headers,_=await self.request('/api/v1/site/unlock','POST',headers=auth,app=app)
        self.assertEqual(status,200)
        self.assertIn(b'HttpOnly',headers[b'set-cookie']);self.assertIn(b'SameSite=strict',headers[b'set-cookie'])
        cookie=[(b'cookie',headers[b'set-cookie'].split(b';')[0])]
        # New page requests carry only the cookie, not the original token text.
        for path in ('/','/settings/site','/api/v1/site/settings','/api/v1/admin'):
            self.assertEqual((await self.request(path,headers=cookie,app=app))[0],200)
        self.assertEqual((await self.request('/api/v1/profiles',headers=cookie,app=app))[0],401)
        self.assertEqual((await self.request('/api/v1/site/settings',headers=cookie,app=create_app(self.root,edit_token=token)))[0],401)
        import time
        with patch('opsfeast.web.security.time.monotonic',return_value=time.monotonic()+1801):
            self.assertEqual((await self.request('/api/v1/site/settings',headers=cookie,app=app))[0],401)
        payload=json.dumps({'username':'synthetic','password':'Synthetic-password-001','expected_revision':0}).encode()
        self.assertEqual((await self.request('/api/v1/admin/bootstrap','POST',headers=cookie+[(b'content-type',b'application/json')],body=payload,app=app))[0],200)
        progress=json.loads((await self.request('/api/v1/setup',headers=cookie,app=app))[2])
        self.assertTrue(progress['admin_configured']);self.assertTrue(progress['edit_unlocked'])
        self.assertFalse(progress['authenticated'])
        self.assertEqual((await self.request('/api/v1/admin',headers=cookie,app=app))[0],401)
        self.assertEqual((await self.request('/api/v1/admin','PUT',headers=cookie,app=app))[0],401)
        self.assertEqual((await self.request('/api/v1/site/lock','POST',headers=cookie+[(b'origin',b'https://untrusted.example')],app=app))[0],403)
        self.assertEqual((await self.request('/api/v1/site/lock','POST',headers=cookie,app=app))[0],200)
        self.assertEqual((await self.request('/api/v1/site/settings',headers=cookie,app=app))[0],401)

    async def test_image_api_limits_and_staging_visibility(self):
        import importlib.util
        if not importlib.util.find_spec('PIL'): self.skipTest('optional Pillow is absent')
        import io
        from PIL import Image
        from opsfeast.site import DEFAULT, MAX_UPLOAD
        token='synthetic-test-capability'
        auth=[(b'authorization', ('Bearer '+token).encode())]
        self.assertEqual((await self.request('/api/v1/site/images', 'POST'))[0],401)
        self.assertEqual((await self.request('/api/v1/site/images','POST',headers=auth,token=token))[0],415)
        self.assertEqual((await self.request('/api/v1/site/images','POST',body=b'x'*(MAX_UPLOAD+1),headers=auth+[(b'content-type',b'image/png')],token=token))[0],413)
        buf=io.BytesIO();Image.new('RGB',(2,2),'green').save(buf,format='PNG')
        status,_,body=await self.request('/api/v1/site/images','POST',body=buf.getvalue(),headers=auth+[(b'content-type',b'image/png')],token=token)
        self.assertEqual(status,200)
        asset=json.loads(body)['asset_id']
        self.assertEqual((await self.request('/site-assets/'+asset))[0],404)
        payload=json.dumps({'settings':dict(DEFAULT,logo=asset),'expected_revision':0}).encode()
        self.assertEqual((await self.request('/api/v1/site/settings','PUT',body=payload,headers=auth+[(b'content-type',b'application/json')],token=token))[0],200)
        self.assertEqual((await self.request('/site-assets/'+asset))[0],200)
        self.assertEqual((await self.request('/.opsfeast-site.json'))[0],404)

    async def test_new_product_serves_same_external_presentation_and_assets(self):
        import io, shutil
        if not importlib.util.find_spec('PIL'): self.skipTest('optional Pillow is absent')
        from PIL import Image
        from opsfeast import site
        from opsfeast.storage import initialize_data_root, bind_data_root
        code1=self.root/'code1';code1.mkdir()
        data=self.root/'persistent';initialize_data_root(code1,data)
        buf=io.BytesIO();Image.new('RGB',(2,2),'green').save(buf,format='PNG')
        asset=site.upload_image(data,buf.getvalue())['asset_id']
        site.save_site(data,dict(site.DEFAULT,site_name='Persistent synthetic site',slogan='Keep this',avatar=asset),expected_revision=0)
        self.root=code1
        before=(await self.request('/api/v1/site'))[2]
        shutil.rmtree(code1)
        code2=data.parent/'code2';code2.mkdir();bind_data_root(code2,data)
        self.root=code2
        self.assertEqual((await self.request('/api/v1/site'))[2],before)
        self.assertEqual((await self.request('/site-assets/'+asset))[0],200)

    async def test_administrator_login_profiles_and_credential_invalidation(self):
        from opsfeast.web.app import create_app
        app=create_app(self.root,edit_token='synthetic-bootstrap-capability')
        token_header=(b'authorization',b'Bearer synthetic-bootstrap-capability')
        content=(b'content-type',b'application/json')
        password='測試專用維運基地密碼🦉123'
        async def call(path,method='GET',data=None,headers=()):
            return await self.request(path,method,body=json.dumps(data).encode() if data is not None else b'',headers=[content,*headers],app=app)
        self.assertEqual((await call('/api/v1/profiles'))[0],401)
        self.assertEqual((await call('/settings/profiles'))[0],200)
        self.assertEqual((await call('/api/v1/profiles',headers=[token_header]))[0],401)
        payload={'username':'synthetic','password':password,'expected_revision':0}
        self.assertEqual((await call('/api/v1/admin/bootstrap','POST',payload))[0],401)
        self.assertEqual((await call('/api/v1/admin/bootstrap','POST',payload,[token_header]))[0],200)
        self.assertEqual((await call('/settings/profiles'))[0],200)
        self.assertEqual((await call('/api/v1/profiles'))[0],401)
        self.assertEqual((await call('/api/v1/admin/bootstrap','POST',payload,[token_header]))[0],409)
        public=json.loads((await call('/api/v1/auth/status'))[2]);self.assertIsNone(public['username'])
        for path in ('/workspace','/work','/logs','/skills','/recipes/data','/recipe-plate'):
            self.assertEqual((await call(path))[0],303)
        self.assertEqual((await call('/api/v1/auth/login','POST',{'username':'synthetic','password':'wrong'}))[0],401)
        status,headers,_=await call('/api/v1/auth/login','POST',{'username':'synthetic','password':password})
        self.assertEqual(status,200)
        self.assertIn(b'HttpOnly',headers[b'set-cookie']);self.assertIn(b'SameSite=strict',headers[b'set-cookie'])
        cookie=(b'cookie',headers[b'set-cookie'].split(b';')[0])
        self.assertTrue(json.loads((await call('/api/v1/auth/status',headers=[cookie]))[2])['authenticated'])
        state=json.loads((await call('/api/v1/profiles',headers=[cookie]))[2])
        status,_,body=await call('/api/v1/profiles','POST',{'name':'main','namespace':None,'expected_revision':state['revision']},[cookie])
        self.assertEqual(status,200,body)
        created=json.loads(body);self.assertEqual(created['default_profile'],'main')
        self.assertEqual((await call('/api/v1/profiles/default','PUT',{'name':'main','expected_revision':state['revision']},[cookie]))[0],409)
        foreign=[cookie,(b'origin',b'https://untrusted.example')]
        self.assertEqual((await call('/api/v1/profiles/default','PUT',{'name':'main','expected_revision':created['revision']},foreign))[0],403)
        self.assertEqual((await call('/api/v1/admin','PUT',{'username':'synthetic2','password':'Synthetic-test-password-002','current_password':'wrong','expected_revision':1},[cookie]))[0],401)
        self.assertEqual((await call('/api/v1/admin','PUT',{'username':'synthetic2','password':'Synthetic-test-password-002','current_password':password,'expected_revision':1},[cookie]))[0],200)
        self.assertEqual((await call('/api/v1/profiles',headers=[cookie]))[0],401)
        self.assertEqual((await call('/login',headers=[cookie]))[0],200)
        self.assertEqual((await call('/api/v1/admin',headers=[token_header]))[0],401)

    async def test_authenticated_login_redirect_and_session_boundaries(self):
        from opsfeast import admin
        from opsfeast.web.app import create_app
        from opsfeast.web.security import Sessions, cookie_names
        from unittest.mock import patch
        from urllib.parse import quote
        password = 'Synthetic-test-password-001'
        admin.configure(self.root, username='synthetic', password=password, expected_revision=0)
        app = create_app(self.root, agent_token='a' * 32, edit_token='synthetic-edit')
        self.assertEqual((await self.request('/login', app=app))[0], 200)
        for value in ('Bearer ' + 'a' * 32, 'Bearer synthetic-edit'):
            self.assertEqual((await self.request('/login', headers=[(b'authorization', value.encode())], app=app))[0], 200)
        payload = json.dumps({'username':'synthetic', 'password':password}).encode()
        status, headers, _ = await self.request('/api/v1/auth/login', 'POST', body=payload,
            headers=[(b'content-type', b'application/json')], app=app)
        self.assertEqual(status, 200)
        cookie = [(b'cookie', headers[b'set-cookie'].split(b';')[0])]
        sid = '11af0ac8-f21c-49ec-a5de-8f99d8116aac'
        valid = ['/recipes?profile=main&recipe=%3Afinance%2Frate', '/recipes?status=draft&category=network', '/recipe-plate?profile=main&add=%3Afinance%2Frate', '/recipe-plate?run=fixture', '/recipe-plate?history=1', '/settings/profiles', '/settings/site', '/setup', '/hosts', '/logs?profile=main&result=fixture',
                 '/hosts?profile=lab&host=web-01&view=settings', '/interactive', '/interactive?work=' + sid]
        valid += ['/console/' + sid + suffix + '?profile=lab&host_id=web-01'
                  for suffix in ('', '/history', '/blocks/' + sid, '/history/blocks/' + sid)]
        invalid = ['/recipe-plate?run=a&run=b', '/recipe-plate?command=bad', '/recipes?run=old-route', '/recipe-plate#bad', '', 'https://untrusted.example', '//untrusted.example', '//[', '/login',
                   '/settings/profiles/../site', '/hosts?redirect=https://untrusted.example',
                   '/console/' + sid + '?profile=a&profile=b', '/console/' + sid + '#bad',
                   '/hosts\\evil', '/hosts\n']
        for destination in [None, *valid, *invalid]:
            with self.subTest(destination=destination):
                path = '/login' + ('?next=' + quote(destination, safe='') if destination is not None else '')
                status, headers, _ = await self.request(path, headers=cookie, app=app)
                self.assertEqual(status, 303)
                self.assertEqual(headers[b'location'].decode(), destination if destination in valid else '/workspace')
                self.assertEqual(headers[b'cache-control'], b'no-store')
        self.assertEqual((await self.request('/workspace', headers=cookie, app=app))[0], 200)
        with patch.object(Sessions, 'authenticated', return_value=False):
            self.assertEqual((await self.request('/login', headers=cookie, app=app))[0], 200)
        name, _ = cookie_names(self.root)
        self.assertEqual((await self.request('/login', headers=[(b'cookie', (name + '=invalid').encode())], app=app))[0], 200)
        await self.request('/api/v1/auth/logout', 'POST', headers=cookie, app=app)
        self.assertEqual((await self.request('/login', headers=cookie, app=app))[0], 200)

    async def test_logout_session_expiry_and_login_rate_limit(self):
        from opsfeast.web.app import create_app
        from opsfeast import admin
        from opsfeast.web.security import Sessions
        admin.configure(self.root,username='synthetic',password='Synthetic-test-password-001',expected_revision=0)
        app=create_app(self.root)
        payload=json.dumps({'username':'synthetic','password':'Synthetic-test-password-001'}).encode()
        content=[(b'content-type',b'application/json')]
        status,headers,_=await self.request('/api/v1/auth/login','POST',body=payload,headers=content,app=app)
        self.assertEqual(status,200)
        cookie=(b'cookie',headers[b'set-cookie'].split(b';')[0])
        self.assertEqual((await self.request('/api/v1/auth/logout','POST',headers=[cookie],app=app))[0],200)
        self.assertFalse(json.loads((await self.request('/api/v1/auth/status',headers=[cookie],app=app))[2])['authenticated'])
        for _ in range(4):await self.request('/api/v1/auth/login','POST',body=payload,headers=content,app=app)
        self.assertEqual((await self.request('/api/v1/auth/login','POST',body=payload,headers=content,app=app))[0],429)
        sessions=Sessions();token=sessions.issue(1)
        self.assertTrue(sessions.authenticated(token,self.root))
        sessions.items={key:(revision,0) for key,(revision,_) in sessions.items.items()}
        self.assertFalse(sessions.authenticated(token,self.root))

    async def test_interactive_capabilities_and_disabled_default(self):
        from opsfeast.web.app import create_app
        app=create_app(self.root)
        self.assertEqual((await self.request('/interactive',app=app))[0],200)
        self.assertEqual((await self.request('/api/v1/interactive',app=app))[0],503)
        options={'targets':[('synthetic','host')],'operator_token':'operator-test','agent_token':'agent-test'}
        app=create_app(self.root,interactive_options=options)
        self.addCleanup(app.state.interactive.shutdown)
        app.state.interactive.custom_connector=True
        async def call(path='',body=None,role='operator',extra=()):
            headers=[(b'authorization',('Bearer '+role+'-test').encode()),(b'content-type',b'application/json'),*extra]
            return await self.request('/api/v1/interactive'+path,'POST' if body is not None else 'GET',body=json.dumps(body).encode() if body is not None else b'',headers=headers,app=app)
        self.assertEqual((await self.request('/api/v1/interactive',app=app))[0],401)
        self.assertEqual((await call(extra=[(b'origin',b'http://elsewhere.invalid')]))[0],403)
        self.assertEqual((await call(body={'profile':'synthetic','host_id':'host','goal':'test'},role='agent'))[0],403)
        status,_,body=await call(body={'profile':'synthetic','host_id':'host','goal':'test'})
        self.assertEqual(status,200);work=json.loads(body)['state']['work_id']
        payload={'request_id':'plan-test-001','title':'test','approval_mode':'each','steps':[{'command':'printf safe','purpose':'test','checkpoint':True,'timeout':5}]}
        self.assertEqual((await call('/'+work+'/plan',payload,'agent'))[0],200)
        state=json.loads((await call('/'+work))[2])['state'];plan=state['plan']['plan_id']
        invalid={**payload,'request_id':'bad-lines-001','steps':[{**payload['steps'][0],'command':'hostname\nid -un'}]}
        invalid_status,_,invalid_body=await call('/'+work+'/plan',invalid,'agent')
        self.assertEqual(invalid_status,409)
        self.assertEqual(json.loads(invalid_body)['detail'],'command_must_be_single_line')
        self.assertEqual(json.loads((await call('/'+work))[2])['state']['plan']['plan_id'],plan)
        self.assertEqual((await call('/'+work+'/approve',{'request_id':'approve-test','plan_id':plan},'agent'))[0],403)
        self.assertIsNone(app.state.interactive.worker)
        for asset in ('interactive.mjs','interactive-state.mjs','interactive.css'):
            self.assertEqual((await self.request('/assets/'+asset,app=app))[0],200)
        self.assertEqual((await call('/'+work+'/feedback',{'request_id':'feedback-test','text':'comment'},'agent'))[0],200)

    async def test_shared_console_sources_and_view_assets(self):
        import uuid
        from opsfeast.web.app import create_app
        app=create_app(self.root,console_options={'writer_token':'w','reader_token':'r'})
        sid=str(uuid.uuid4())
        async def call(path='',body=None,token='w'):
            return await self.request('/api/v1/console-sessions'+path,'POST' if body is not None else 'GET',
                body=json.dumps(body).encode() if body is not None else b'',
                headers=[(b'authorization',('Bearer '+token).encode()),(b'content-type',b'application/json')],app=app)
        body=dict(session_id=sid,title='Synthetic shared investigation',host_id='Shared task',work_id=None,
            targets=[dict(profile='lab',host_id=host,icon='🖥') for host in ('guest','hypervisor')])
        self.assertEqual((await call(body=body,token='r'))[0],401)
        created=json.loads((await call(body=body))[2])
        self.assertEqual([t['id'] for t in created['session']['targets']],['lab / guest','lab / hypervisor'])
        for host in ('guest','hypervisor'):
            block=dict(event_id=str(uuid.uuid4()),block_id=str(uuid.uuid4()),kind='stdout',title='Synthetic',text=host,form=None,target_id='lab / '+host)
            self.assertEqual((await call('/'+sid+'/blocks',block))[0],200)
        snap=json.loads((await call('/'+sid,token='r'))[2])
        self.assertEqual([b['target_id'] for b in snap['blocks']],['lab / guest','lab / hypervisor'])
        before=snap['seq']
        block.update(event_id=str(uuid.uuid4()),block_id=str(uuid.uuid4()),target_id='wrong / guest')
        self.assertEqual((await call('/'+sid+'/blocks',block))[0],409)
        self.assertEqual(json.loads((await call('/'+sid,token='r'))[2])['seq'],before)
        self.assertEqual((await self.request('/assets/console-host-focus.mjs',app=app))[0],200)

    async def test_console_blocks_login_range_form_and_agent_responses(self):
        import uuid
        from opsfeast.web.app import create_app
        from opsfeast import admin
        app=create_app(self.root,console_options={'writer_token':'w','reader_token':'r'})
        sid=str(uuid.uuid4());bid=str(uuid.uuid4());fid=str(uuid.uuid4())
        async def call(path='',body=None,token='w',cookie=None,origin=None):
            headers=[(b'authorization',('Bearer '+token).encode()),(b'content-type',b'application/json')]
            if cookie:headers.append((b'cookie',cookie))
            if origin:headers.append((b'origin',origin.encode()))
            return await self.request('/api/v1/console-sessions'+path,'POST' if body is not None else 'GET',body=json.dumps(body).encode() if body is not None else b'',headers=headers,app=app)
        body={'session_id':sid,'title':'fixture','host_id':'synthetic','work_id':None}
        self.assertEqual((await call(body=body,token='r'))[0],401)
        self.assertEqual((await call(body=body,origin='http://elsewhere.invalid'))[0],403)
        self.assertEqual((await call(body=body))[0],200)
        block={'event_id':str(uuid.uuid4()),'block_id':bid,'kind':'stdout','title':'Long output','text':'文'*1000,'form':None}
        self.assertEqual((await call('/'+sid+'/blocks',block))[0],200)
        snapshot=json.loads((await call('/'+sid,token='r'))[2]);self.assertEqual(len(snapshot['blocks']),1)
        page=json.loads((await call('/'+sid+'/blocks/'+bid+'/content?limit=256',token='r'))[2]);self.assertEqual(page['next_offset'],255)
        self.assertEqual((await self.request('/console/'+sid,app=app))[0],303)
        admin.configure(self.root,username='synthetic',password='fixture-only-123',expected_revision=0)
        login=await self.request('/api/v1/auth/login','POST',body=json.dumps({'username':'synthetic','password':'fixture-only-123'}).encode(),headers=[(b'content-type',b'application/json')],app=app)
        cookie=login[1][b'set-cookie'].split(b';')[0]
        self.assertEqual((await self.request('/console/'+sid,headers=[(b'cookie',cookie)],app=app))[0],200)
        self.assertEqual((await self.request('/console/'+sid+'/blocks/'+bid,headers=[(b'cookie',cookie)],app=app))[0],200)
        for suffix in ('/history','/history/blocks/'+bid):
            path='/console/'+sid+suffix+'?profile=lab&host_id=web-01'
            status,headers,_=await self.request(path,app=app)
            self.assertEqual(status,303)
            from urllib.parse import parse_qs, urlsplit
            self.assertEqual(parse_qs(urlsplit(headers[b'location'].decode()).query)['next'],[path])
            before=app.state.console_records.snapshot(sid)
            self.assertEqual((await self.request(path,headers=[(b'cookie',cookie)],app=app))[0],200)
            self.assertEqual(app.state.console_records.snapshot(sid),before)
        schema={'fields':[],'choices':[{'id':'yes','label':'Yes'}],'expires_at':None}
        self.assertEqual((await call('/'+sid+'/blocks',{**block,'event_id':str(uuid.uuid4()),'block_id':fid,'kind':'form','form':schema}))[0],200)
        reply={'event_id':str(uuid.uuid4()),'revision':1,'choice':'yes','values':{}}
        path='/'+sid+'/blocks/'+fid+'/responses'
        self.assertEqual((await call(path,reply))[0],401)
        self.assertEqual((await call(path,reply,cookie=cookie,origin='http://elsewhere.invalid'))[0],403)
        self.assertEqual((await call(path,reply,cookie=cookie))[0],200)
        replies=json.loads((await call('/'+sid+'/responses?after=0&wait=0'))[2])
        self.assertEqual(len(replies['responses']),1)
        self.assertEqual(replies['responses'][0]['response']['actor'],'synthetic')
        self.assertEqual((await call(path,{**reply,'event_id':str(uuid.uuid4())},cookie=cookie))[0],409)
        self.assertEqual((await call('/'+sid+'/stream?after=99',token='r'))[0],409)

    async def test_host_console_history_requires_admin_and_exact_registered_scope(self):
        import uuid
        from opsfeast.web.app import create_app
        from opsfeast import admin
        for name in ('lab','other'):
            (self.root/name).mkdir()
            (self.root/name/'hosts.yaml').write_text('hosts:\n  web-01:\n    connection:\n      local: true\n  empty:\n    connection:\n      local: true\n')
        (self.root/'.opsfeast.yaml').write_text(json.dumps({'schema_version':2,'default_profile':'lab',
            'profiles':{name:{'root':name} for name in ('lab','other')}}))
        app=create_app(self.root,edit_token='site',console_options={'writer_token':'w','reader_token':'r'})
        records=app.state.console_records
        ids=[]
        for scope in ('lab / web-01','other / web-01','lab / web-010'):
            sid=str(uuid.uuid4());ids.append(sid)
            records.create({'session_id':sid,'title':'saved','host_id':scope,'work_id':None})
        records.add_block(ids[0],{'event_id':str(uuid.uuid4()),'block_id':str(uuid.uuid4()),'kind':'stdout','title':'output','text':'not in history','form':None})
        path='/api/v1/console-sessions?profile=lab&host_id=web-01&limit=1'
        for token in (None,'site','w','r'):
            headers=[] if token is None else [(b'authorization',('Bearer '+token).encode())]
            self.assertEqual((await self.request(path,headers=headers,app=app))[0],401)
        admin.configure(self.root,username='synthetic',password='fixture-only-123',expected_revision=0)
        login=await self.request('/api/v1/auth/login','POST',body=json.dumps({'username':'synthetic','password':'fixture-only-123'}).encode(),headers=[(b'content-type',b'application/json')],app=app)
        cookie=[(b'cookie',login[1][b'set-cookie'].split(b';')[0])]
        status,_,raw=await self.request(path,headers=cookie,app=app)
        self.assertEqual(status,200);data=json.loads(raw)
        self.assertEqual((data['profile'],data['host_id']),('lab','web-01'))
        self.assertEqual([s['session_id'] for s in data['sessions']],[ids[0]])
        self.assertNotIn(b'not in history',raw)
        self.assertEqual((await self.request(path,headers=cookie+[(b'origin',b'http://elsewhere.invalid')],app=app))[0],403)
        for query in ('profile=missing&host_id=web-01','profile=lab&host_id=missing','profile=&host_id=web-01','profile=lab&host_id=web-01&limit=0','profile=lab&host_id=web-01&limit=101'):
            self.assertEqual((await self.request('/api/v1/console-sessions?'+query,headers=cookie,app=app))[0],422)
        self.assertEqual((await self.request(path+'&before='+ids[1],headers=cookie,app=app))[0],409)
        empty=json.loads((await self.request('/api/v1/console-sessions?profile=lab&host_id=empty',headers=cookie,app=app))[2])
        self.assertEqual(empty['sessions'],[])
        self.assertEqual(records.snapshot(ids[0])['seq'],1)

    async def test_console_activity_writer_authentication_restore_and_input_clear(self):
        import uuid
        from opsfeast.web.app import create_app
        app=create_app(self.root,console_options={'writer_token':'w','reader_token':'r'})
        sid=str(uuid.uuid4());records=app.state.console_records
        records.create({'session_id':sid,'title':'fixture','host_id':'test','work_id':None})
        path='/api/v1/console-sessions/'+sid
        body={'event_id':str(uuid.uuid4()),'state':'thinking','lease_seconds':120}
        async def report(token='w',extra=()):
            return await self.request(path+'/activity','POST',body=json.dumps(body).encode(),
                headers=[(b'authorization',('Bearer '+token).encode()),(b'content-type',b'application/json'),*extra],app=app)
        self.assertEqual((await report('r'))[0],401)
        self.assertEqual((await report(extra=[(b'origin',b'http://elsewhere.invalid')]))[0],403)
        self.assertEqual((await report())[0],200)
        snapshot=json.loads((await self.request(path,headers=[(b'authorization',b'Bearer r')],app=app))[2])
        self.assertEqual(snapshot['session']['activity']['state'],'thinking');self.assertEqual(snapshot['blocks'],[])
        self.assertEqual(records.events(sid,0)[0]['type'],'activity.updated')
        body['lease_seconds']=301;body['event_id']=str(uuid.uuid4())
        self.assertEqual((await report())[0],409)
        records.add_block(sid,{'event_id':str(uuid.uuid4()),'block_id':str(uuid.uuid4()),'kind':'command','title':'input','text':'pwd','form':None})
        self.assertEqual(records.snapshot(sid)['session']['activity']['state'],'idle')
        reader_headers=[(b'authorization',b'Bearer r')]
        code, _, raw=await self.request(path+'?page=1',headers=reader_headers,app=app)
        self.assertEqual(code,200)
        page=json.loads(raw)
        self.assertEqual(page['pagination'],{'page':1,'page_size':2000,'total_pages':1,'total_blocks':1})
        bid=page['blocks'][0]['id']
        code, _, raw=await self.request(path+'?block_id='+bid,headers=reader_headers,app=app)
        self.assertEqual(code,200)
        self.assertEqual([row['id'] for row in json.loads(raw)['blocks']],[bid])
        self.assertEqual((await self.request(path+'?page=2',headers=reader_headers,app=app))[0],404)

    async def test_console_sse_covers_snapshot_to_stream_race_and_new_delta(self):
        import uuid
        from types import SimpleNamespace
        from opsfeast.web.app import create_app
        app=create_app(self.root,console_options={'writer_token':'w','reader_token':'r'})
        records=app.state.console_records;sid=str(uuid.uuid4());bid=str(uuid.uuid4())
        records.create({'session_id':sid,'title':'SSE fixture','host_id':'synthetic','work_id':None})
        cursor=records.snapshot(sid)['seq']
        records.add_block(sid,{'event_id':str(uuid.uuid4()),'block_id':bid,'title':'stream','kind':'stdout','text':'first','form':None})
        async def disconnected():return False
        req=SimpleNamespace(headers={'authorization':'Bearer r'},cookies={},is_disconnected=disconnected)
        route=next(r for r in app.routes if getattr(r,'path','')=='/api/v1/console-sessions/{session_id}/stream')
        response=await route.endpoint(sid,req,cursor);iterator=response.body_iterator
        try:
            first=await asyncio.wait_for(anext(iterator),2);self.assertIn('first',first)
            records.append(sid,bid,{'event_id':str(uuid.uuid4()),'offset':5,'text':' second'})
            second=await asyncio.wait_for(anext(iterator),2);self.assertIn('first second',second);self.assertIn('id: 2',second)
        finally:await iterator.aclose()

    async def test_console_http_commit_wakes_waiting_sse_without_poll_delay(self):
        import uuid
        from types import SimpleNamespace
        from unittest.mock import patch
        from opsfeast.web.app import create_app
        app=create_app(self.root,console_options={'writer_token':'w','reader_token':'r'})
        records=app.state.console_records;sid=str(uuid.uuid4());bid=str(uuid.uuid4())
        records.create({'session_id':sid,'title':'Live SSE','host_id':'synthetic','work_id':None})
        async def disconnected():return False
        req=SimpleNamespace(headers={'authorization':'Bearer r'},cookies={},is_disconnected=disconnected)
        route=next(r for r in app.routes if getattr(r,'path','')=='/api/v1/console-sessions/{session_id}/stream')
        response=await route.endpoint(sid,req,0);iterator=response.body_iterator
        self.assertEqual(response.headers['cache-control'],'no-cache')
        waiting=asyncio.Event();loop=asyncio.get_running_loop();original=records.events
        def read(*args):
            result=original(*args)
            if not result:loop.call_soon_threadsafe(waiting.set)
            return result
        pending=None
        try:
            with patch('opsfeast.web.console_api.STREAM_RECHECK_SECONDS',30), patch.object(records,'events',side_effect=read):
                pending=asyncio.create_task(anext(iterator))
                await asyncio.wait_for(waiting.wait(),2)
                body={'event_id':str(uuid.uuid4()),'block_id':bid,'title':'command','kind':'command',
                      'text':'synthetic> sleep 30','form':None}
                status,_,_=await self.request('/api/v1/console-sessions/'+sid+'/blocks','POST',
                    body=json.dumps(body).encode(),headers=[(b'authorization',b'Bearer w'),(b'content-type',b'application/json')],app=app)
                self.assertEqual(status,200)
                event=await asyncio.wait_for(pending,2)
                self.assertIn('synthetic> sleep 30',event)
                self.assertIn('streaming',event)
        finally:
            if pending and not pending.done():
                pending.cancel()
                try:await pending
                except asyncio.CancelledError:pass
            await iterator.aclose()



if __name__ == "__main__":
    unittest.main()
