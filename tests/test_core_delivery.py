"""Public Core recipe runner, static discovery and package installation regressions."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tarfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_backend
from opsfeast import Instance
import recipe_runner as run_recipe
from recipe_inspection import inspect_one
from recipe_catalog import catalog
from test_core_api import Actor

ROOT = Path(__file__).resolve().parents[1]
CODE = '''VERSION = '0.1.0'
SAVED = None
def execute(recipe):
    global SAVED
    SAVED = recipe
    with recipe.sudo() as privileged:
        result = privileged.session.exec_command(['whoami'])
    return {'status': 'success', 'reason_code': 'observed', 'message': 'Synthetic observation.',
            'data': {'account': result.stdout.strip(), 'input': recipe.vars['value']}}
'''


class CoreDeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.instance = Instance.open(self.root)
        with redirect_stdout(io.StringIO()):
            self.profile = self.instance.init_profile()
        (self.profile.root / 'hosts.yaml').write_text(json.dumps({'hosts': {'h': {'connection': {'local': True},
            'users': {'operator': {'password': 'private-value'}}}}}))
        self.directory = self.profile.root / 'recipes/example'
        self.directory.mkdir(parents=True)
        self.meta = {'descriptor_version': '0.3.0', 'id': 'core-example', 'version': '0.1.0',
                     'author': {'name': 'Synthetic', 'contacts': ['synthetic@example.invalid']}, 'license': 'MIT',
                     'runner': {'contract': 'python-recipe', 'version': '0.1.0', 'entrypoint': 'main.py'},
                     'inputs': {'variables': {'value': {'type': 'integer', 'default': 7}}},
                     'output': {'schema_version': '0.1.0'}}
        self.write()

    def write(self, code=CODE):
        (self.directory / 'recipe.yaml').write_text(json.dumps(self.meta))
        (self.directory / 'main.py').write_text(code)

    def test_packages_exclude_reader_local_settings_but_include_public_css(self):
        source = self.root / 'package-source'
        source.mkdir()
        for name in ('VERSION', 'README.md', 'AGENTS.md', 'pyproject.toml', 'build_backend.py',
                     'requirements.txt', 'requirements-init.txt', 'requirements-tui.txt'):
            (source / name).write_bytes((ROOT / name).read_bytes())
        for name in ('docs/.obsidian/appearance.json', 'docs/textbook/zh-TW/.obsidian/workspace.json',
                     'docs/textbook/zh-TW/.obsidian/snippets/personal.css'):
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('private reader configuration')
        public = source / 'templates/vault/opsfeast-mermaid-fit.css'
        public.parent.mkdir(parents=True)
        public.write_text('/* Public bundled reader asset. */')
        with patch.object(build_backend, 'ROOT', source):
            wheel = self.root / build_backend.build_wheel(str(self.root))
            sdist = self.root / build_backend.build_sdist(str(self.root))
        with zipfile.ZipFile(wheel) as archive:
            self.assertIn('_opsfeast_data/templates/vault/opsfeast-mermaid-fit.css', archive.namelist())
            self.assertFalse(any('/.obsidian/' in name for name in archive.namelist()))
        with tarfile.open(sdist) as archive:
            self.assertTrue(any(name.endswith('/templates/vault/opsfeast-mermaid-fit.css') for name in archive.getnames()))
            self.assertFalse(any('/.obsidian/' in name for name in archive.getnames()))

    def run_recipe(self, actor=None):
        actor = actor or Actor()
        with patch.object(run_recipe, 'REPOSITORY_ROOT', self.root):
            return run_recipe.run(self.profile.root, 'h', recipe=':example', session_class=lambda: actor)

    def test_runner_core_context_results_and_unchanged_raw_contract(self):
        report, path = self.run_recipe()
        self.assertEqual(report['status'], 'success', report)
        self.assertEqual(report['data'], {'account': 'root', 'input': 7})
        self.assertEqual(report['instance']['id'], self.instance.identity['id'])
        self.assertEqual(report['profile'], 'main')
        self.assertTrue(report['privileges'][0]['restoration_verified'])
        self.assertEqual(report['recipe']['runner_contract'], 'python-recipe')
        self.assertEqual(report['retention']['reason_code'], 'no_retention_adapter')
        self.assertNotIn('private-value', path.read_text())

    def test_runner_recipe_reads_host_init_info_without_probing(self):
        from host_runtime import load_config, save_facts, target_fingerprint
        config = load_config(self.profile.root, 'h')
        save_facts(config, 'h', {'schema_version': '0.1.0', 'host_id': 'h',
            'status': 'success', 'observed_at': '2026-10-29T00:00:00+00:00',
            'target_fingerprint': target_fingerprint(config, 'h'),
            'facts': {'os_name': 'linux', 'distribution_id': 'debian',
                      'distribution_version': '13', 'python_version': '3.13.5',
                      'python_executable': '/usr/bin/python3'}})
        self.write("""VERSION = '0.1.0'
def execute(recipe):
    return {'status': 'success', 'reason_code': 'host_info_read',
            'message': 'Read saved host initialization.', 'data': recipe.host_info}
""")
        with patch('host_runtime.discover', side_effect=AssertionError('must not probe')):
            report, _ = self.run_recipe()
        self.assertEqual(report['status'], 'success', report)
        self.assertEqual(report['data']['distribution_id'], 'debian')
        self.assertEqual(report['data']['python_version'], '3.13.5')

    def test_static_catalog_and_signature_never_import_recipe(self):
        self.write("raise RuntimeError('must not execute')\n" + CODE)
        inspected = inspect_one(self.directory, [])
        self.assertEqual(inspected['runner_contract'], 'valid-python-recipe')
        item = next(item for item in catalog(self.profile.root)['recipes'] if item['id'] == 'core-example')
        self.assertTrue(item['runnable'])
        self.write(CODE.replace('def execute(recipe):', 'def execute(recipe, required):'))
        self.assertEqual(inspect_one(self.directory, [])['status'], 'failed')

    def test_runner_cleanup_failure_overrides_success_and_redacts_error_text(self):
        actor = Actor()
        actor.close_failure = True
        report, path = self.run_recipe(actor)
        self.assertEqual(report['reason_code'], 'cleanup_failed')
        self.assertNotIn('synthetic-private-password', path.read_text())

    def test_runner_does_not_allow_swallowed_restoration_failure_success(self):
        self.write('''VERSION = '0.1.0'
def execute(recipe):
    try:
        with recipe.sudo():
            pass
    except RuntimeError:
        pass
    return {'status': 'success', 'reason_code': 'claimed', 'message': 'Claim.', 'data': {}}
''')
        actor = Actor()
        actor.restore_failure = True
        report, _ = self.run_recipe(actor)
        self.assertEqual(report['reason_code'], 'cleanup_failed')

    def test_concurrent_identity_initialization_produces_one_identity(self):
        from concurrent.futures import ThreadPoolExecutor
        other = self.root / 'other'
        other.mkdir()
        instance = Instance.open(other)
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(lambda _: instance.initialize()['id'], range(8)))
        self.assertEqual(len(set(ids)), 1)

    def test_bundled_identity_recipe_success_truncation_and_invalid_output(self):
        import runpy
        execute = runpy.run_path(str(ROOT / 'recipes/system/account/check/identity/main.py'))['execute']
        from types import SimpleNamespace
        for text, truncated, status in [('operator\n', False, 'success'), ('operator', True, 'failed'), ('one\ntwo', False, 'failed')]:
            result = SimpleNamespace(stdout=text, stdout_truncated=truncated, stderr_truncated=False)
            session = SimpleNamespace(exec_command=lambda *args, **kwargs: result)
            observed = execute(SimpleNamespace(session=session))
            self.assertEqual(observed['status'], status)

    def test_wheel_and_sdist_public_allowlist_and_isolated_import(self):
        wheel = self.root / build_backend.build_wheel(str(self.root))
        first = hashlib.sha256(wheel.read_bytes()).hexdigest()
        build_backend.build_wheel(str(self.root))
        self.assertEqual(hashlib.sha256(wheel.read_bytes()).hexdigest(), first)
        with zipfile.ZipFile(wheel) as archive:
            names = archive.namelist()
            metadata = archive.read(next(name for name in names if name.endswith('.dist-info/METADATA'))).decode()
            self.assertIn('Requires-Dist: tabulate[widechars]==0.10.0\n', metadata)
            self.assertIn('Requires-Dist: sshscript==7.0.1 ; extra == "execution"', metadata)
            self.assertIn('sshscript==7.0.1', archive.read('_opsfeast_data/requirements.txt').decode())
            self.assertIn('tabulate[widechars]==0.10.0', archive.read('_opsfeast_data/requirements-init.txt').decode())
            self.assertIn('opsfeast/core.py', names)
            self.assertIn('_opsfeast_data/tools/console_output.py', names)
            self.assertIn('_opsfeast_data/tools/observation_results.py', names)
            self.assertIn('_opsfeast_data/tools/cli_help.py', names)
            self.assertIn('_opsfeast_data/tools/collection_evidence.py', names)
            self.assertIn('_opsfeast_data/templates/vault/opsfeast-mermaid-fit.css', names)
            self.assertFalse(any('/.obsidian/' in name for name in names))
            self.assertIn('_opsfeast_data/schemas/collection-evidence.schema.json', names)
            self.assertIn('_opsfeast_data/tools/root_access.py', names)
            self.assertIn('_opsfeast_data/tools/sshscript_runtime.py', names)
            self.assertIn('_opsfeast_data/schemas/sshscript-runtime.json', names)
            self.assertIn('_opsfeast_data/tools/proxy_launcher.py', names)
            self.assertIn('_opsfeast_data/tools/retention_store.py', names)
            self.assertIn('_opsfeast_data/tools/retention_contracts.py', names)
            self.assertIn('_opsfeast_data/recipes/database/mysql/check/replication/main.py', names)
            self.assertIn('_opsfeast_data/recipes/database/mysql/check/replication/probe.py', names)
            self.assertIn('_opsfeast_data/recipes/database/mysql/check/replication/retention.py', names)
            self.assertIn('_opsfeast_data/recipes/database/mysql/check/replication/retention.schema.json', names)
            self.assertIn('_opsfeast_data/recipes/database/mysql/check/replication/examples/hosts.yaml', names)
            self.assertIn('_opsfeast_data/recipes/database/mysql/check/replication/README.md', names)
            self.assertIn('_opsfeast_data/skills/opsfeast-recipes/references/exploration-to-recipe.md', names)
            self.assertIn('_opsfeast_data/recipes/system/inventory/overview/retention.py', names)
            self.assertIn('_opsfeast_data/recipes/system/inventory/overview/retention.schema.json', names)
            self.assertIn('_opsfeast_data/tools/vault_content.py', names)
            self.assertIn('_opsfeast_data/tools/retention_consumers.py', names)
            self.assertIn('_opsfeast_data/consumers/vault/consumer.yaml', names)
            self.assertIn('_opsfeast_data/consumers/vault/main.py', names)
            self.assertIn('opsfeast/services.py', names)
            self.assertIn('opsfeast/service_adapters.py', names)
            self.assertIn('opsfeast/backup_check.py', names)
            self.assertIn('opsfeast/host_reference.py', names)
            self.assertIn('_opsfeast_data/tools/hosts_cli.py', names)
            self.assertIn('_opsfeast_data/tools/sshscript_runtime.py', names)
            self.assertIn('_opsfeast_data/docs/runtime-troubleshooting.md', names)
            self.assertIn('_opsfeast_data/tests/test_runtime_diagnostics.py', names)
            self.assertIn('_opsfeast_data/schemas/host-reference-ips.json', names)
            self.assertIn('_opsfeast_data/docs/host-reference-ips.md', names)
            for module in ('transfer', 'recipe_install', 'data_contract', 'recipe_assessment', 'recipe_execution'):
                self.assertIn(f'opsfeast/{module}.py', names)
            for contract in ('portable-data-unit', 'data-package', 'portable-retention', 'recipe-assessment', 'recipe-execution', 'recipe-execution-evidence'):
                self.assertIn(f'_opsfeast_data/schemas/{contract}.schema.json', names)
            self.assertIn('_opsfeast_data/tools/backup_retention.py', names)
            self.assertIn('_opsfeast_data/schemas/backup-files-check.schema.json', names)
            self.assertIn('_opsfeast_data/consumers/backup-check/consumer.yaml', names)
            for guide in ('services', 'service-adapters', 'backup-file-checks', 'portability', 'portable-contracts', 'recipe-results-and-accounts'):
                self.assertIn(f'_opsfeast_data/docs/{guide}.md', names)
            self.assertIn('_opsfeast_data/consumers/backup-check/README.md', names)
            self.assertIn('_opsfeast_data/schemas/retention-consumer.schema.json', names)
            self.assertIn('_opsfeast_data/schemas/retention-event.schema.json', names)
            self.assertIn('_opsfeast_data/schemas/retention-selection.schema.json', names)
            self.assertIn('_opsfeast_data/recipes/feast/report/retention-summary/main.py', names)
            self.assertIn('_opsfeast_data/tests/test_core_delivery.py', names)
            self.assertIn('_opsfeast_data/recipes/system/network/check/port/LICENSE', names)
            for reference in ('system/network/check/port', 'system/account/check/identity', 'system/inventory/overview',
                              'feast/report/execution-summary', 'feast/report/retention-summary'):
                self.assertIn('_opsfeast_data/recipes/' + reference + '/recipe.yaml', names)
            self.assertFalse(any(name.startswith(('_opsfeast_data/recipes/check/', '_opsfeast_data/recipes/inventory/',
                                                  '_opsfeast_data/recipes/report/')) for name in names))
            self.assertFalse(any('AGENTS.local' in name or '__pycache__' in name or '.opsfeast-instance' in name for name in names))
            target = self.root / 'wheel-install'
            archive.extractall(target)
        code = '''import sys
sys.path.insert(0, sys.argv[1])
sys.path.append(sys.argv[3])  # Selected environment's dependency directory, not checkout source.
from pathlib import Path
from opsfeast import Instance, Recipe, RootUnavailableError, CoreError
assert callable(Recipe.root)
assert isinstance(Recipe.host_info, property)
assert issubclass(RootUnavailableError, CoreError)
from root_access import candidates
from recipe_inspection import inspect_one
root = Path(sys.argv[2])
instance = Instance.open(root)
assert instance.inspect()['identity']['identity_status'] == 'placeholder'
from opsfeast import REPOSITORY_RECIPES
assert inspect_one(REPOSITORY_RECIPES / 'system/network/check/port', [])['status'] == 'success'
from retention_store import retain_general
from recipe_catalog import choose
from recipe_reports import run_report
from uuid import uuid4
profile = instance.init_profile('smoke')
assert (profile.root/'vault/.obsidian/snippets/opsfeast-mermaid-fit.css').is_file()
import json
assert 'opsfeast-mermaid-fit' in json.loads((profile.root/'vault/.obsidian/appearance.json').read_text())['enabledCssSnippets']
metadata = {'id':'synthetic-check','version':'1','access_mode':'read','retention':{
    'contract':'host-values','version':'0.2.0','description':'Synthetic count only.',
    'fields':{'count':{'type':'integer','unit':'items','description':'Observed count'}}}}
raw = {'host_id':'node','status':'partial','evidence_kind':'local','completed_at':'2026-10-19T00:00:00Z',
       'recipe':{'id':'synthetic-check','version':'1','reference':'alpha:check/count'},
       'data':{'count':0},'execution_access_mode':'read','source_observation_id':str(uuid4())}
receipt = retain_general(profile.root, raw, metadata, profile.root)
assert receipt['status'] == 'stored' and receipt['content_update']['status'] == 'success'
assert profile.retention.query()['records'][0]['data']['observations']['count']['value'] == 0
from contextlib import redirect_stdout
from io import StringIO
from opsfeast import main
import json
raw_path = profile.root/'observations/synthetic.json'
raw_path.write_text(json.dumps(raw))
with redirect_stdout(StringIO()) as captured:
    assert main(['observation','result','observations/synthetic.json','--raw','--root',str(profile.root)]) == 0
assert json.loads(captured.getvalue()) == raw
with redirect_stdout(StringIO()) as captured:
    assert main(['recipes','results','list','--json','--root',str(profile.root)]) == 0
assert json.loads(captured.getvalue())['results'] == []
assert not list((profile.root/'vault').rglob('*.sqlite3'))
report, path = run_report(profile.root, choose(profile.root, 'feast/report/retention-summary'), [])
assert report['status'] == 'success' and len(report['artifacts']) == 2
assert report['retention_sources'][0]['records']
import json
from retention_store import retain
inventory_raw = json.loads((REPOSITORY_RECIPES/'system/inventory/overview/examples/result.partitioned.synthetic.json').read_text())
receipt = retain(profile.root, inventory_raw)
assert receipt['status'] == 'stored', receipt
record = profile.retention.show(receipt['record_id'])
assert record['retention_definition']['contract'] == 'inventory-observations'
assert record['data']['inventory']['hardware']['memory_total_bytes'] is not None
assert inspect_one(REPOSITORY_RECIPES/'system/inventory/hardware', [])['retention']['schema_path'].endswith('inventory-routine.schema.json')
assert inspect_one(REPOSITORY_RECIPES/'system/inventory/overview', [])['runner_contract']=='valid-recipe-meal'
from opsfeast.menu_preferences import inspect as menu_preferences, mutate as menu_mutate, expand as menu_expand
from opsfeast.recipe_menu import bundle_sets
state=menu_preferences(profile)
assert state['schema_version']=='0.2.0'
state=menu_mutate(root,profile='smoke',expected_revision=state['revision'],action='set.create',changes={'title':'Installed meal','description':'','recipes':bundle_sets()[0]['recipes'],'meals':[],'selections':{}})
expanded,_=menu_expand(profile,[],[state['sets'][0]['id']])
assert len(expanded)==10
assert 'hosts' not in state['sets'][0]

from retention_consumers import catalog, dispatch, inspect_deliveries
installed_consumers = {c['id']: c for c in catalog(profile.root)['consumers']}
assert installed_consumers['vault']['source'] == 'builtin:vault'
assert installed_consumers['vault']['enabled'] is True
assert installed_consumers['backup-check']['enabled'] is False
assert choose(profile.root, 'system/inventory/overview')['consumers'][0]['id'] == 'vault'
assert len(inspect_deliveries(profile.root)['events']) == 2
local = profile.root/'consumers/counter'
local.mkdir(parents=True)
(local/'consumer.yaml').write_text(json.dumps({'schema_version':'0.1.0','id':'counter',
    'description':'Synthetic installed consumer','entrypoint':'main.py',
    'subscriptions':[{'event':'retention.observation.created','selector':{}}]}))
(local/'main.py').write_text("def execute(context):\\n    (context.root/'counter.txt').write_text(str(len(context.retention.query()['records'])))\\n    return {'status':'success'}\\n")
with (profile.root/'feast.yaml').open('a') as stream:
    stream.write('consumers: {counter: {source: \"local:consumers/counter\", enabled: true}}\\n')
assert dispatch(profile.root, 'counter')['status'] == 'success'
assert (profile.root/'counter.txt').read_text() == '2'
assert len(inspect_deliveries(profile.root, 'counter')['events'][0]['deliveries']) == 1
assert dispatch(profile.root, 'counter')['consumers'] == []
'''
        environment = dict(os.environ)
        environment.pop('PYTHONPATH', None)
        clean = self.root / 'clean'
        clean.mkdir()
        result = subprocess.run([sys.executable, '-B', '-c', code, str(target), str(clean), str(Path(__import__('yaml').__file__).parent.parent)], cwd='/',
                                env=environment, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        sdist = self.root / build_backend.build_sdist(str(self.root))
        import tarfile
        with tarfile.open(sdist) as archive:
            self.assertTrue(any(name.endswith('/tests/test_core_api.py') for name in archive.getnames()))


if __name__ == '__main__':
    unittest.main()
