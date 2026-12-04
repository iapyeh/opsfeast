"""Bounded read-only activity projections; synthetic saved evidence only."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from opsfeast.recipe_activity import activity_summary


class ActivitySummaryTests(unittest.TestCase):
    def test_plate_host_counts_track_execution_not_collection_coverage(self):
        from opsfeast.recipe_activity import plate_host_counts, plate_host_lifecycle

        tasks = [{'host_id': host, 'state': state} for host, state in (
            ('ended', 'partial'), ('ended', 'failed'), ('active', 'running'),
            ('active', 'queued'), ('waiting', 'queued'),
        )]
        entry = {'details': {'targets': []}}
        running = plate_host_lifecycle({'state': 'running', 'tasks': tasks})
        self.assertEqual(plate_host_counts(entry, running), {
            'total_hosts': 3, 'completed_hosts': 1, 'incomplete_hosts': 1, 'waiting_hosts': 1,
        })
        ended = plate_host_lifecycle({'state': 'failed', 'tasks': tasks})
        self.assertEqual(plate_host_counts(entry, ended), {
            'total_hosts': 3, 'completed_hosts': 3, 'incomplete_hosts': 0, 'waiting_hosts': 0,
        })

    def test_plate_gap_status_reads_saved_evidence_before_expansion(self):
        from opsfeast.recipe_activity import attach_plate_gap_status

        with TemporaryDirectory() as directory:
            root = Path(directory)
            result = root/'observations'/'saved.json'
            result.parent.mkdir()
            result.write_text('first')
            task = {'reference': 'system/inventory/resource-metrics', 'host_id': 'node',
                    'state': 'partial', 'result': {'result_path': str(result)}}
            plate = {'tasks': [task]}
            summary = {'host_id': 'node', 'only_ignored_fields': True}
            with patch('result_diagnostics.diagnose', return_value=summary) as diagnose:
                self.assertTrue(attach_plate_gap_status(root, plate)['tasks'][0]['only_ignored_fields'])
                attach_plate_gap_status(root, plate)
                diagnose.assert_called_once_with(root, 'observations/saved.json', kind='operation')
                result.write_text('revised')
                diagnose.return_value = {**summary, 'only_ignored_fields': False}
                self.assertFalse(attach_plate_gap_status(root, plate)['tasks'][0]['only_ignored_fields'])
                self.assertEqual(diagnose.call_count, 2)

    def test_timeout_can_find_saved_member_without_changing_worker_outcome(self):
        from opsfeast.recipe_activity import interrupted_task_result
        start = '2026-11-24T01:34:10Z'
        end = '2026-11-24T01:44:10Z'
        sampled = '2026-11-24T01:34:30Z'
        task = {'reference': 'hardware', 'host_id': 'node', 'composition': True,
                'reason_code': 'worker_deadline', 'started_at': start, 'completed_at': end}
        plate = {'id': 'plate', 'tasks': [task, {**task, 'reference': 'system'}]}
        batch = {'run_id': 'obs', 'recipe_reference': 'feast/meal', 'started_at': sampled,
                 'targets': [{'host_id': 'node'}]}
        result = {'result_id': 'observations/member.json', 'recipe_reference': 'hardware', 'host_id': 'node',
                  'recipe_id': 'member', 'observation_run_id': 'obs', 'completed_at': sampled,
                  'status': 'success', 'retention': {'status': 'stored'}}
        rows = [result, {**result, 'recipe_id': 'recipe-meal', 'result_id': 'observations/meal.json'}]
        profile = SimpleNamespace(root=None, retention=SimpleNamespace(runs=lambda: [batch]),
                                  results=lambda **_: {'results': rows})
        wrapper = {'meal_run_id': 'meal', 'children': [
            {'recipe': {'reference': ref}, 'source_observation_id': ref} for ref in ('hardware', 'system')]}
        with patch('recipe_reports.show_result', side_effect=[wrapper, {'meal_run_id': 'meal', 'source_observation_id': 'hardware'}]):
            self.assertEqual(interrupted_task_result(profile, plate, 0), {
                'result_id': result['result_id'], 'status': 'success', 'completed_at': sampled,
                'retention_status': 'stored', 'association': 'matched'})
        self.assertEqual(task['reason_code'], 'worker_deadline')
        wrapper['children'].pop()
        with patch('recipe_reports.show_result', side_effect=[wrapper, {'meal_run_id': 'meal', 'source_observation_id': 'hardware'}]):
            self.assertIsNone(interrupted_task_result(profile, plate, 0))
        batch['web_run_id'] = plate['id']
        self.assertEqual(interrupted_task_result(profile, plate, 0)['association'], 'recorded')
        rows.append({**result, 'result_id': 'observations/ambiguous.json'})
        self.assertIsNone(interrupted_task_result(profile, plate, 0))

    def test_staged_parent_and_worker_observations_form_one_activity_row(self):
        from opsfeast.recipe_activity import group_web_activity
        parent = {'time': '2026-11-18T00:00:00Z', 'status': 'completed_with_gaps',
                  'recipe_reference': 'system/inventory/hardware',
                  'recipe_references': ['system/inventory/hardware'], 'river_url': '/console/plate/history'}
        workers = [{'id': 'batch-' + host, 'web_run_id': 'plate', 'time': '2026-11-18T01:00:00Z',
                    'title': 'Recipe', 'recipe_reference': 'system/inventory/hardware',
                    'recipe_titles': ['Recipe'], 'meal_titles': [], 'status': 'success',
                    'details': {'targets': [{'host_id': host, 'status': 'success', 'retention_status': 'stored'}]},
                    'result_links': [{'result_id': host + '.json', 'host_id': host}]} for host in ('a', 'b')]
        for items in (workers, list(reversed(workers))):
            (row,) = group_web_activity(items, {'plate': parent})
            self.assertEqual(row['id'], 'plate')
            self.assertEqual(row['river_url'], parent['river_url'])
            self.assertEqual(row['status'], parent['status'])
            self.assertEqual(row['time'], parent['time'])
            self.assertEqual(len(row['result_links']), 2)
            self.assertEqual({target['host_id'] for target in row['details']['targets']}, {'a', 'b'})

    def test_pipeline_stages_missing_data_and_successful_receipts_are_independent(self):
        run={'targets':[{'host_id':'node','status':'partial','reason_code':'package_security_pipeline_incomplete','retention_status':'stored'}]}
        raw={'data':{'stages':[{'stage':'collection','status':'partial','reason_code':'os_package_inventory_incomplete','private_vars':'omit'},{'stage':'advisories','status':'failed','reason_code':'vendor_distribution_unsupported_or_unidentified'},{'stage':'report','status':'partial','reason_code':'package_security_report_incomplete'}],'gaps':['vendor_distribution_unsupported_or_unidentified'],'package_snapshot':{'complete':False,'collected_count':0,'packages':[{'private':'omit'}],'gaps':['package_database_changed_during_collection'],'platform_details':{'gaps':['esxi_xml_unparseable:system version get']}}},'retention':{'status':'stored'},'content_update':{'status':'success'}}
        result=activity_summary(run,[{'host_id':'node','result_id':'observations/synthetic.json','raw':raw}])
        self.assertEqual(result['incomplete_hosts'],1);issue=result['issues'][0]
        self.assertEqual(len(issue['stages']),3);self.assertEqual(issue['packages']['collected_count'],0)
        self.assertEqual(issue['receipts'],{'retention':'stored','content_update':'success'})
        self.assertIn('esxi_xml_unparseable:system version get',issue['gaps'])
        self.assertNotIn('private',str(result))

    def test_missing_raw_does_not_invent_success_and_rows_are_bounded(self):
        run={'targets':[{'host_id':'ok','status':'success','retention_status':'stored'},*[{'host_id':str(i),'status':'unsupported'} for i in range(25)]]}
        result=activity_summary(run)
        self.assertEqual(result['completed_hosts'],1);self.assertEqual(result['incomplete_hosts'],25)
        self.assertEqual(len(result['issues']),20);self.assertEqual(result['omitted_hosts'],5)
        self.assertNotIn('stages',result['issues'][0])

    def test_failed_retention_is_not_completed_collection(self):
        result=activity_summary({'targets':[{'host_id':'node','status':'success','retention_status':'failed'}]})
        self.assertEqual(result['incomplete_hosts'],1);self.assertEqual(result['issues'][0]['status'],'success')
