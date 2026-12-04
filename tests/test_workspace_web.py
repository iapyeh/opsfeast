"""Credential-free Web data tests; no managed hosts, recipe imports or writes."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_web_preview as fixtures


@unittest.skipUnless(fixtures.WEB_AVAILABLE, 'optional Web dependencies not installed')
class WorkspaceWebTests(unittest.IsolatedAsyncioTestCase):
    setUp = fixtures.WebPreviewTests.setUp
    request = fixtures.WebPreviewTests.request

    def initialize(self):
        from opsfeast import Instance, admin
        from opsfeast.web.app import create_app
        with redirect_stdout(io.StringIO()):
            profile = Instance.open(self.root).init_profile()
        admin.configure(self.root, username='synthetic', password='fixture', expected_revision=0)
        (self.root / 'VERSION').write_text('0.0.fixture')
        return profile, create_app(self.root, agent_token='a' * 32)

    async def get(self, app, path, authorized=True):
        headers = [(b'authorization', b'Bearer ' + b'a' * 32)] if authorized else []
        status, _, body = await self.request(path, headers=headers, app=app)
        return status, json.loads(body)

    async def test_activity_grid_can_apply_inline_row_heights(self):
        _, app = self.initialize()
        auth = [(b'authorization', b'Bearer ' + b'a' * 32)]
        for path, headers, expected_status, uses_widget in (
            ('/logs', auth, 200, True),
            ('/logs?offset=25', auth, 200, True),
            ('/logs?entry=plate-fixture', auth, 200, True),
            ('/logs?result=fixture', auth, 200, False),
            ('/logs', [], 303, False),
        ):
            with self.subTest(path=path, status=expected_status):
                status, response_headers, _ = await self.request(path, headers=headers, app=app)
                self.assertEqual(status, expected_status)
                policy = response_headers[b'content-security-policy']
                self.assertIn(b"script-src 'self';", policy)
                self.assertEqual(b"style-src-attr 'unsafe-inline';" in policy, uses_widget)

    async def delete_activity(self, app, *items, profile='main', confirmed=True, authorized=True):
        headers = [(b'content-type', b'application/json')]
        if authorized:
            headers.append((b'authorization', b'Bearer ' + b'a' * 32))
        status, _, payload = await self.request(
            '/api/v1/workspace/logs/delete?profile=' + profile, method='POST', app=app, headers=headers,
            body=json.dumps({'confirmed': confirmed, 'items': [{'kind': kind, 'id': identity}
                                                                for kind, identity in items]}).encode())
        return status, json.loads(payload)

    def saved_activity(self, profile, hosts, *, plate=None, complete=True, baseline=None, trigger="manual"):
        from uuid import uuid4
        from observation_runs import finish, record_execution, record_result, start
        from retention_store import envelope, now, save
        root = profile.root
        reference = 'system/inventory/system'
        run = start(root, [{'host_id': host} for host in hosts], reference, web_run_id=plate, trigger=trigger)
        raw_dir = root / 'observations'
        raw_dir.mkdir(exist_ok=True)
        raw_files, record_ids = [], []
        for host in hosts:
            source, meal = str(uuid4()), str(uuid4())
            record_id = 'fixture:' + host + ':' + source
            record = envelope(root, 'observation', host, 'inventory-system', now(), {'status': 'success'},
                              identifier=record_id, reference=reference)
            save(root, record, refresh=False)
            member = {'host_id': host, 'status': 'success', 'source_observation_id': source,
                      'meal_run_id': meal, 'execution_access_mode': 'read', 'observation_run_id': run,
                      'recipe': {'id': 'inventory-system', 'reference': reference},
                      'retention': {'status': 'stored', 'record_id': record_id}}
            member_file = raw_dir / ('recipe-run-' + source + '.json')
            member_file.write_text(json.dumps(member))
            wrapper_file = raw_dir / ('meal-run-' + meal + '.json')
            wrapper_file.write_text(json.dumps({'host_id': host, 'status': 'success',
                'meal_run_id': meal, 'recipe': {'id': 'recipe-meal', 'reference': reference},
                'children': [member]}))
            raw_files.extend([member_file, wrapper_file])
            record_ids.append(record_id)
            record_result(root, run, host, {'status': 'success', 'retention': member['retention']})
        if baseline:
            from observation_runs import _save, show
            from retention_store import locked
            with locked(root):
                state = show(root, run)
                state['targets'][0]['baseline_record_ids'] = [baseline]
                _save(root, state)
        if complete:
            finish(root, run)
            record_execution(root, run, 0, 'skipped')
        return run, raw_files, record_ids

    async def test_activity_delete_by_date_reviews_all_plates_and_keeps_later_and_standalone_runs(self):
        profile, app = self.initialize()
        from uuid import uuid4
        from observation_runs import list_runs

        service = app.state.recipe_runs
        profile.instance.init_profile('other')

        def plate(stamp, *, owner='main', publication='success'):
            row = {'id': str(uuid4()), 'profile': owner, 'profile_binding': service._profile_binding(owner),
                   'state': 'completed', 'created_at': stamp, 'completed_at': '2026-11-30T05:00:00Z',
                   'publication': {'status': publication}, 'tasks': []}
            service._save(row)
            return row['id']

        boundary = plate('2026-11-29T15:59:59.999999Z')
        later = plate('2026-11-29T16:00:00Z')
        active = plate('2026-11-28T08:00:00Z', publication='queued')
        foreign = plate('2026-11-28T08:00:00Z', owner='other')
        old = [plate('2026-11-28T08:00:00Z') for _ in range(250)]
        batch, files, retained = self.saved_activity(profile, ['node'], plate=boundary)
        standalone, standalone_files, _ = self.saved_activity(profile, ['node'])
        endpoint = '/api/v1/workspace/logs/delete'
        preview_path = endpoint + '/preview?profile=main&kind=plate&through_date='
        self.assertEqual((await self.get(app, preview_path + '2026-11-29', authorized=False))[0], 401)
        self.assertEqual((await self.get(app, preview_path + '2026-11-31'))[0], 422)
        self.assertEqual((await self.get(app, preview_path + '20261129'))[0], 422)
        status, preview = await self.get(app, preview_path + '2026-11-29')
        self.assertEqual((status, preview['count'], preview['skipped']['in_progress']), (200, 251, 1))
        self.assertTrue(all(path.exists() for path in files))

        async def confirm(selection, confirmed=True):
            headers = [(b'content-type', b'application/json'), (b'authorization', b'Bearer ' + b'a' * 32)]
            status, _, payload = await self.request(endpoint + '?profile=main', method='POST', app=app,
                headers=headers, body=json.dumps({'confirmed': confirmed, 'through_date': '2026-11-29', 'kind': 'plate',
                                                'selection_digest': selection['selection_digest']}).encode())
            return status, json.loads(payload)

        added = plate('2026-11-28T08:00:00Z')
        self.assertEqual((await confirm(preview, confirmed=False))[0], 422)
        self.assertEqual(await confirm(preview), (409, {'detail': 'activity_date_selection_changed'}))
        self.assertTrue(all(path.exists() for path in files))
        _, preview = await self.get(app, preview_path + '2026-11-29')
        later_plate = service.show(later, 'main')
        service._save({**later_plate, 'tasks': [{'result': {'observation_run_id': batch}}]})
        self.assertEqual(await confirm(preview), (409, {'detail': 'activity_date_selection_changed'}))
        self.assertTrue(all(path.exists() for path in files))
        service._save(later_plate)
        status, result = await confirm(preview)
        self.assertEqual((status, result['status']), (200, 'deleted'))
        self.assertCountEqual(result['plates'], [boundary, added, *old])
        self.assertEqual(result['runs'], [batch])
        self.assertEqual(result['records'], retained)
        self.assertTrue(all(not path.exists() for path in files))
        self.assertTrue(all(path.exists() for path in standalone_files))
        self.assertEqual([row['run_id'] for row in list_runs(profile.root)], [standalone])
        self.assertTrue(all(service._path(key).exists() for key in (later, active, foreign)))

    async def test_activity_date_includes_unlinked_host_collections(self):
        from uuid import uuid4
        from retention_store import envelope, records, save

        profile, app = self.initialize()
        (profile.root / 'hosts.yaml').write_text('hosts: {node: {connection: {local: true}}}\n')
        directory = profile.root / 'observations'
        directory.mkdir(exist_ok=True)
        reference = 'system/inventory/overview'
        cutoff = '2026-11-29'
        old = '2026-11-29T15:59:59+00:00'
        later = '2026-11-29T16:00:00+00:00'

        def collection(stamp=old, *, raw=True, retain=True, mode='read', **links):
            source = str(uuid4())
            identity = f'fixture:{source}'
            if retain:
                row = envelope(profile.root, 'observation', 'node', 'inventory-overview', stamp,
                               {'status': 'success'}, identity, reference=reference)
                row['retention_provenance'] = {'contract_version': '0.1.0', 'source_observation_id': source,
                    'execution_access_mode': mode, 'raw_sha256': 'a' * 64, 'snapshot_sha256': None,
                    'retention_recipe_version': None}
                save(profile.root, row, refresh=False)
            path = directory / f'{source}.json' if raw else None
            if path:
                path.write_text(json.dumps({'host_id': 'node', 'recipe': {'reference': reference},
                    'source_observation_id': source, 'observed_at': stamp, 'status': 'success',
                    'retention': {'record_id': identity}, 'execution_access_mode': mode, **links}))
            return identity, path

        paired, paired_path = collection()
        _, raw_only = collection(retain=False)
        retained_only, _ = collection(raw=False)
        survivors = [collection(later), collection(mode='write'), collection(web_run_id=str(uuid4())),
                     collection(observation_run_id=str(uuid4())), collection()]
        journal = envelope(profile.root, 'operation', 'node', 'fixture', old,
                           {'phase': 'intent', 'access_mode': 'write', 'status': 'unknown',
                            'verification_observation_ids': [survivors[-1][0]]})
        save(profile.root, journal, refresh=False)
        endpoint = '/api/v1/workspace/logs/delete'
        preview_path = f'{endpoint}/preview?profile=main&through_date={cutoff}'
        _, first = await self.get(app, preview_path)
        self.assertEqual((first['count'], first['counts']['legacy']), (3, 3))
        self.assertEqual((await self.get(app, preview_path + '&kind=console'))[1]['count'], 0)
        self.assertEqual((await self.get(app, preview_path + '&kind=plate'))[1]['count'], 0)
        self.assertEqual((await self.get(app, preview_path + '&kind=recipe'))[1]['count'], 3)

        async def confirm(preview, confirmed=True):
            headers = [(b'content-type', b'application/json'), (b'authorization', b'Bearer ' + b'a' * 32)]
            status, _, body = await self.request(endpoint + '?profile=main', method='POST', app=app,
                headers=headers, body=json.dumps({'confirmed': confirmed, 'through_date': cutoff,
                    'kind': 'all', 'selection_digest': preview['selection_digest']}).encode())
            return status, json.loads(body)

        self.assertEqual((await confirm(first, confirmed=False))[0], 422)
        raw_only.write_text(raw_only.read_text() + '\n')
        self.assertEqual(await confirm(first), (409, {'detail': 'activity_date_selection_changed'}))
        self.assertTrue(paired_path.exists())
        _, updated = await self.get(app, preview_path)
        status, receipt = await confirm(updated)
        self.assertEqual((status, receipt['status']), (200, 'deleted'))
        self.assertCountEqual(receipt['records'], [paired, retained_only])
        self.assertCountEqual(receipt['raw_results'], [f'observations/{path.name}' for path in (paired_path, raw_only)])
        self.assertFalse(paired_path.exists() or raw_only.exists())
        self.assertTrue(all(path.exists() for _, path in survivors))
        self.assertCountEqual([row['record_id'] for row in records(profile.root)],
                              [journal['record_id'], *(identity for identity, _ in survivors)])
        self.assertEqual((await self.get(app, preview_path))[1]['count'], 0)

    async def test_activity_date_kind_selects_only_matching_components_and_defaults_to_all(self):
        from os import getpid
        from uuid import uuid4
        profile, app = self.initialize()
        (profile.root / 'hosts.yaml').write_text('hosts: {node: {connection: {local: true}}}\n')
        service, console = app.state.recipe_runs, app.state.console_records
        stamp = '2026-11-24T02:00:00Z'
        plate = str(uuid4())
        service._save({'id': plate, 'profile': 'main', 'profile_binding': service._profile_binding('main'),
                       'state': 'completed', 'created_at': stamp, 'completed_at': stamp, 'tasks': []})
        _, plate_files, _ = self.saved_activity(profile, ['node'], plate=plate)
        recipe, _, _ = self.saved_activity(profile, ['node'])
        active, _, _ = self.saved_activity(profile, ['node'], complete=False)
        protected, paths, _ = self.saved_activity(profile, ['node'])
        member = json.loads(paths[0].read_text())
        paths[0].write_text(json.dumps({**member, 'execution_access_mode': 'write'}))
        saved_console, busy_console = str(uuid4()), str(uuid4())
        with patch('opsfeast.console_records.now', return_value=stamp):
            for sid in (saved_console, busy_console):
                console.create({'session_id': sid, 'title': 'Fixture', 'host_id': 'main / node', 'work_id': None})
        console.register_worker(busy_console, {'pid': getpid()})

        endpoint = '/api/v1/workspace/logs/delete'
        base = endpoint + '/preview?profile=main&through_date=9999-12-31'
        status, preview = await self.get(app, base)
        self.assertEqual((status, preview['kind'], preview['counts']), (200, 'all', {'plate': 1, 'recipe': 2, 'console': 1}))
        self.assertEqual(preview['skipped'], {'in_progress': 2, 'shared': 0, 'outside_scope': 0, 'interrupted': 0})
        self.assertEqual((await self.get(app, base + '&kind=observation'))[0], 422)
        for kind in ('plate', 'recipe', 'console'):
            status, scoped = await self.get(app, base + '&kind=' + kind)
            self.assertEqual((status, scoped['count'], scoped['counts'][kind]), (200, 2 if kind == 'recipe' else 1, 2 if kind == 'recipe' else 1))

        async def confirm(kind, digest):
            headers = [(b'content-type', b'application/json'), (b'authorization', b'Bearer ' + b'a' * 32)]
            status, _, payload = await self.request(endpoint + '?profile=main', method='POST', app=app,
                headers=headers, body=json.dumps({'confirmed': True, 'through_date': '9999-12-31', 'kind': kind,
                                                'selection_digest': digest}).encode())
            return status, json.loads(payload)

        self.assertEqual(await confirm('recipe', preview['selection_digest']),
                         (409, {'detail': 'activity_date_selection_changed'}))
        _, scoped = await self.get(app, base + '&kind=recipe')
        status, result = await confirm('recipe', scoped['selection_digest'])
        self.assertEqual((status, result['status']), (200, 'deleted'))
        self.assertCountEqual(result['runs'], [recipe, protected])
        self.assertTrue(all(path.exists() for path in plate_files))
        self.assertTrue(all(not path.exists() for path in paths))
        self.assertEqual(console.snapshot(saved_console)['session']['session_id'], saved_console)
        _, preview = await self.get(app, base)
        status, result = await confirm('all', preview['selection_digest'])
        self.assertEqual((status, result['status'], result['plates'], result['console_sessions']),
                         (200, 'deleted', [plate], [saved_console]))
        self.assertEqual(console.snapshot(busy_console)['session']['session_id'], busy_console)
        from observation_runs import list_runs
        self.assertCountEqual([row['run_id'] for row in list_runs(profile.root)], [active])

    async def test_activity_mark_interrupted_requires_confirmation_and_preserves_evidence(self):
        profile, app = self.initialize()
        from observation_runs import _save, show
        from retention_store import locked, records
        from uuid import uuid4

        orphan, files, retained = self.saved_activity(profile, ['node'], complete=False)
        live, _, _ = self.saved_activity(profile, ['node'], complete=False)
        linked, _, _ = self.saved_activity(profile, ['node'], plate=str(uuid4()), complete=False)
        completed, completed_files, completed_records = self.saved_activity(profile, ['node'])
        with locked(profile.root):
            legacy = show(profile.root, orphan)
            legacy.pop('worker_pid')
            _save(profile.root, legacy)
        before = {path: path.read_bytes() for path in files}
        records_before = records(profile.root)

        endpoint = '/api/v1/workspace/logs/interrupt'
        query = '?profile=main&through_date=9999-12-31'
        self.assertEqual((await self.get(app, endpoint + '/preview' + query, authorized=False))[0], 401)
        with patch('opsfeast.activity_deletion._legacy_collectors_present', return_value=True):
            self.assertEqual(await self.get(app, endpoint + '/preview' + query),
                             (409, {'detail': 'activity_interruption_workers_present'}))
        with patch('opsfeast.activity_deletion._legacy_collectors_present', return_value=False):
            status, preview = await self.get(app, endpoint + '/preview' + query)
            self.assertEqual((status, preview['count'], preview['skipped_active']), (200, 1, 1))
            self.assertEqual(show(profile.root, orphan)['status'], 'running')

            async def mark(confirmed, digest):
                header = [(b'content-type', b'application/json'), (b'authorization', b'Bearer ' + b'a' * 32)]
                status, _, response = await self.request(endpoint + '?profile=main', method='POST', app=app,
                    headers=header, body=json.dumps({'confirmed': confirmed, 'through_date': '9999-12-31',
                                                      'selection_digest': digest}).encode())
                return status, json.loads(response)

            self.assertEqual((await mark(False, preview['selection_digest']))[0], 422)
            self.assertEqual(await mark(True, '0'*64),
                             (409, {'detail': 'activity_interruption_selection_changed'}))
            self.assertEqual(show(profile.root, orphan)['status'], 'running')
            status, result = await mark(True, preview['selection_digest'])
            self.assertEqual((status, result['status'], result['runs']), (200, 'interrupted', [orphan]))
        marked = show(profile.root, orphan)
        self.assertEqual(marked['status'], 'interrupted')
        self.assertIsNone(marked['completed_at'])
        self.assertIn('interrupted_at', marked)
        self.assertEqual(marked['targets'], legacy['targets'])
        self.assertEqual(show(profile.root, live)['status'], 'running')
        self.assertEqual(show(profile.root, linked)['status'], 'running')
        self.assertEqual({path: path.read_bytes() for path in files}, before)
        self.assertEqual(records(profile.root), records_before)

        delete_endpoint = '/api/v1/workspace/logs/delete'
        _, all_eligible = await self.get(app, delete_endpoint + '/preview' + query + '&kind=recipe')
        self.assertEqual((all_eligible['count'], all_eligible['skipped']['interrupted']), (1, 1))
        _, eligible = await self.get(app, delete_endpoint + '/preview' + query + '&kind=recipe&include_interrupted=true')
        self.assertEqual((eligible['count'], eligible['skipped']['in_progress']), (2, 2))
        self.assertTrue(all(path.exists() for path in files))
        headers = [(b'content-type', b'application/json'), (b'authorization', b'Bearer ' + b'a' * 32)]
        status, _, response = await self.request(delete_endpoint + '?profile=main', method='POST', app=app,
            headers=headers, body=json.dumps({'confirmed': True, 'through_date': '9999-12-31', 'kind': 'recipe',
                                              'include_interrupted': True,
                                              'selection_digest': eligible['selection_digest']}).encode())
        result = json.loads(response)
        self.assertEqual(status, 200)
        self.assertCountEqual(result['runs'], [orphan, completed])
        self.assertCountEqual(result['records'], retained + completed_records)
        self.assertTrue(all(not path.exists() for path in files + completed_files))

    async def test_activity_delete_excludes_other_requests_until_the_first_returns(self):
        import asyncio
        from threading import Event
        from uuid import uuid4

        _, app = self.initialize()
        entered, release = Event(), Event()
        def in_progress(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise TimeoutError('fixture did not release deletion')
            return {'status': 'deleted'}

        endpoint = '/api/v1/workspace/logs/delete'
        with patch('opsfeast.activity_deletion.delete', side_effect=in_progress) as delete:
            first = asyncio.create_task(self.delete_activity(app, ('plate', str(uuid4()))))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 3))
                self.assertEqual(await self.get(app, endpoint + '/status'), (200, {'busy': True}))
                self.assertEqual((await self.get(app, endpoint + '/status', authorized=False))[0], 401)
                self.assertEqual(await self.delete_activity(app, ('plate', str(uuid4()))),
                                 (409, {'detail': 'activity_delete_busy'}))
                self.assertEqual(await self.get(app, endpoint + '/preview?profile=main&through_date=2026-11-24'),
                                 (409, {'detail': 'activity_delete_busy'}))
                self.assertEqual(delete.call_count, 1)
            finally:
                release.set()
                self.assertEqual(await first, (200, {'status': 'deleted'}))
            self.assertEqual(await self.get(app, endpoint + '/status'), (200, {'busy': False}))

    async def test_activity_delete_stays_busy_after_request_disconnects(self):
        import asyncio
        from threading import Event
        from uuid import uuid4

        _, app = self.initialize()
        entered, release = Event(), Event()
        def in_progress(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise TimeoutError('fixture did not release deletion')
            return {'status': 'deleted'}

        endpoint = '/api/v1/workspace/logs/delete/status'
        with patch('opsfeast.activity_deletion.delete', side_effect=in_progress) as delete:
            first = asyncio.create_task(self.delete_activity(app, ('plate', str(uuid4()))))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 3))
                first.cancel()
                await asyncio.sleep(0)
                self.assertEqual(await self.get(app, endpoint), (200, {'busy': True}))
                self.assertEqual(await self.delete_activity(app, ('plate', str(uuid4()))),
                                 (409, {'detail': 'activity_delete_busy'}))
                self.assertEqual(delete.call_count, 1)
            finally:
                release.set()
            with self.assertRaises(asyncio.CancelledError):
                await first

            async def await_idle():
                while (await self.get(app, endpoint))[1]['busy']:
                    await asyncio.sleep(0.01)
            await asyncio.wait_for(await_idle(), timeout=3)

    async def test_activity_delete_cascades_plate_batches_wrappers_and_retention(self):
        profile, app = self.initialize()
        from uuid import uuid4
        from observation_runs import list_runs
        from opsfeast.staged_execution import Executions, PythonStage
        from retention_consumers import events
        from retention_store import query, records

        reference = 'system/inventory/system'
        (profile.root / 'hosts.yaml').write_text(
            'hosts: {first: {connection: {local: true}}, second: {connection: {local: true}}}\n')
        other, other_files, baseline = self.saved_activity(profile, ['first'])
        plate = str(uuid4())
        batch, files, retained = self.saved_activity(profile, ['first', 'second'], plate=plate, baseline=baseline[0])
        extra, extra_files, extra_retained = self.saved_activity(profile, ['second'])
        store = Executions(profile.root, installation=self.root)
        river = store.begin(reference=reference, title='Synthetic', version='1.0', fingerprint='a' * 64,
                            stages=[{'id': 'collect', 'executor': 'python'}], hosts=['first', 'second'],
                            trigger='cli', web_run_id=plate)['id']
        stage = PythonStage(store, river, {})
        stage.link_observation(batch)
        stage.finish([{'status': 'success'}], 0)
        service = app.state.recipe_runs
        service._save({'id': plate, 'profile': 'main', 'profile_binding': service._profile_binding('main'),
                       'state': 'completed', 'created_at': '2026-11-01T01:00:00Z',
                       'completed_at': '2026-11-01T01:00:00Z', 'publication': {'status': 'success'},
                       'execution_id': river, 'tasks': [{'reference': reference, 'result': {
                           'observation_run_id': extra, 'result_path': str(extra_files[0])}}]})
        _, listing = await self.get(app, '/api/v1/workspace/logs')
        self.assertEqual({(x['activity_kind'], x['id']) for x in listing['items']},
                         {('plate', plate), ('observation', other)})
        self.assertEqual((await self.delete_activity(app, ('plate', plate), authorized=False))[0], 401)
        self.assertEqual((await self.delete_activity(app, ('plate', plate), confirmed=False))[0], 422)
        status, data = await self.delete_activity(app, ('plate', plate), ('observation', batch))
        self.assertEqual((status, data['status']), (200, 'deleted'), data)
        self.assertCountEqual(data['records'], retained + extra_retained)
        self.assertCountEqual(data['runs'], [batch, extra])
        self.assertEqual(data['plates'], [plate])
        self.assertEqual(data['console_sessions'], [river])
        self.assertEqual(data['staged_executions'], [river])
        self.assertEqual(len(data['raw_results']), 6)
        self.assertTrue(all(not path.exists() for path in files + extra_files))
        self.assertTrue(all(path.is_file() for path in other_files))
        self.assertEqual([r['run_id'] for r in list_runs(profile.root)], [other])
        self.assertEqual([r['record_id'] for r in records(profile.root)], baseline)
        self.assertEqual([r['record_id'] for r in query(profile.root)['records']], baseline)
        self.assertCountEqual([event['record_id'] for _, event in events(profile.root)
                              if event['event'] == 'retention.run.deleted'], [batch, extra])
        _, listing = await self.get(app, '/api/v1/workspace/logs')
        self.assertEqual([x['id'] for x in listing['items']], [other])

    async def test_activity_delete_rejects_mixed_active_protected_and_out_of_scope_selections(self):
        from uuid import uuid4
        from observation_runs import publication_lock
        from retention_store import envelope, now, records, save

        profile, app = self.initialize()
        (profile.root / 'hosts.yaml').write_text('hosts: {node: {connection: {local: true}}}\n')
        active, _, _ = self.saved_activity(profile, ['node'], complete=False)
        deletable, files, retained = self.saved_activity(profile, ['node'])
        protected, protected_files, protected_ids = self.saved_activity(profile, ['node'])
        save(profile.root, envelope(profile.root, 'operation', 'node', 'fixture', now(),
              {'phase': 'intent', 'access_mode': 'write', 'status': 'unknown',
               'verification_observation_ids': protected_ids}), refresh=False)
        other_profile = profile.instance.init_profile('other')
        other, _, _ = self.saved_activity(other_profile, ['node'])
        queued = str(uuid4())
        service = app.state.recipe_runs
        service._save({'id': queued, 'profile': 'main', 'profile_binding': service._profile_binding('main'),
                       'state': 'completed', 'completed_at': '2026-11-01T00:00:00Z',
                       'publication': {'status': 'queued'}, 'tasks': []})
        for key, reason in [(('observation', active), 'activity_execution_in_progress'),
                            (('plate', queued), 'activity_execution_in_progress'),
                            (('observation', protected), 'activity_evidence_shared'),
                            (('observation', other), 'activity_selection_changed'),
                            (('console', str(uuid4())), 'activity_selection_changed')]:
            status, data = await self.delete_activity(app, ('observation', deletable), key)
            self.assertEqual((status, data['detail']), (409, reason))
            if key == ('observation', active):
                self.assertEqual(data['blocker_count'], 1)
                self.assertEqual(data['blockers'][0]['id'], active)
                self.assertEqual(data['blockers'][0]['reason'], 'observation_completion_missing')
            if key == ('plate', queued):
                self.assertEqual(data['blockers'][0]['reason'], 'plate_publication_queued')
        with publication_lock(profile.root):
            status, data = await self.delete_activity(app, ('observation', deletable))
            self.assertEqual((status, data['detail']), (409, 'activity_execution_in_progress'))
            self.assertEqual(data['blockers'], [{'reason': 'observation_publication_active'}])
        self.assertTrue(all(path.exists() for path in files + protected_files))
        self.assertTrue(set(retained + protected_ids) <= {row['record_id'] for row in records(profile.root)})

    async def test_activity_delete_uses_terminal_plate_worker_evidence_for_unfinished_children(self):
        profile, app = self.initialize()
        from observation_runs import list_runs
        from opsfeast.staged_execution import Executions, PythonStage
        from uuid import uuid4

        service = app.state.recipe_runs
        plate = str(uuid4())
        store = Executions(profile.root, installation=self.root)
        state = store.begin(reference='feast/plate', title='Synthetic plate', version='1',
                            fingerprint='a' * 64, hosts=['node'], trigger='web',
                            stages=[{'id': 'run', 'executor': 'python'}], execution_id=plate)
        PythonStage(store, state['id'], {})
        run, files, retained = self.saved_activity(profile, ['node'], plate=plate, complete=False)
        record = {'id': plate, 'profile': 'main', 'profile_binding': service._profile_binding('main'),
                  'execution_id': plate, 'state': 'stopped', 'created_at': '2026-11-24T00:00:00Z',
                  'completed_at': '2026-11-24T01:00:00Z', 'publication': {'status': 'success'},
                  'tasks': [{'reference': 'system/inventory/system', 'state': 'stopped',
                             'local_termination': 'unknown'}]}
        service._save(record)
        status, result = await self.delete_activity(app, ('plate', plate))
        self.assertEqual((status, result['blocker_count']), (409, 2))
        self.assertTrue(all(path.exists() for path in files))
        record['tasks'][0]['local_termination'] = 'confirmed'
        service._save(record)
        service.active = plate
        status, result = await self.delete_activity(app, ('plate', plate))
        self.assertEqual(status, 409)
        self.assertIn('plate_active', [blocker['reason'] for blocker in result['blockers']])
        self.assertTrue(all(path.exists() for path in files))
        service.active = None
        status, result = await self.delete_activity(app, ('plate', plate))
        self.assertEqual((status, result['status']), (200, 'deleted'))
        self.assertEqual(result['runs'], [run])
        self.assertEqual(result['records'], retained)
        self.assertEqual(result['staged_executions'], [plate])
        self.assertEqual(list_runs(profile.root), [])
        self.assertTrue(all(not path.exists() for path in files))

    async def test_activity_delete_removes_owned_operation_journals_and_legacy_staged_history(self):
        profile, app = self.initialize()
        from observation_runs import list_runs
        from opsfeast.staged_execution import Executions, PythonStage
        from opsfeast.workflow_river import WorkflowRiver
        from retention_consumers import events
        from retention_store import operation_intent, operation_result, records

        store = Executions(profile.root, installation=self.root)
        owned_ids = []
        for legacy in (False, True):
            run, files, retained = self.saved_activity(profile, ['node'])
            raw = json.loads(files[0].read_text())
            reference = raw['recipe']['reference']
            intent = operation_intent(profile.root, 'node', {'id': raw['recipe']['id'], 'version': '1',
                                      'access_mode': 'write'}, 'a' * 64, [], reference=reference,
                                      source_observation_id=raw['source_observation_id'])
            operation_result(profile.root, intent, {'status': 'partial'}, retained)
            journals = [row['record_id'] for row in records(profile.root)
                        if row['kind'] == 'operation' and row['data']['source_observation_id'] == raw['source_observation_id']]
            owned_ids.extend(journals)
            raw.update(operation_intent_id=intent['record_id'], execution_access_mode='write')
            files[0].write_text(json.dumps(raw))
            key = ('observation', run)
            if legacy:
                staged = store.begin(reference=reference, title='Synthetic audited workflow', version='1',
                                     fingerprint='a' * 64, hosts=['node'], trigger='manual',
                                     stages=[{'id': 'run', 'executor': 'python'}])
                sid = staged['id']
                stage = PythonStage(store, sid, {})
                stage.link_observation(run)
                WorkflowRiver(store.records, profile=profile.name, host_id='node', title='Synthetic',
                              reference=reference, run_id=raw['source_observation_id'], origin='', session_id=sid)
                stage.finish([{'status': 'partial'}], 1)
                store._save({**store.read(sid), 'raw_results_cleanup': 'cleared'})
                for path in files:
                    path.unlink()
                key = ('staged', sid)
            self.assertEqual((await self.delete_activity(app, key, confirmed=False))[0], 422)
            status, result = await self.delete_activity(app, key)
            self.assertEqual((status, result['status']), (200, 'deleted'))
            self.assertCountEqual(result['records'], retained + journals)
            self.assertEqual(result['runs'], [run])
            self.assertTrue(all(not path.exists() for path in files))
            if legacy:
                self.assertEqual(result['console_sessions'], [sid])
                self.assertEqual(result['staged_executions'], [sid])

        self.assertEqual(list_runs(profile.root), [])
        self.assertEqual(records(profile.root), [])
        self.assertCountEqual([event['record_id'] for _, event in events(profile.root)
                               if event['event'] == 'retention.operation.deleted'], owned_ids)

    async def test_activity_delete_partial_retains_activity_for_retry(self):
        profile, app = self.initialize()
        from observation_runs import show

        run, files, retained = self.saved_activity(profile, ['node'])
        with patch('opsfeast.activity_deletion._remove_raw', side_effect=OSError('synthetic I/O error')):
            status, data = await self.delete_activity(app, ('observation', run))
        self.assertEqual((status, data['status']), (200, 'partial'))
        self.assertEqual(data['records'], retained)
        self.assertEqual(data['raw_results'], [])
        self.assertEqual(data['runs'], [])
        self.assertEqual(show(profile.root, run)['status'], 'success')
        self.assertTrue(all(path.exists() for path in files))
        status, data = await self.delete_activity(app, ('observation', run))
        self.assertEqual((status, data['status'], data['runs']), (200, 'deleted', [run]))
        self.assertTrue(all(not path.exists() for path in files))

    async def test_activity_delete_scheduled_batch_waits_for_publication_and_removes_its_error_file(self):
        profile, app = self.initialize()
        from inventory_schedule import lock
        from opsfeast.staged_execution import Executions, PythonStage

        run, files, _ = self.saved_activity(profile, ['node'], trigger='scheduled')
        errors = profile.root / 'inventory-errors'
        errors.mkdir()
        linked = errors / 'linked.json'
        linked.write_text(json.dumps({'observation_run_id': run, 'host_id': 'node'}))
        older = errors / 'older.json'
        older.write_text(json.dumps({'host_id': 'node'}))
        store = Executions(profile.root, installation=self.root)
        state = store.begin(reference='system/inventory/system', title='Synthetic', version='1',
                            fingerprint='a' * 64, hosts=['node'], trigger='scheduled',
                            stages=[{'id': 'run', 'executor': 'python'}])
        stage = PythonStage(store, state['id'], {})
        stage.link_observation(run)
        status, data = await self.delete_activity(app, ('observation', run))
        self.assertEqual((status, data['detail']), (409, 'activity_execution_in_progress'))
        self.assertEqual(data['blockers'][0]['id'], state['id'])
        self.assertEqual(data['blockers'][0]['reason'], 'stage_completion_missing')
        stage.finish([{'status': 'success'}], 0)
        with lock(profile.root) as acquired:
            self.assertTrue(acquired)
            status, data = await self.delete_activity(app, ('staged', state['id']))
            self.assertEqual((status, data['detail']), (409, 'activity_execution_in_progress'))
            self.assertEqual(data['blockers'], [{'reason': 'inventory_dispatch_active'}])
        self.assertTrue(linked.is_file())
        status, data = await self.delete_activity(app, ('staged', state['id']))
        self.assertEqual((status, data['status']), (200, 'deleted'))
        self.assertEqual(data['scheduler_errors'], [linked.name])
        self.assertEqual(data['runs'], [run])
        self.assertTrue(older.is_file())
        self.assertTrue(all(not path.exists() for path in files))

    async def test_activity_delete_console_uses_worker_liveness_and_shared_target_scope(self):
        from os import getpid
        from uuid import uuid4
        from opsfeast.console_records import RecordError

        profile, app = self.initialize()
        (profile.root / 'hosts.yaml').write_text('hosts: {node: {connection: {local: true}}}\n')
        console = app.state.console_records
        def session(*profiles, label='main / node'):
            sid = str(uuid4())
            payload = {'session_id': sid, 'title': 'Synthetic', 'host_id': label,
                       'work_id': None, 'targets': [{'profile': name, 'host_id': 'node', 'icon': 'local'}
                                                    for name in profiles]}
            console.create(payload)
            return sid, payload

        active, _ = session('main')
        console.register_worker(active, {'pid': getpid()})
        shared, _ = session('main', 'other')
        saved, payload = session('main', label='Shared task')
        for sid, reason in [(active, 'activity_execution_in_progress'), (shared, 'activity_outside_profile')]:
            status, data = await self.delete_activity(app, ('console', saved), ('console', sid))
            self.assertEqual((status, data['detail']), (409, reason))
            if sid == active:
                self.assertEqual(data['blockers'][0]['reason'], 'console_worker_active')
                self.assertEqual(data['blockers'][0]['id'], active)
            self.assertEqual(console.snapshot(saved)['session']['session_id'], saved)
        block = str(uuid4())
        console.add_block(saved, {'event_id': str(uuid4()), 'block_id': block, 'kind': 'stdout',
                                  'title': 'Fixture', 'text': 'synthetic output', 'form': None})
        console.finish(saved, block, {'event_id': str(uuid4()), 'status': 'completed'})
        status, data = await self.delete_activity(app, ('console', saved))
        self.assertEqual((status, data['console_sessions']), (200, [saved]))
        with self.assertRaisesRegex(RecordError, 'unknown_session'):
            console.snapshot(saved)
        with self.assertRaisesRegex(RecordError, 'unknown_session'):
            console.create(payload)
        with console.db() as db:
            for table in ('block', 'event', 'request', 'session_target'):
                self.assertIsNone(db.execute(f'SELECT 1 FROM {table} WHERE session=?', (saved,)).fetchone())

    async def test_authentication_and_parameter_boundaries(self):
        _, app = self.initialize()
        for section in ('summary', 'recipes', 'work', 'retention', 'logs'):
            self.assertEqual((await self.get(app, '/api/v1/workspace/' + section, False))[0], 401)
        for query in ('?limit=0', '?limit=251', '?offset=-1'):
            self.assertEqual((await self.get(app, '/api/v1/workspace/work' + query))[0], 422)
        self.assertEqual((await self.get(app, '/api/v1/workspace/missing'))[0], 404)
        self.assertEqual((await self.get(app, '/api/v1/workspace/work?profile=missing'))[0], 422)
        status, versions = await self.get(app, '/api/v1/updates')
        self.assertEqual(status, 200)
        self.assertEqual(versions['opsfeast']['version'], '0.0.fixture')
        self.assertIn('supported_version', versions['sshscript'])

    async def test_empty_views_are_read_only_and_catalog_is_real(self):
        profile, app = self.initialize()
        def snapshot():
            return {str(p.relative_to(profile.root)): p.read_bytes() for p in profile.root.rglob('*') if p.is_file()}
        before = snapshot()
        for section in ('work', 'retention', 'logs'):
            status, data = await self.get(app, '/api/v1/workspace/' + section)
            self.assertEqual(status, 200)
            self.assertEqual(data['items'], [])
            self.assertEqual(data['total'], 0)
            self.assertIsNone(data['next_offset'])
            self.assertEqual(data['profile'], 'main')
        _, data = await self.get(app, '/api/v1/workspace/recipes?limit=1')
        self.assertGreater(data['total'], 1)
        self.assertEqual(data['next_offset'], 1)
        self.assertEqual(len(data['items']), 1)
        self.assertNotIn('directory', data['items'][0])
        self.assertNotIn('descriptor', data['items'][0])
        _, selected = await self.get(app, '/api/v1/workspace/recipes?item_id=system/inventory/overview')
        self.assertEqual(selected['total'], 1)
        self.assertEqual(selected['items'][0]['reference'], 'system/inventory/overview')
        self.assertEqual(snapshot(), before)

    async def test_real_services_profile_selection_and_partial_failure(self):
        profile, app = self.initialize()
        profile.services.reconcile(source=dict(host_id='fixture-host', recipe_reference=':check/test', subject='db', rule='missing'),
            owner='fixture', observed_at='2026-11-01T01:00:00Z', evidence={'record_id':'fixture'},
            title='<script>fixture</script>', body='Saved evidence', active=True, notification=True, todo=True)
        _, data = await self.get(app, '/api/v1/workspace/work?profile=main&limit=1')
        self.assertEqual(data['total'], 2)
        self.assertEqual(data['next_offset'], 1)
        _, summary = await self.get(app, '/api/v1/workspace/summary')
        self.assertEqual(summary['components']['notifications']['total'], 1)
        self.assertEqual(summary['components']['todos']['items'][0]['body'], 'Saved evidence')
        from opsfeast.services import Objects
        with patch.object(Objects, 'list', side_effect=OSError('private/path')):
            status, summary = await self.get(app, '/api/v1/workspace/summary')
            self.assertEqual(status, 200)
            self.assertEqual(summary['status'], 'partial')
            self.assertEqual(summary['components']['todos'], {'status':'unavailable'})
            self.assertNotIn('private/path', json.dumps(summary))
            self.assertEqual((await self.get(app, '/api/v1/workspace/work'))[0], 503)

    async def test_retention_and_console_history_use_saved_sources(self):
        profile, app = self.initialize()
        from opsfeast.core import Profile
        from opsfeast.console_records import Records
        from types import SimpleNamespace
        retained = {'record_id':'saved-id', 'host_id':'fixture', 'recipe_reference':':check/test',
                    'observed_at':'2026-11-01T01:00:00Z', 'kind':'observation', 'data':{'status':'partial', 'private_payload':'not-in-index'}}
        with patch.object(Profile, 'retention', new_callable=lambda: property(lambda _: SimpleNamespace(query=lambda: {'records':[retained]}, runs=lambda: []))):
            _, data = await self.get(app, '/api/v1/workspace/retention')
            self.assertEqual(data['items'][0]['status'], 'partial')
            self.assertEqual(data['items'][0]['observed_at'], retained['observed_at'])
            self.assertNotIn('not-in-index', json.dumps(data))
        sid = '11af0ac8-f21c-49ec-a5de-8f99d8116aac'
        session = {'session_id':sid, 'title':'Saved console', 'created_at':'2026-11-01T01:00:00Z'}
        calls=[]
        def saved(_, host, **kwargs):
            calls.append(host)
            return {'sessions':[session], 'next_cursor':None}
        with patch.object(Records, 'list_sessions', saved):
            _, data = await self.get(app, '/api/v1/workspace/logs')
        self.assertTrue(calls)
        self.assertTrue(all(host.startswith('main / ') for host in calls))
        self.assertEqual(data['total'], 1)  # Shared sessions are deduplicated.
        self.assertEqual(data['items'][0]['url'], '/console/' + sid + '/history')

    async def test_staged_activity_opens_single_live_then_history_river(self):
        from opsfeast.staged_execution import Executions
        profile, app = self.initialize()
        (profile.root / 'hosts.yaml').write_text('hosts: {fixture: {connection: {local: true}}}\n')
        store = Executions(profile.root, installation=self.root)
        state = store.begin(reference=':synthetic/two-step', title='Review sample',
                            version='1.0', fingerprint='a' * 64, hosts=['fixture'], trigger='agent',
                            stages=[{'id': 'review', 'executor': 'agent'}, {'id': 'run', 'executor': 'python'}])
        sid = state['id']
        store.claim(sid, 'review', 'agent')
        store.progress(sid, 'review', 'agent', 'Awaiting review', awaiting_human=True)
        status, data = await self.get(app, '/api/v1/workspace/logs')
        self.assertEqual(status, 200)
        (entry,) = data['items']
        self.assertEqual(entry['river_url'], '/console/' + sid)
        self.assertTrue(entry['stage']['awaiting_human'])
        store.finish(sid, 'review', 'agent', 'success', {})
        store.claim(sid, 'run', 'python')
        store.finish(sid, 'run', 'python', 'partial', {})
        _, data = await self.get(app, '/api/v1/workspace/logs?item_id=' + sid)
        (entry,) = data['items']
        self.assertEqual(entry['river_url'], '/console/' + sid + '/history')
        self.assertEqual(entry['status'], 'partial')

    async def test_logs_display_only_recipe_authored_activity_summaries(self):
        profile, app = self.initialize()
        (profile.root / 'hosts.yaml').write_text(
            'hosts: {node: {connection: {local: true}}, other: {connection: {local: true}}}\n')
        from observation_runs import finish, record_result, start
        from recipe_contract import validate_result
        from opsfeast import ConfigError
        from opsfeast.staged_execution import Executions, PythonStage

        reference = ':synthetic/activity-summary'
        summary = '部分資料可用 <原文>'
        result = {'status': 'partial', 'reason_code': 'fixture_partial',
                  'message': 'A different result message', 'data': {}, 'activity_summary': summary}
        for invalid in (' ', 'x' * 513, {'text': summary}):
            with self.assertRaises(ConfigError):
                validate_result({**result, 'activity_summary': invalid})
        run = start(profile.root, [{'host_id': 'node'}, {'host_id': 'other'}], reference)
        record_result(profile.root, run, 'node', validate_result(result))
        record_result(profile.root, run, 'other', {'status': 'partial', 'message': 'No activity summary'})
        finish(profile.root, run)
        expected = [{'host_id': 'node', 'recipe_reference': reference, 'text': summary}]
        _, listing = await self.get(app, '/api/v1/workspace/logs')
        entry = next(item for item in listing['items'] if item['id'] == run)
        self.assertEqual(entry['recipe_summaries'], expected)
        store = Executions(profile.root, installation=self.root)
        state = store.begin(reference=reference, title='Synthetic recipe', version='1',
                            fingerprint='a' * 64, hosts=['node', 'other'], trigger='manual',
                            stages=[{'id': 'run', 'executor': 'python'}])
        stage = PythonStage(store, state['id'], {})
        stage.link_observation(run)
        stage.finish([result], 1)
        _, listing = await self.get(app, '/api/v1/workspace/logs')
        item = next(item for item in listing['items'] if item['id'] == state['id'])
        self.assertEqual(item['recipe_summaries'], expected)
        _, listing = await self.get(app, '/api/v1/workspace/logs?host_id=other&item_id=' + state['id'])
        item = next(item for item in listing['items'] if item['id'] == state['id'])
        self.assertEqual(item['recipe_summaries'], [])

    async def test_document_allowlist_symlinks_and_untrusted_text(self):
        _, app = self.initialize()
        docs = self.root / 'docs'
        docs.mkdir()
        (docs / 'guide.md').write_text('# Fixture\n<script>inert source</script>')
        (self.root / 'private.md').write_text('never exposed')
        (docs / 'escape.md').symlink_to(self.root / 'private.md')
        (self.root / 'README.md').write_text('# Public entry')
        status, data = await self.get(app, '/api/v1/library', False)
        self.assertEqual(status, 200)
        self.assertEqual({item['path'] for item in data['items']}, {'README.md','docs/guide.md'})
        _, data = await self.get(app, '/api/v1/library/content?path=docs/guide.md', False)
        self.assertIn('<script>', data['content'])  # JSON source, never executable HTML.
        for name in ('../private.md', 'private.md', 'docs/escape.md', '.opsfeast.yaml', 'AGENTS.local.md'):
            self.assertEqual((await self.get(app, '/api/v1/library/content?path=' + name, False))[0], 404)
        self.assertEqual((await self.get(app, '/api/v1/library?kind=private', False))[0], 422)

    async def test_recipe_settings_separate_bundle_from_profile_sources(self):
        _, app = self.initialize()
        from opsfeast.core import Instance
        with patch.object(Instance, 'profile', side_effect=AssertionError('bundle must not open a Profile')):
            status, data = await self.get(app, '/api/v1/workspace/recipes?scope=bundle')
        self.assertEqual(status, 200)
        self.assertIsNone(data['profile'])
        self.assertTrue(data['items'])
        self.assertTrue(all(item['source']=='repository' for item in data['items']))
        status, data = await self.get(app, '/api/v1/workspace/recipes?scope=user&profile=main')
        self.assertEqual(status, 200)
        self.assertEqual(data['profile'], 'main')
        self.assertEqual(data['items'], [])
        self.assertEqual((await self.get(app, '/api/v1/workspace/recipes?scope=invalid'))[0], 422)
        catalog={'status':'failed','sources':[
            {'name':'repository','enabled':True,'status':'unavailable','errors':['fixture bundle failure']},
            {'name':'profile','enabled':True,'status':'available','errors':[]}],
            'recipes':[{'reference':':fixture','source':'profile','status':'success'}]}
        with patch('recipe_catalog.catalog',return_value=catalog):
            _, data = await self.get(app, '/api/v1/workspace/recipes?scope=user&profile=main')
        self.assertEqual(data['status'],'success')
        self.assertEqual([item['name'] for item in data['sources']],['profile'])

    async def test_diagnosis_uses_selected_profile_and_requires_login(self):
        selected, app=self.initialize()
        path='/api/v1/results/diagnosis?profile=main&result_id=fixture&limit=10'
        self.assertEqual((await self.get(app,path,False))[0],401)
        with patch('result_diagnostics.diagnose',return_value={'status':'partial','coverage_gaps':[{'reason_code':'unsupported_platform_or_probe'}]}) as diagnose:
            status,data=await self.get(app,path)
        self.assertEqual(status,200)
        self.assertEqual(data['profile'],'main')
        self.assertEqual(data['status'],'partial')
        diagnose.assert_called_once_with(selected.root.resolve(),'fixture',limit=10,kind='operation',sample_offset=0)
        self.assertEqual((await self.get(app,path.replace('limit=10','limit=51')))[0],422)

    async def test_activity_recipe_and_meal_titles_search_and_path_fallback(self):
        profile, app = self.initialize()
        from opsfeast.core import Profile
        from types import SimpleNamespace
        from opsfeast.recipe_menu import GUIDANCE
        from uuid import uuid4
        service=app.state.recipe_runs
        record_id=str(uuid4());record={'id':record_id,'profile':'main','profile_binding':service._profile_binding('main'),'state':'completed','tasks':[
            {'reference':'system/software/check/package-security','title':'Saved recipe title','meal_titles':['Saved meal <name>'],'result':{'observation_run_id':'saved'}},
        ]}
        service._save(record)
        runs=[{'run_id':key,'started_at':'2026-11-01T01:00:00Z','recipe_reference':ref,'status':'success'} for key,ref in [('saved','system/software/check/package-security'),('cli','system/inventory/system'),('missing',':removed/check')]]
        with patch.object(Profile,'retention',new_callable=lambda:property(lambda _:SimpleNamespace(runs=lambda:runs))):
            _,data=await self.get(app,'/api/v1/workspace/logs')
            rows={r['id']:r for r in data['items']}
            self.assertEqual(rows[record_id]['title'],'Saved meal <name> · Saved recipe title')
            self.assertEqual(rows[record_id]['recipe_reference'],'system/software/check/package-security')
            self.assertEqual(rows[record_id]['web_run_id'],record_id)
            self.assertNotIn('web_run_id',rows['cli'])
            self.assertNotIn('web_run_id',rows['missing'])
            self.assertEqual(rows['cli']['title'],GUIDANCE['system/inventory/system'][0])
            self.assertEqual(rows['missing']['title'],':removed/check')
            for query in ('Saved%20meal','system/software/check/package-security'):
                _,filtered=await self.get(app,'/api/v1/workspace/logs?q='+query)
                self.assertEqual([r['id'] for r in filtered['items']],[record_id])
        self.assertEqual(service.show(record_id,'main')['tasks'][0]['title'],'Saved recipe title')

    async def test_web_execution_groups_worker_batches_and_keeps_their_rivers(self):
        from opsfeast.core import Profile
        from opsfeast.staged_execution import Executions, PythonStage
        from types import SimpleNamespace
        from uuid import uuid4
        profile, app = self.initialize()
        service = app.state.recipe_runs
        store = Executions(profile.root, installation=self.root)
        reference = 'system/inventory/system'
        web_id = str(uuid4())
        hosts = ('first', 'second')
        (profile.root / 'hosts.yaml').write_text('hosts: {first: {connection: {local: true}}, second: {connection: {local: true}}}\n')
        runs, saved, tasks, rivers = [], [], [], {}
        for host in hosts:
            observation_id = str(uuid4())
            execution = store.begin(reference=reference, title='System', version='1.0', fingerprint='a' * 64,
                                    stages=[{'id': 'collect', 'executor': 'python'}], hosts=[host], trigger='cli')
            stage = PythonStage(store, execution['id'], {})
            stage.link_observation(observation_id)
            store.finish(execution['id'], 'collect', 'python', 'success', {})
            rivers[host] = '/console/' + execution['id'] + '/history'
            runs.append({'run_id': observation_id, 'recipe_reference': reference, 'started_at': '2026-11-01T01:00:00Z',
                         'status': 'partial', 'targets': [{'host_id': host, 'status': 'partial'}]})
            saved.append({'observation_run_id': observation_id, 'host_id': host, 'status': 'success',
                          'recipe_reference': reference + '/' + host, 'result_id': host + '.json', 'short_id': host})
            tasks.append({'reference': reference, 'result': {'observation_run_id': observation_id}})
        service._save({'id': web_id, 'profile': 'main', 'profile_binding': service._profile_binding('main'),
                       'state': 'completed', 'tasks': tasks})
        with patch.object(Profile, 'retention', new_callable=lambda: property(lambda _: SimpleNamespace(runs=lambda: runs))), patch('recipe_reports.results', return_value={'results': saved, 'errors': []}):
            _, listing = await self.get(app, '/api/v1/workspace/logs')
            (row,) = listing['items']
            self.assertEqual(row['id'], web_id)
            self.assertEqual(row['status'], 'completed')
            self.assertEqual(row['summary']['total_hosts'], 2)
            self.assertEqual((row['summary']['completed_hosts'], row['summary']['incomplete_hosts']), (2, 0))
            _, detail = await self.get(app, '/api/v1/workspace/logs?item_id=' + web_id)
            self.assertEqual({link['host_id']: link['river_url'] for link in detail['items'][0]['result_links']}, rivers)
            self.assertEqual({link['host_id']: link['recipe_reference'] for link in detail['items'][0]['result_links']},
                             {host: reference + '/' + host for host in hosts})
            _, previous = await self.get(app, '/api/v1/workspace/logs?item_id=' + runs[0]['run_id'])
            self.assertEqual(previous['items'][0]['result_links'][0]['host_id'], hosts[0])

    async def test_activity_existing_meals_resolve_names_without_rewriting_history(self):
        profile, app = self.initialize()
        from opsfeast.recipe_activity import history_labels
        from uuid import uuid4
        service=app.state.recipe_runs;identifier=str(uuid4())
        record={'id':identifier,'profile':'main','profile_binding':service._profile_binding('main'),'state':'completed','selected_meals':['bundle:package-security'],'tasks':[{'reference':'system/software/check/package-security','result':{'observation_run_id':'old'}}]}
        service._save(record);before=service._path(identifier).read_bytes()
        _,labels,_=history_labels(profile,service)
        self.assertIn('OS 套件弱點分析套餐',labels['old']['title'])
        self.assertEqual(service._path(identifier).read_bytes(),before)

    async def test_activity_shows_early_and_receipt_free_plates_with_parent_status(self):
        from opsfeast.core import Profile
        from opsfeast.staged_execution import Executions, PythonStage
        from types import SimpleNamespace
        from uuid import uuid4
        profile, app = self.initialize()
        service = app.state.recipe_runs
        store = Executions(profile.root, installation=self.root)
        live_id, past_id, empty_id = (str(uuid4()) for _ in range(3))
        stamp = '2026-11-01T01:00:00Z'
        reference = 'system/inventory/system'
        for run_id, state in [(live_id, 'running'), (past_id, 'running'), (empty_id, 'completed')]:
            service._save({'id': run_id, 'profile': 'main', 'profile_binding': service._profile_binding('main'),
                           'state': state, 'created_at': stamp,
                           'tasks': [{'reference': reference, 'result': None}]})
        service.active = live_id
        runs = []
        for parent in (live_id, live_id, past_id):
            observation_id = str(uuid4())
            child = store.begin(reference=reference, title='System', version='1.0', fingerprint='a' * 64,
                                stages=[{'id': 'collect', 'executor': 'python'}], hosts=['node'],
                                trigger='cli', web_run_id=parent)
            PythonStage(store, child['id'], {}).link_observation(observation_id)
            runs.append({'run_id': observation_id, 'recipe_reference': reference, 'started_at': stamp,
                         'web_run_id': parent, 'status': 'running', 'targets': [{'host_id': 'node', 'status': 'pending'}]})
        store.begin(reference='feast/report/execution-summary', title='Report', version='1.0', fingerprint='a' * 64,
                    stages=[{'id': 'report', 'executor': 'python'}], hosts=[], trigger='report',
                    scope='controller', web_run_id=live_id)
        standalone = {**runs[0], 'run_id': str(uuid4()), 'status': 'success'}
        standalone.pop('web_run_id')
        with patch.object(Profile, 'retention', new=property(lambda _: SimpleNamespace(runs=lambda: [*runs, standalone]))):
            _, listing = await self.get(app, '/api/v1/workspace/logs')
            rows = {row['id']: row for row in listing['items']}
            self.assertEqual({key: row['status'] for key, row in rows.items()}, {
                live_id: 'running', past_id: 'interrupted', empty_id: 'completed', standalone['run_id']: 'success',
            })
            self.assertEqual(rows[live_id]['web_run_id'], live_id)
            self.assertEqual(rows[live_id]['summary']['total_hosts'], 1)
            _, detail = await self.get(app, '/api/v1/workspace/logs?item_id=' + empty_id)
            self.assertEqual(detail['items'][0]['web_run_id'], empty_id)
            _, detail = await self.get(app, '/api/v1/workspace/logs?item_id=' + runs[0]['run_id'] + '&host_id=node')
            self.assertEqual(detail['items'][0]['id'], runs[0]['run_id'])
            self.assertEqual(detail['items'][0]['summary']['total_hosts'], 1)

    async def test_selected_activity_loads_bounded_result_summary_but_list_does_not(self):
        profile,app=self.initialize()
        from opsfeast.core import Profile
        from types import SimpleNamespace
        run={'run_id':'run','recipe_reference':'system/software/check/package-security','started_at':'2026-11-01T01:00:00Z','status':'partial','targets':[{'host_id':'node','status':'partial'}]}
        saved=[{'observation_run_id':'run','host_id':'node','status':'partial','result_id':'observations/synthetic.json','short_id':'synthetic'}]
        raw={'data':{'stages':[{'stage':'advisories','status':'failed','reason_code':'vendor_acquisition_failed'}]}}
        with patch.object(Profile,'retention',new_callable=lambda:property(lambda _:SimpleNamespace(runs=lambda:[run]))),patch('recipe_reports.results',return_value={'results':saved,'errors':[]}),patch('recipe_reports.show_result',return_value=raw) as read:
            _,listing=await self.get(app,'/api/v1/workspace/logs');read.assert_not_called()
            self.assertEqual(listing['items'][0]['summary']['incomplete_hosts'],1)
            _,detail=await self.get(app,'/api/v1/workspace/logs?item_id=run')
            self.assertEqual(read.call_count,1);self.assertTrue(detail['items'][0]['expanded'])
            self.assertEqual(detail['items'][0]['summary']['issues'][0]['stages'][0]['stage'],'advisories')

    async def test_activity_list_skips_result_scan_and_selected_host_is_isolated(self):
        profile,app=self.initialize()
        from opsfeast.core import Profile
        from types import SimpleNamespace
        run={'run_id':'batch','recipe_reference':'system/inventory/system','started_at':'2026-11-01T01:00:00Z','status':'partial','targets':[{'host_id':'node','status':'partial'},{'host_id':'other','status':'partial'}]}
        saved=[{'observation_run_id':'batch','host_id':host,'status':'partial','result_id':host+'.json','short_id':host} for host in ('node','other')]
        with patch.object(Profile,'retention',new_callable=lambda:property(lambda _:SimpleNamespace(runs=lambda:[run]))),patch('recipe_reports.results',return_value={'results':saved,'errors':[]}) as scan,patch('recipe_reports.show_result',return_value={'data':{}}) as read:
            _,listing=await self.get(app,'/api/v1/workspace/logs?limit=25')
            scan.assert_not_called();read.assert_not_called()
            self.assertFalse(listing['items'][0]['results_loaded'])
            _,detail=await self.get(app,'/api/v1/workspace/logs?item_id=batch&host_id=node')
            self.assertEqual([row['host_id'] for row in detail['items'][0]['summary']['issues']],['node'])
            self.assertEqual([row['host_id'] for row in detail['items'][0]['result_links']],['node'])
            self.assertEqual(detail['items'][0]['summary']['total_hosts'],1)
            self.assertEqual(read.call_count,1)
            self.assertEqual((await self.get(app,'/api/v1/workspace/logs?host_id=node'))[0],422)

    async def test_activity_collapses_only_successful_wrapper_with_its_exact_member(self):
        from opsfeast.core import Profile
        from recipe_reports import results
        from types import SimpleNamespace
        profile, app = self.initialize()
        reference = 'system/inventory/system'
        run = {'run_id': 'batch', 'recipe_reference': reference, 'started_at': '2026-11-01T01:00:00Z',
               'status': 'success', 'targets': [{'host_id': 'node', 'status': 'success'}]}
        base = {'host_id': 'node', 'status': 'success', 'observation_run_id': 'batch', 'meal_run_id': 'meal'}
        member = dict(base, recipe={'id': 'inventory-platform-system', 'reference': reference},
                      source_observation_id='exact-source')
        wrapper = dict(base, recipe={'id': 'recipe-meal', 'reference': reference},
                       children=[{'recipe': member['recipe'], 'status': 'success',
                                  'source_observation_id': member['source_observation_id']}])
        folder = profile.root / 'observations'
        folder.mkdir(exist_ok=True)
        files = {'member.json': member, 'wrapper.json': wrapper,
                 'different.json': dict(wrapper, meal_run_id='other-meal'),
                 'multi.json': dict(wrapper, children=wrapper['children'] * 2),
                 'with-failure.json': dict(wrapper, content_update={'status': 'failed'})}
        for name, data in files.items():
            (folder / name).write_text(json.dumps(data))
        with patch.object(Profile, 'retention', new_callable=lambda: property(lambda _: SimpleNamespace(runs=lambda: [run]))):
            _, detail = await self.get(app, '/api/v1/workspace/logs?item_id=batch')
        links = detail['items'][0]['result_links']
        self.assertEqual({row['result_id'] for row in links},
                         {'observations/' + name for name in files if name != 'wrapper.json'})
        self.assertEqual(len(results(profile.root, kind='operation')['results']), len(files))

    async def test_plate_grid_omits_exact_meal_wrapper_but_keeps_independent_failures(self):
        profile, app = self.initialize()
        from observation_runs import finish, record_result, start
        from uuid import uuid4

        service = app.state.recipe_runs
        plate = str(uuid4())
        refs = ['system/inventory/hardware', 'system/inventory/system']
        service._save({'id': plate, 'profile': 'main', 'profile_binding': service._profile_binding('main'),
                       'state': 'completed', 'created_at': '2026-11-30T02:03:04Z',
                       'tasks': [{'reference': ref, 'host_id': 'node', 'title': 'Saved ' + ref} for ref in refs]})
        batch = start(profile.root, [{'host_id': 'node'}], 'feast/meal', web_run_id=plate)
        record_result(profile.root, batch, 'node', {'status': 'partial'})
        finish(profile.root, batch)
        folder = profile.root / 'observations'
        folder.mkdir(exist_ok=True)
        base = {'host_id': 'node', 'observation_run_id': batch, 'meal_run_id': 'meal'}
        children = [{**base, 'recipe': {'id': ref.split('/')[-1], 'reference': ref},
                     'source_observation_id': ref, 'status': status}
                    for ref, status in zip(refs, ('partial', 'success'))]
        wrapper = {**base, 'recipe': {'id': 'recipe-meal', 'reference': refs[0]},
                   'status': 'partial', 'children': children}
        for name, raw in {'hardware': children[0], 'system': children[1], 'wrapper': wrapper,
                          'other-meal': {**wrapper, 'meal_run_id': 'other'},
                          'publish-failed': {**wrapper, 'content_update': {'status': 'failed'}}}.items():
            (folder / (name + '.json')).write_text(json.dumps(raw))
        _, detail = await self.get(app, '/api/v1/workspace/logs?item_id=' + plate)
        links = detail['items'][0]['result_links']
        self.assertEqual({row['result_id'] for row in links},
                         {'observations/' + name + '.json'
                          for name in ('hardware', 'system', 'other-meal', 'publish-failed')})
        self.assertTrue((folder / 'wrapper.json').is_file())
        detail = next(row for row in links if row['result_id'] == 'observations/hardware.json')
        self.assertEqual(detail['recipe_title'], 'Saved ' + refs[0])
