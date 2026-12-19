"""Project Console with isolated installation storage and a synthetic Web probe."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from uuid import uuid4

from opsfeast.console_agent import ControlError, Publisher, Worker, main
from opsfeast.console_records import Records
from opsfeast.project_console import ProjectError, ProjectTransport
from opsfeast.storage import initialize_data_root
from opsfeast.web_settings import configure_port


class ProjectConsoleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.checkout = base / 'ops'
        self.checkout.mkdir()
        self.root = initialize_data_root(self.checkout, base / 'data')
        configure_port(self.checkout, 8756)
        self.marker = self.root / 'web-server.pid'
        self.marker.write_text(str(os.getpid()))
        self.reader = Records(self.root / 'console-records')
        self.enterContext(patch('opsfeast.project_console.REPOSITORY_ROOT', self.checkout))
        self.enterContext(patch('opsfeast.project_console.Path.cwd', return_value=self.checkout))
        self.http = self.enterContext(patch('opsfeast.project_console.build_opener')).return_value
        self.response = self.http.open.return_value.__enter__.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"agent_control_available":false,"admin_configured":true}'

    def test_direct_worker_without_controller_or_connect(self):
        out = io.StringIO()
        with patch('opsfeast.console_agent.Controls') as controls, patch('sys.stdin'), \
                contextlib.redirect_stdout(out):
            controls.return_value.read.return_value = {'op':'close','request_id':'close'}
            self.assertEqual(main(['--project', '--local']), 0)
        created, closed = map(json.loads, out.getvalue().splitlines())
        self.assertFalse(created['private_input'])
        self.assertEqual(created['state'], 'awaiting_connect')
        sid = created['session_id']
        self.assertEqual(created['reader_url'], 'http://127.0.0.1:8756/console/' + sid)
        self.assertEqual(closed['state'], 'closed')
        self.assertEqual(self.reader.snapshot(sid)['session']['host_id'], 'localhost')
        with self.reader.db() as db:
            self.assertFalse(db.execute('SELECT pid FROM session_worker WHERE session=?', (sid,)).fetchall())
        self.http.open.assert_called_once_with('http://127.0.0.1:8756/api/v1/setup', timeout=3)

    def test_host_binding_and_explicit_connect(self):
        out = io.StringIO()
        with patch('opsfeast.Instance.open') as opened, patch('sys.stdin'), \
                patch('opsfeast.console_agent.Controls') as controls, contextlib.redirect_stdout(out):
            profile = opened.return_value.profile.return_value
            profile.name, profile.root = 'lab', self.checkout
            profile.sessions.console_target.return_value = {'fingerprint': 'original'}
            profile.sessions.console.side_effect = RuntimeError('synthetic connection failure')

            def connect(timeout):
                created = json.loads(out.getvalue())
                self.assertEqual(created['profile'], 'lab')
                self.assertIn('?profile=lab&host_id=node', created['reader_url'])
                self.assertEqual(created['state'], 'awaiting_connect')
                profile.sessions.console.assert_not_called()
                return dict(op='connect', request_id='connect')

            controls.return_value.read.side_effect = connect
            self.assertEqual(main(['--project', '--host', 'node']), 1)
            opened.return_value.profile.assert_called_once_with(None)
            profile.sessions.console_target.assert_called_once_with('node')
            profile.sessions.console.assert_called_once()
            self.assertEqual(profile.sessions.console.call_args.kwargs['expected_fingerprint'], 'original')
            self.assertNotIn('synthetic connection failure', out.getvalue())
            self.assertIn('"type": "failed"', out.getvalue())

    def test_incremental_output_and_scope(self):
        pub = Publisher(ProjectTransport(), title='fixture', host_id='lab / node')
        worker = Worker(pub, MagicMock(), MagicMock())
        bid = pub.block('stdout', '測')
        self.assertEqual(self.reader.content(pub.sid, bid)['text'], '測')
        pub.append(bid, '試')
        pub.finish(bid)
        result = worker.request(dict(op='output', request_id='1', block_id=bid, offset=3))
        self.assertEqual((result['text'], result['next_offset']), ('試', 6))
        with self.assertRaisesRegex(ControlError, 'invalid_output_range'):
            worker.request(dict(op='output', request_id='2', block_id=bid, offset=1))
        with self.assertRaisesRegex(ControlError, 'invalid_output_block'):
            worker.request(dict(op='output', request_id='3', block_id=str(uuid4())))
        with self.assertRaisesRegex(ControlError, 'private_input_unavailable'):
            worker.request(dict(op='enter', request_id='4', secret_prompt='Password:'))
        self.marker.write_text('0')
        with self.assertRaisesRegex(ControlError, 'project_web_unavailable'):
            worker.request(dict(op='connect', request_id='5'))
        worker.opener.assert_not_called()

    def test_reject_wrong_checkout_permissions_or_unready_web(self):
        with patch('opsfeast.project_console.Path.cwd', return_value=self.root):
            with self.assertRaisesRegex(ProjectError, 'project_checkout_required'):
                ProjectTransport()
        self.root.chmod(0o755)
        with self.assertRaisesRegex(ProjectError, 'private_installation_required'):
            ProjectTransport()
        self.root.chmod(0o700)
        for invalid in (b'{}', b'{"admin_configured":false}', b'not json'):
            self.response.read.return_value = invalid
            with self.assertRaisesRegex(ProjectError, 'project_web_unavailable'):
                ProjectTransport()

    def test_no_override_or_attachment(self):
        for args in (['--url','http://localhost:9999'], ['--session',str(uuid4())], ['--token-fd','3']):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                main(['--project', '--host', 'node', *args])
        self.http.open.assert_not_called()
