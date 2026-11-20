"""Request-local preview reuse, mutation detection and isolation; no host execution."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from opsfeast import ConfigError, Instance, read_yaml
from opsfeast.inspection_snapshot import InspectionSnapshot, cached
from opsfeast.recipe_runs import RecipeRuns, prepare_pair


class InspectionSnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_mutable_results_are_isolated_and_scope_never_persists(self):
        calls = []
        @cached()
        def value(key='same'):
            calls.append(key)
            return {'items': [len(calls)]}
        with InspectionSnapshot():
            value()['items'].append('caller mutation')
            self.assertEqual(value(key='same'), {'items': [1]})
        self.assertEqual(value(), {'items': [2]})
        with InspectionSnapshot():
            self.assertEqual(value(), {'items': [3]})
        self.assertEqual(len(calls), 3)

    def test_config_change_is_detected_and_next_request_reads_new_content(self):
        path = self.root / 'hosts.yaml'
        path.write_text('value: before\n')
        with self.assertRaisesRegex(ConfigError, 'preflight_inputs_changed_retry'):
            with InspectionSnapshot():
                self.assertEqual(read_yaml(path)['value'], 'before')
                path.write_text('value: after\n')
        with InspectionSnapshot():
            self.assertEqual(read_yaml(path)['value'], 'after')

    def test_argument_types_are_preserved_in_cache_keys(self):
        @cached()
        def kind(value):
            return type(value)
        with InspectionSnapshot():
            for value in (1, True, 1.0, 'path', Path('path'), [], ()):
                self.assertIs(kind(value), type(value))

    def test_directory_additions_and_missing_optional_files_are_detected(self):
        source = self.root / 'recipe'
        source.mkdir()
        optional = self.root / 'inventory.yaml'
        @cached(watch=lambda: [source, optional])
        def inspect():
            return sorted(p.name for p in source.iterdir())
        for target in (source / 'new-helper.py', optional):
            with self.subTest(path=target.name), self.assertRaisesRegex(ConfigError, 'preflight_inputs_changed_retry'):
                with InspectionSnapshot():
                    inspect()
                    target.write_text('new content')
            target.unlink()

    def test_exceptions_are_not_reused_and_overlapping_threads_have_separate_caches(self):
        calls = []
        @cached()
        def failure():
            calls.append('attempt')
            raise ValueError('synthetic')
        with InspectionSnapshot():
            for _ in range(2):
                with self.assertRaises(ValueError):
                    failure()
        self.assertEqual(len(calls), 2)
        barrier = threading.Barrier(2, timeout=5)
        @cached()
        def owner():
            return threading.get_ident()
        def inspect(_):
            with InspectionSnapshot():
                first = owner()
                barrier.wait()
                self.assertEqual(first, owner())
                return first
        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = list(workers.map(inspect, range(2)))
        self.assertNotEqual(first, second)

    def test_multi_host_preview_scans_catalog_once_and_keeps_host_parameters_separate(self):
        from opsfeast import REPOSITORY_RECIPES
        import recipe_catalog
        import recipe_runner
        with redirect_stdout(io.StringIO()):
            profile = Instance.open(self.root).init_profile()
        names = [f'fixture-{i}' for i in range(12)]
        ref = 'system/account/inventory/local-users'
        (profile.root / 'hosts.yaml').write_text(json.dumps({'hosts': {
            host: {'connection': {'local': True}, 'recipes': {ref: {'vars': {'max_items': index + 1}}}}
            for index, host in enumerate(names)}}))
        body = {'profile': 'main', 'hosts': names, 'timeout': 30,
                'recipes': [{'reference': ref, 'vars': {}, 'inputs': []}]}
        service = RecipeRuns(self.root, self.root)
        self.addCleanup(service.close)
        with patch('recipe_catalog.inspect_one', wraps=recipe_catalog.inspect_one) as inspections, \
             patch('subprocess.Popen', side_effect=AssertionError('preview must not execute')):
            result = service.preview(body)
        self.assertEqual(inspections.call_count, len(list(REPOSITORY_RECIPES.rglob('recipe.yaml'))))
        self.assertEqual(len({p['fingerprint'] for p in result['pairs']}), len(names))
        with InspectionSnapshot():
            first = recipe_runner.preflight(profile.root, names[0], ref)[0]
            second = recipe_runner.preflight(profile.root, names[1], ref)[0]
            self.assertEqual(first.execution_recipe['effective_vars']['max_items'], 1)
            self.assertEqual(second.execution_recipe['effective_vars']['max_items'], 2)
        # A fresh preview may not reuse an old file digest or parameter result.
        before = result['pairs'][0]['fingerprint']
        config = json.loads((profile.root / 'hosts.yaml').read_text())
        config['hosts'][names[0]]['recipes'][ref]['vars']['max_items'] = 99
        (profile.root / 'hosts.yaml').write_text(json.dumps(config))
        self.assertNotEqual(service.preview(body)['pairs'][0]['fingerprint'], before)

    def test_cached_and_uncached_routine_plans_have_identical_fingerprints(self):
        with redirect_stdout(io.StringIO()):
            profile = Instance.open(self.root).init_profile()
        (profile.root / 'hosts.yaml').write_text('hosts: {fixture: {connection: {local: true}}}\n')
        args = profile.root, 'system/inventory/hardware', 'fixture', {}, [], {'properties': ['hardware.logical_cpus']}
        expected = prepare_pair(*args)
        with InspectionSnapshot():
            actual = prepare_pair(*args)
        self.assertEqual(actual, expected)
