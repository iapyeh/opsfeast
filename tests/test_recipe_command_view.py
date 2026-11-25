"""Plate command projections use temporary Console and saved result fixtures."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from opsfeast.console_records import Records
from opsfeast.recipe_command_trace import inventory_command, plate_commands, recipe_reference
from opsfeast.recipe_command_view import command_view, source_command
from opsfeast.workflow_river import WorkflowRiver


class RecipeCommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.records = Records(self.root)
        self.profile = SimpleNamespace(name='main', root=self.root)
        self.hardware = 'system/inventory/hardware'
        self.workflow = ':workflow'
        self.river = WorkflowRiver(self.records, profile='main', host_id='node', title='Fixture',
                                   reference=self.workflow, run_id='fixture', origin='', plate_trace=True)
        self.plate = {'id': self.river.session_id, 'state': 'running', 'tasks': [
            {'host_id': 'node', 'reference': self.hardware},
            {'host_id': 'node', 'reference': self.workflow},
        ]}

    def test_inventory_records_command_before_return_and_separates_output_states(self):
        evidence = {'exitcode': 3, 'stdout': '正常', 'stdout_truncated': True, 'stderr': None}
        with plate_commands(self.root, self.plate['id'], 'main', 'node', self.workflow):
            with recipe_reference(self.hardware), inventory_command('synthetic inventory command', evidence):
                (row,) = command_view(self.profile, self.plate, self.records, host='node')['items']
                self.assertEqual(row['status'], 'streaming')
                self.assertEqual(row['reference'], self.hardware)
        (row,) = command_view(self.profile, self.plate, self.records, reference=self.hardware)['items']
        self.assertEqual(row['exitcode'], 3)
        self.assertEqual(row['stdout']['text'], '正常')
        self.assertEqual(row['stdout']['state'], 'truncated')
        self.assertEqual(row['stderr']['state'], 'missing')
        self.assertEqual(command_view(self.profile, self.plate, self.records, host='other')['items'], [])

    def test_workflow_exposes_stream_before_exit_and_preserves_result(self):
        session = Mock()
        result = SimpleNamespace(exitcode=7, stop_reason='completed', termination_status='confirmed',
                                 stdout_truncated=False, stderr_truncated=False)
        job = session.start.return_value
        job.stdout = 'live chunk'
        job.stderr = ''
        job.wait.return_value = result
        job.done = False

        def observe(_):
            (row,) = command_view(self.profile, self.plate, self.records, reference=self.workflow)['items']
            self.assertEqual(row['stdout']['text'], 'live chunk')
            self.assertEqual(row['status'], 'streaming')
            job.done = True

        with patch('opsfeast.workflow_river.time.sleep', side_effect=observe):
            self.assertIs(self.river.execute(session, ['fixture'], timeout=1), result)
        (row,) = command_view(self.profile, self.plate, self.records)['items']
        self.assertEqual(row['exitcode'], 7)
        self.assertEqual(row['stderr']['text'], '')
        self.assertEqual(row['stderr']['state'], 'captured')
        session.start.assert_called_once()

    def test_plate_capture_failure_does_not_retry_or_replace_workflow_outcome(self):
        session = Mock()
        result = SimpleNamespace(exitcode=0, stop_reason='completed', termination_status='confirmed',
                                 stdout_truncated=False, stderr_truncated=False)
        job = session.start.return_value
        job.stdout, job.stderr, job.done = '', '', True
        job.wait.return_value = result
        with (
            patch.object(self.records, 'add_block', side_effect=OSError('fixture')),
            patch('sys.stderr') as stderr,
        ):
            self.assertIs(self.river.execute(session, ['fixture'], timeout=1), result)
        self.assertIn('Command evidence incomplete', ''.join(str(call) for call in stderr.write.call_args_list))
        session.start.assert_called_once()

    def test_old_inventory_uses_only_associated_evidence_and_marks_uncaptured_stream(self):
        self.plate['state'] = 'completed'
        self.plate['tasks'][0]['result'] = {'result_id': 'observations/known.json'}
        raw = {'host_id': 'node', 'recipe': {'reference': self.hardware}, 'probes': [
            {'command': ['uname', '-s'], 'status': 'success', 'exitcode': 0, 'stdout': 'Linux'},
            {'command': 'not dispatched', 'reason_code': 'budget_exhausted'},
        ]}
        with patch('recipe_reports.show_result', return_value=raw):
            (row,) = command_view(self.profile, self.plate, self.records)['items']
        self.assertEqual(row['source'], 'saved_result')
        self.assertEqual(row['command']['text'], 'uname -s')
        self.assertIsNone(row['stderr']['text'])

    def test_source_lookup_uses_exact_saved_probe_while_plate_runs(self):
        result_id = 'observations/known.json'
        self.plate['tasks'][0]['result'] = {'result_id': result_id}
        raw = {'host_id': 'node', 'recipe': {'reference': self.hardware}, 'probes': [
            {'id': 'first', 'command': 'same command', 'stdout': 'other invocation'},
            {'id': 'second', 'command': 'same command', 'stdout': 'x' * 4096, 'stderr': 'detail'},
            {'id': 'skipped', 'command': 'not run', 'status': 'not_attempted'},
        ]}
        with patch('recipe_reports.show_result', return_value=raw) as show:
            self.assertIsNone(source_command(self.profile, self.plate, 'elsewhere', result_id, 'second'))
            self.assertIsNone(source_command(self.profile, self.plate, 'node', 'observations/other.json', 'second'))
            show.assert_not_called()
            row = source_command(self.profile, self.plate, 'node', result_id, 'second')
            self.assertEqual(row['id'], result_id + ':1')
            self.assertEqual(row['stdout']['text'], 'x' * 4096)
            self.assertFalse(row['stdout']['preview_truncated'])
            self.assertEqual(row['stderr']['text'], 'detail')
            self.assertIsNone(source_command(self.profile, self.plate, 'node', result_id, 'skipped'))
