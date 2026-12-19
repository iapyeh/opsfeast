"""Trusted checkout worker. No HTTP writer, administrator or grant credentials."""
import json
import os
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from . import REPOSITORY_ROOT
from .workflow_river import NoRedirect
from .console_records import Records, RecordError
from .console_transport import RecordTransport
from .storage import resolve_data_root
from .web_settings import read_port
from .web.process import FILENAME


class ProjectError(ValueError):
    pass


class ProjectTransport(RecordTransport):
    project_mode = True

    def __init__(self):
        if Path.cwd().resolve() != REPOSITORY_ROOT.resolve():
            raise ProjectError('project_checkout_required')
        self.root = resolve_data_root(REPOSITORY_ROOT, required=True)
        # The existing private installation is the trust boundary. Never
        # initialize a store, accept a caller-selected URL or obtain Web tokens.
        directory = self.root / 'console-records'
        for path in (self.root, directory):
            if (path.is_symlink() or not path.is_dir() or path.stat().st_uid != os.geteuid()
                    or path.stat().st_mode & 0o077):
                raise ProjectError('private_installation_required')
        database = directory / 'console-blocks.sqlite3'
        if database.is_symlink() or not database.is_file():
            raise ProjectError('existing_console_records_required')
        self.port = read_port(REPOSITORY_ROOT, data_root=self.root)
        if self.port is None:
            raise ProjectError('missing_web_port')
        self.origin = f'http://127.0.0.1:{self.port}'
        self.http = build_opener(ProxyHandler({}), NoRedirect())
        self.pid = self.check_web()
        super().__init__(Records(directory), None)

    def check_web(self):
        try:
            marker = self.root / FILENAME
            if marker.is_symlink() or not marker.is_file() or marker.stat().st_size > 32:
                raise ValueError()
            pid = int(marker.read_text(encoding='ascii'))
            if pid <= 0 or pid != getattr(self, 'pid', pid):
                raise ValueError()
            os.kill(pid, 0)
            if (resolve_data_root(REPOSITORY_ROOT, required=True) != self.root
                    or read_port(REPOSITORY_ROOT, data_root=self.root) != self.port):
                raise ValueError()
            with self.http.open(self.origin + '/api/v1/setup', timeout=3) as response:
                setup = json.loads(response.read(4096))
                if (response.status != 200 or not isinstance(setup, dict)
                        or setup.get('admin_configured') is not True
                        or type(setup.get('agent_control_available')) is not bool):
                    raise ValueError()
            return pid
        except Exception as exc:
            raise ProjectError('project_web_unavailable') from exc

    def output(self, publisher, body):
        bid = body.get('block_id')
        if (set(body) - {'op', 'request_id', 'block_id', 'offset'}
                or not isinstance(bid, str) or bid not in publisher.offsets):
            raise ProjectError('invalid_output_block')
        try:
            page = self.records.content(publisher.sid, bid, body.get('offset', 0))
        except RecordError as exc:
            raise ProjectError('invalid_output_range') from exc
        return {'state': 'output', 'block_id': bid, **page}
