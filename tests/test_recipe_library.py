"""Recipe pages, real option overrides and Profile-local category/meal CRUD."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from opsfeast import Instance,ConfigError,read_yaml,REPOSITORY_RECIPES
from opsfeast import menu_preferences as preferences,recipe_defaults as defaults,recipe_detail
from opsfeast.site import SiteConflict


class RecipeLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.product=Path(self.tmp.name)
        with contextlib.redirect_stdout(io.StringIO()):self.profile=Instance.open(self.product).init_profile()
        self.root=self.profile.root
        (self.root/'hosts').mkdir(exist_ok=True)
        self.entry=self.root/'hosts.yaml'
        self.entry.write_text('''# Keep this human note.
include: [hosts/extra.yaml]
default:
  recipes:
    bundle:system/network/check/port:
      enabled: true
      vars: {port: 80}
groups:
  web:
    recipes:
      system/network/check/port: {vars: {port: 8080}}
    hosts:
      node:
        connection: {local: true}
        users:
          operator: {password: "SYNTHETIC_PRIVATE_NEVER_EDIT"}
''')
        (self.root/'hosts/extra.yaml').write_text('hosts: {other: {connection: {local: true}}}\n')
        directory=self.root/'recipes/system/network/check/local-port'
        shutil.copytree(REPOSITORY_RECIPES/'system/network/check/port',directory)
        p=directory/'recipe.yaml';p.write_text(p.read_text().replace('author: {name: Bundle, contacts: [Bundle]}','author: {name: Synthetic owner, contacts: [synthetic@example.invalid]}').replace('id: check-port','id: test-local-port'))
        self.reference=':system/network/check/local-port'
        self.profile.reload()

    def change(self,action,changes,revision=None):
        return preferences.mutate(self.product,profile='main',expected_revision=revision or preferences.inspect(self.profile)['revision'],action=action,changes=changes)

    def test_preferences_reads_are_no_write_and_categories_apply_to_bundle_and_user_items(self):
        before={str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with patch('subprocess.Popen',side_effect=AssertionError('no execution')):
            state=preferences.inspect(self.profile)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        state=self.change('category.create',{'title':'自訂監控','description':'Synthetic scope'})
        category=state['categories'][0]
        state=self.change('recipe.categories',{'reference':self.reference,'categories':['network',category['id']]})
        from opsfeast.recipe_menu import menu
        card=next(i for i in menu(self.profile)['items'] if i['reference']==self.reference)
        self.assertEqual(card['category_ids'],['network',category['id']])
        self.change('category.update',{**category,'title':'自訂監控新版'})
        self.assertEqual(preferences.inspect(self.profile)['categories'][0]['id'],category['id'])
        self.change('recipe.categories',{'reference':self.reference,'categories':[]})
        self.assertEqual(preferences.inspect(self.profile)['assignments'][self.reference],[])
        self.change('recipe.categories',{'reference':self.reference,'categories':None})
        self.assertNotIn(self.reference,preferences.inspect(self.profile)['assignments'])
        bundle='system/network/check/port'
        self.change('recipe.categories',{'reference':bundle,'categories':['hardware']})
        card=next(i for i in menu(self.profile)['items'] if i['reference']==bundle)
        self.assertEqual(card['category_ids'],['hardware'])
        meal='bundle:foundation'
        with self.assertRaisesRegex(preferences.MenuError,'invalid_menu_action'):
            self.change('meal.categories',{'reference':meal,'categories':['hardware']})
        with self.assertRaises(preferences.MenuError):self.change('category.create',{'title':'硬體與環境','description':''})

    def meal(self, recipes=None, meals=None, selections=None):
        return {'title':'Synthetic meal','description':'','recipes':recipes or [],'meals':meals or [],'selections':selections or {}}

    def legacy_meal(self, meals):
        from uuid import uuid4
        path=self.root/preferences.FILENAME
        data=json.loads(path.read_text()) if path.exists() else {
            'schema_version':preferences.VERSION,'categories':[],'assignments':{},'sets':[]}
        saved={'id':str(uuid4()),**self.meal(meals=meals)}
        data['sets'].append(saved)
        path.write_text(json.dumps(data))
        return saved

    def test_new_nested_members_are_refused_but_existing_links_survive_edits(self):
        child=self.change('set.create',self.meal([self.reference]))['sets'][0]
        with self.assertRaisesRegex(ConfigError,'nested_meal_members_not_supported'):
            self.change('set.create',self.meal(meals=[child['id']]))
        with self.assertRaisesRegex(ConfigError,'nested_meal_members_not_supported'):
            self.change('set.create',self.meal(['system/inventory/overview']))
        parent=self.legacy_meal([child['id']])
        with self.assertRaisesRegex(ConfigError,'nested_meal_members_not_supported'):
            self.change('set.update',{**parent,'meals':[child['id'],'bundle:foundation']})
        updated=self.change('set.update',{**parent,'title':'Renamed existing meal'})
        self.assertEqual(updated['sets'][-1]['meals'],[child['id']])

    def test_plate_toggle_checks_nested_members_and_keeps_descriptor_and_hosts_unchanged(self):
        original_hosts=self.entry.read_bytes()
        child=self.change('set.create',self.meal([self.reference]))['sets'][0]['id']
        parent=self.legacy_meal([child])['id']
        self.change('recipe.enabled',{'reference':self.reference,'enabled':False})
        with self.assertRaisesRegex(ConfigError,'recipe_disabled_on_plate'):
            preferences.expand(self.profile,[],[parent])
        self.change('recipe.enabled',{'reference':self.reference,'enabled':True})
        self.change('meal.enabled',{'reference':child,'enabled':False})
        with self.assertRaisesRegex(ConfigError,'meal_disabled_on_plate'):
            preferences.expand(self.profile,[],[parent])
        self.change('meal.enabled',{'reference':child,'enabled':True})
        self.assertEqual(preferences.expand(self.profile,[],[parent])[0][0]['reference'],self.reference)
        self.assertEqual(self.entry.read_bytes(),original_hosts)

    def test_bundle_meal_changes_are_profile_local_and_delete_cleans_references(self):
        from opsfeast.recipe_menu import menu
        identifier='bundle:foundation'
        original=preferences.meal_catalog([])[identifier]
        parent=self.legacy_meal([identifier])
        changes={'id':identifier,**self.meal([self.reference]),'title':'Profile foundation'}
        self.change('set.update',changes)
        projection=menu(self.profile)
        self.assertEqual(next(m for m in projection['sets'] if m['id']==identifier),changes)
        self.assertEqual([m['id'] for m in projection['user_sets']],[parent['id']])
        self.assertEqual(preferences.expand(self.profile,[],[parent['id']])[0][0]['reference'],self.reference)
        state=self.change('set.delete',{'id':identifier})
        self.assertEqual(state['removed_bundle_meals'],[identifier])
        self.assertEqual(state['sets'][0]['meals'],[])
        self.assertNotIn(identifier,[meal['id'] for meal in menu(self.profile)['sets']])
        self.assertEqual(next(m for m in menu()['sets'] if m['id']==identifier),original)
        with self.assertRaisesRegex(ConfigError,'unknown_meal_reference'):
            preferences.expand(self.profile,[],[identifier])
        with self.assertRaisesRegex(ConfigError,'unknown_meal_reference'):
            self.change('set.update',changes)

    def test_overview_aliases_share_cli_and_web_meal_edits(self):
        from recipe_cli import execute
        from opsfeast.recipe_runs import RecipeRuns
        inv={'targets':[('host','node')],'all':False,'exclude':[],'threads':None,
             'timeout':30,'assignments':[],'vars_file':None,'inputs':[],
             'verbose':False,'quiet':True}
        references=('system/inventory/overview','bundle:inventory-overview')
        with patch('recipe_runner.execute_hosts',return_value=0) as runner:
            for reference in references:
                execute(self.root,{'recipe':reference,'invocation':inv},json_output=True)
                self.assertEqual(runner.call_args.args[1],references[0])
                scope={'properties':['sensors.fans']}
                execute(self.root,{'recipe':reference,'invocation':inv},json_output=True,inventory_selection=scope)
                self.assertEqual(runner.call_args.kwargs['inventory_selection'],scope)
        choices={'id':references[1],**self.meal(['system/inventory/hardware-sensors'],
                 selections={'system/inventory/hardware-sensors':{'properties':['sensors.fans']}})}
        self.change('set.update',choices)
        runs=RecipeRuns(self.product,self.product)
        self.addCleanup(runs.close)
        for reference in references:
            with patch('recipe_runner.execute_hosts',side_effect=lambda *a,**kw: print('{}') or 0) as runner:
                with contextlib.redirect_stdout(io.StringIO()) as stream:
                    execute(self.root,{'recipe':reference,'invocation':inv},json_output=True)
                self.assertEqual(runner.call_args.args[1],'system/inventory/hardware-sensors')
                self.assertEqual(runner.call_args.kwargs['inventory_selection'],{'properties':['sensors.fans']})
                self.assertEqual(json.loads(stream.getvalue())['meal'],references[1])
            body={'profile':'main','hosts':['node'],'recipes':[],'timeout':30}
            if reference==references[1]:body['meals']=[reference]
            else:body['recipes']=[{'reference':reference,'vars':{},'inputs':[]}]
            pair=runs.preview(body)['pairs'][0]
            self.assertEqual(pair['reference'],'system/inventory/hardware-sensors')
            self.assertEqual(pair['inventory_selection']['properties'],['sensors.fans'])
        self.change('set.delete',{'id':references[1]})
        for reference in references:
            with self.assertRaisesRegex(ConfigError,'unknown_meal_reference'):
                execute(self.root,{'recipe':reference,'invocation':inv},json_output=True)

    def test_nested_meals_keep_identity_on_update_and_delete_cleans_parents(self):
        before_hosts=self.entry.read_bytes()
        child=self.change('set.create',self.meal([self.reference]))['sets'][0]
        parent=self.legacy_meal([child['id']])
        grand=self.legacy_meal([parent['id']])
        self.change('set.update',{**child,'title':'Updated child'})
        self.assertEqual(preferences.inspect(self.profile)['sets'][1]['meals'],[child['id']])
        with self.assertRaises(ConfigError):self.change('set.create',{**self.meal([self.reference]),'hosts':['node']})
        self.assertNotIn('hosts',child)
        state=self.change('set.delete',{'id':child['id']})
        self.assertEqual(state['sets'][0]['meals'],[])
        self.assertEqual(state['sets'][1]['meals'],[parent['id']])
        with self.assertRaisesRegex(ConfigError,'empty_meal'):preferences.expand(self.profile,[],[grand['id']])
        self.assertEqual(before_hosts,self.entry.read_bytes())
        self.assertTrue(list((self.root/'.recipe-menu-backups').glob('*.json')))
        self.assertFalse((self.root/'inventory.yaml').exists())

    def test_user_meal_scopes_union_defaults_jobs_and_deduplicate(self):
        reference='system/inventory/hardware-sensors'
        fans=self.change('set.create',self.meal([reference],selections={reference:{'properties':['sensors.fans']}}))['sets'][-1]
        temperatures=self.change('set.create',self.meal([reference],selections={reference:{'properties':['sensors.temperatures']}}))['sets'][-1]
        outer=self.legacy_meal([fans['id'],temperatures['id']])
        choices,_=preferences.expand(self.profile,[],[outer['id'],fans['id']])
        self.assertEqual(len(choices),1)
        self.assertEqual(set(choices[0]['inventory_selection']['properties']),{'sensors.fans','sensors.temperatures'})
        for selection in ({'properties':[]},{'properties':['sensors.absent']},{'jobs':['missing']},{'properties':['system.hostname']}):
            with self.assertRaises(ConfigError):self.change('set.create',self.meal([reference],selections={reference:selection}))
        default=self.change('set.create',self.meal(['system/inventory/hardware']))['sets'][-1]
        choices,_=preferences.expand(self.profile,[{'reference':'system/inventory/hardware','vars':{},'inputs':[],'inventory_selection':{'jobs':['hardware-baseline']}}],[default['id']])
        self.assertEqual(len(choices),1)
        self.assertTrue(choices[0]['inventory_selection']['properties'])
        self.assertFalse((self.root/'inventory.yaml').exists())

    def test_meal_updates_preserve_parent_links_validate_graph_and_change_expansion(self):
        child=self.change('set.create',self.meal([self.reference]))['sets'][0]
        parent=self.legacy_meal([child['id']])
        before,binding=preferences.expand(self.profile,[],[parent['id']])
        previous=preferences.inspect(self.profile)['revision']
        ref='system/inventory/hardware-sensors'
        updated={'id':child['id'],**self.meal([ref],selections={ref:{'properties':['sensors.fans']}}),'title':'New child'}
        state=self.change('set.update',updated)
        self.assertEqual(state['sets'][0]['id'],child['id'])
        self.assertEqual(state['sets'][1]['meals'],[child['id']])
        choices,new_binding=preferences.expand(self.profile,[],[parent['id']])
        self.assertNotEqual(binding,new_binding)
        self.assertEqual(choices[0]['reference'],ref)
        self.assertEqual(choices[0]['inventory_selection'],{'properties':['sensors.fans']})
        with self.assertRaises(SiteConflict):self.change('set.update',updated,previous)
        path=self.root/preferences.FILENAME;original=path.read_bytes()
        invalid=[{**updated,'meals':[parent['id']]},{**updated,'id':'bundle:not-a-preset'},
                 {**updated,'recipes':[':missing'],'selections':{}},{**updated,'hosts':['node']},
                 {**updated,'selections':{ref:{'properties':['missing.field']}}}]
        for candidate in invalid:
            with self.subTest(candidate=candidate),self.assertRaises(ConfigError):self.change('set.update',candidate)
            self.assertEqual(path.read_bytes(),original)
        self.change('set.update',{'id':child['id'],**self.meal()})
        with self.assertRaisesRegex(ConfigError,'empty_meal'):preferences.expand(self.profile,[],[parent['id']])

    def test_graph_cycles_unknown_references_and_bundle_changes(self):
        a={'id':'a',**self.meal(meals=['b'])};b={'id':'b',**self.meal(meals=['a'])}
        with self.assertRaisesRegex(ConfigError,'cyclic'):preferences.validate_graph([a,b])
        with self.assertRaisesRegex(ConfigError,'unknown'):preferences.validate_graph([{'id':'legacy',**self.meal(meals=['absent'])}])
        from opsfeast.recipe_menu import bundle_sets
        bundle=bundle_sets()[0]
        saved=self.legacy_meal([bundle['id']])
        choices,binding=preferences.expand(self.profile,[],[saved['id']])
        self.assertEqual(len(choices),10)
        changed={**bundle,'recipes':['system/account/inventory/local-users']}
        with patch('opsfeast.recipe_menu.bundle_sets',return_value=[changed]):
            choices,updated=preferences.expand(self.profile,[],[saved['id']])
        self.assertEqual([c['reference'] for c in choices],changed['recipes'])
        self.assertNotEqual(binding,updated)
        path=self.root/preferences.FILENAME
        data=json.loads(path.read_text());data['sets']=[a,b];path.write_text(json.dumps(data))
        before=path.read_bytes()
        with self.assertRaisesRegex(ConfigError,'cyclic'):preferences.inspect(self.profile)
        self.assertEqual(path.read_bytes(),before)

    def test_stale_revision_malformed_assignments_and_unknown_meal_targets_fail_closed(self):
        old=preferences.inspect(self.profile)['revision']
        self.change('category.create',{'title':'A','description':''})
        with self.assertRaises(SiteConflict):self.change('category.create',{'title':'B','description':''},old)
        for changes in ({'reference':self.reference,'categories':['absent']},{'reference':self.reference,'categories':['network','network']}):
            with self.assertRaises(ConfigError):self.change('recipe.categories',changes)
        for changes in (self.meal([':missing']),self.meal(),self.meal(meals=['absent']),self.meal(meals=['bundle:foundation','bundle:foundation'])):
            with self.assertRaises(ConfigError):self.change('set.create',changes)
        self.assertEqual(len(preferences.inspect(self.profile)['categories']),1)

    def test_options_write_real_defaults_preserve_notes_credentials_alias_and_host_precedence(self):
        reference='system/network/check/port'
        state=defaults.inspect(self.product,profile='main',reference=reference)
        after=defaults.update(self.product,profile='main',reference=reference,expected_revision=state['revision'],changes={'port':443},remove=[])
        document=read_yaml(self.entry)
        self.assertEqual(document['default']['recipes']['bundle:'+reference]['vars']['port'],443)
        self.assertTrue(document['default']['recipes']['bundle:'+reference]['enabled'])
        self.assertIn('# Keep this human note.',self.entry.read_text())
        self.assertIn('"SYNTHETIC_PRIVATE_NEVER_EDIT"',self.entry.read_text())
        self.assertNotIn('SYNTHETIC_PRIVATE_NEVER_EDIT',json.dumps(after))
        from recipe_runner import preflight
        config,*_=preflight(self.root,'node',reference)
        self.assertEqual(config.execution_recipe['effective_vars']['port'],8080)
        config,*_=preflight(self.root,'other',reference)
        self.assertEqual(config.execution_recipe['effective_vars']['port'],443)
        self.assertTrue(list((self.root/'.recipe-default-backups').glob('*.yaml')))
        with self.assertRaises(SiteConflict):defaults.update(self.product,profile='main',reference=reference,expected_revision=state['revision'],changes={'port':80},remove=[])
        before=self.entry.read_bytes()
        with self.assertRaises(ConfigError):defaults.update(self.product,profile='main',reference=reference,expected_revision=after['revision'],changes={'port':'bad'},remove=[])
        self.assertEqual(before,self.entry.read_bytes())

    def test_defaults_do_not_rewrite_bundle_and_reject_new_nested_secrets(self):
        reference='system/account/inventory/local-users';descriptor=REPOSITORY_RECIPES/reference/'recipe.yaml';original=descriptor.read_bytes()
        state=defaults.inspect(self.product,profile='main',reference=reference)
        state=defaults.update(self.product,profile='main',reference=reference,expected_revision=state['revision'],changes={'max_items':321},remove=[])
        state=defaults.update(self.product,profile='main',reference=reference,expected_revision=state['revision'],changes={},remove=['max_items'])
        self.assertFalse(next(v for v in state['variables'] if v['name']=='max_items')['configured'])
        self.assertEqual(descriptor.read_bytes(),original)
        reference='database/mysql/check/replication';state=defaults.inspect(self.product,profile='main',reference=reference)
        before=self.entry.read_bytes()
        with self.assertRaises(ConfigError):defaults.update(self.product,profile='main',reference=reference,expected_revision=state['revision'],changes={'instances':[{'password':'NEVER_PUT_IN_WEB'}]},remove=[])
        self.assertEqual(before,self.entry.read_bytes())

    def test_detail_reads_declared_and_actual_retention_with_exact_reference_and_no_execution(self):
        from test_linux_profile import files,probe,Actor,Result
        import recipe_runner
        target=self.product/'synthetic-target';target.mkdir();files(target)
        class SavedActor(Actor):
            def __init__(self):
                super().__init__()
                self.entry_failure = True  # Exercise the restored login session.

            def exec_command(actor,argv,**kwargs):
                if argv[:3]==['python3','-B','-']:return Result(json.dumps(probe.snapshot(argv[3],1000,5,root=target)),'',0)
                return super().exec_command(argv,**kwargs)
        reference='system/account/inventory/local-users'
        report,_=recipe_runner.run(self.root,'node',recipe=reference,session_class=SavedActor,runtime={'verification':'synthetic-only'})
        self.assertEqual(report['retention']['status'],'stored')
        before={str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with patch('subprocess.Popen',side_effect=AssertionError('detail must not collect')):
            detail=recipe_detail.inspect(self.product,profile='main',reference=reference)
            self.assertTrue(detail['declarations']['retention'])
            self.assertEqual(detail['saved']['total'],1)
            row=detail['saved']['items'][0]
            self.assertIn('users',row['data_preview'])
            content=recipe_detail.record(self.product,profile='main',reference=reference,record_id=row['record_id'])
            self.assertEqual(json.loads(content)['recipe_reference'],reference)
            with self.assertRaises(ConfigError):recipe_detail.record(self.product,profile='main',reference='system/network/check/port',record_id=row['record_id'])
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertNotIn('SYNTHETIC_HASH_NEVER_EMIT',json.dumps(detail))

    def test_old_preferences_are_preserved_and_conflicting_options_rejected(self):
        path=self.root/preferences.FILENAME
        old={'schema_version':'0.1.0','categories':[],'assignments':{},'sets':[]}
        path.write_text(json.dumps(old));before=path.read_bytes()
        with self.assertRaises(ConfigError):preferences.inspect(self.profile)
        self.assertEqual(path.read_bytes(),before)
        path.unlink()
        saved=self.change('set.create',self.meal([self.reference]))['sets'][0]
        with self.assertRaisesRegex(ConfigError,'conflicting'):
            preferences.expand(self.profile,[{'reference':self.reference,'vars':{'port':123},'inputs':[]}],[saved['id']])

    def test_preferences_symlink_and_corrupt_state_are_not_overwritten(self):
        path=self.root/preferences.FILENAME
        path.symlink_to(self.entry)
        with self.assertRaises(ConfigError):preferences.inspect(self.profile)
        path.unlink();path.write_text('bad json')
        with self.assertRaises(ConfigError):preferences.inspect(self.profile)


class RecipeMealLoginTests(unittest.TestCase):
    def test_copy_and_edit_return_to_exact_local_recipe_pages(self):
        from opsfeast.web.security import login_destination

        copy = '/recipes?meal=new&copy=bundle%3Afoundation&profile=main'
        edit = '/recipes?meal=custom&edit=1&profile=main'
        for path in (copy, edit):
            self.assertEqual(login_destination(path), path)
        for path in (copy + '&copy=other', edit + '#form', 'https://outside.invalid' + copy):
            self.assertEqual(login_destination(path), '/workspace')


import test_web_preview as web

@unittest.skipUnless(web.WEB_AVAILABLE,'optional Web requirements absent')
class RecipeLibraryHTTPTests(unittest.IsolatedAsyncioTestCase):
    request=web.WebPreviewTests.request
    def setUp(self):
        self.fixture=RecipeLibraryTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.product
        self.data_tmp=tempfile.TemporaryDirectory();self.addCleanup(self.data_tmp.cleanup)
        self.web_data=Path(self.data_tmp.name)
        (self.web_data/".opsfeast-data.json").write_text('{"schema_version":"0.1.0","kind":"opsfeast-installation-data"}')

    async def test_auth_origin_body_revisions_crud_and_defaults(self):
        from opsfeast.web.app import create_app
        from urllib.parse import urlencode
        app=create_app(self.root,data_root=self.web_data,agent_token='l'*32)
        # The synthetic installation marker is the same read-only binding used by Web tests.
        auth=[(b'authorization',b'Bearer '+b'l'*32)];json_headers=auth+[(b'content-type',b'application/json')]
        query=urlencode({'profile':'main','reference':'system/account/inventory/local-users'})
        path='/api/v1/recipe-detail?'+query
        self.assertEqual((await self.request(path,app=app))[0],401)
        status,_,body=await self.request(path,headers=auth,app=app)
        self.assertEqual(status,200);data=json.loads(body)
        status,_,catalog=await self.request('/api/v1/recipe-menu?profile=main',headers=auth,app=app)
        self.assertEqual({h['host_id'] for h in json.loads(catalog)['hosts']},{'node','other'})
        mutation={'profile':'main','expected_revision':data['preferences']['revision'],'action':'category.create','changes':{'title':'HTTP category','description':''}}
        for headers,expected in (([(b'content-type',b'application/json')],401),(json_headers+[(b'origin',b'https://outside.invalid')],403)):
            self.assertEqual((await self.request('/api/v1/recipe-menu/preferences','POST',body=json.dumps(mutation).encode(),headers=headers,app=app))[0],expected)
        status,_,_=await self.request('/api/v1/recipe-menu/preferences','POST',body=json.dumps(mutation).encode(),headers=json_headers,app=app)
        self.assertEqual(status,200)
        self.assertEqual((await self.request('/api/v1/recipe-menu/preferences','POST',body=json.dumps(mutation).encode(),headers=json_headers,app=app))[0],409)
        update={'profile':'main','reference':'system/account/inventory/local-users','expected_revision':data['defaults']['revision'],'changes':{'max_items':123},'remove':[]}
        status,_,body=await self.request('/api/v1/recipe-detail/defaults','POST',body=json.dumps(update).encode(),headers=json_headers,app=app)
        self.assertEqual(status,200);self.assertEqual(next(v for v in json.loads(body)['variables'] if v['name']=='max_items')['value'],123)
        self.assertEqual((await self.request(path+'&limit=21',headers=auth,app=app))[0],422)
        ref='system/inventory/hardware-sensors'
        saved=self.fixture.change('set.create',self.fixture.meal([ref],selections={ref:{'properties':['sensors.fans']}}))['sets'][0]
        selection={'profile':'main','hosts':['node'],'recipes':[],'meals':[saved['id']],'timeout':30}
        nested={'profile':'main','expected_revision':preferences.inspect(self.fixture.profile)['revision'],
                'action':'set.create','changes':self.fixture.meal(meals=[saved['id']])}
        status,_,body=await self.request('/api/v1/recipe-menu/preferences','POST',body=json.dumps(nested).encode(),headers=json_headers,app=app)
        self.assertEqual(status,422)
        self.assertIn(b'nested_meal_members_not_supported',body)
        status,_,body=await self.request('/api/v1/recipe-runs/preview','POST',body=json.dumps(selection).encode(),headers=json_headers,app=app)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['pairs'][0]['inventory_selection']['properties'],['sensors.fans'])
        self.assertFalse(app.state.recipe_runs.directory.exists())
        preview_id=json.loads(body)['preview_id']
        mutation={'profile':'main','expected_revision':preferences.inspect(self.fixture.profile)['revision'],
                  'action':'set.update','changes':{**saved,'title':'HTTP updated meal'}}
        self.assertEqual((await self.request('/api/v1/recipe-menu/preferences','POST',body=json.dumps(mutation).encode(),headers=json_headers,app=app))[0],200)
        # Editing a referenced meal invalidates a reviewed execution before any worker starts.
        status,_,body=await self.request('/api/v1/recipe-runs','POST',body=json.dumps({'preview_id':preview_id,'confirmed':True}).encode(),headers=json_headers,app=app)
        self.assertEqual(status,409)
        self.assertIn(b'recipe_preview_changed_review_again',body)
        self.assertFalse(app.state.recipe_runs.directory.exists())

        for action,changes in (
            ('meal.enabled',{'reference':saved['id'],'enabled':False}),
            ('meal.enabled',{'reference':saved['id'],'enabled':True}),
            ('recipe.enabled',{'reference':ref,'enabled':False}),
        ):
            mutation={'profile':'main','expected_revision':preferences.inspect(self.fixture.profile)['revision'],
                      'action':action,'changes':changes}
            status,_,_=await self.request('/api/v1/recipe-menu/preferences','POST',body=json.dumps(mutation).encode(),headers=json_headers,app=app)
            self.assertEqual(status,200)
        status,_,body=await self.request('/api/v1/recipe-menu?profile=main',headers=auth,app=app)
        self.assertEqual(status,200)
        catalog=json.loads(body)
        self.assertFalse(next(item for item in catalog['items'] if item['reference']==ref)['plate_enabled'])
        self.assertNotIn(saved['id'],catalog['preferences']['disabled']['meal'])
        status,_,body=await self.request('/api/v1/recipe-runs/preview','POST',body=json.dumps(selection).encode(),headers=json_headers,app=app)
        self.assertEqual(status,422)
        self.assertIn(b'recipe_disabled_on_plate',body)
