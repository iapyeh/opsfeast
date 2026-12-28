"""Human-started, in-memory Web view of check-access. No raw transport output."""
from copy import deepcopy
from threading import Lock, Thread
from uuid import uuid4

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from opsfeast import ConfigError
from opsfeast.host_settings import _load, _revision
from opsfeast.site import SiteConflict
from .host_test import check_one, validate_scope
from access_check import account_label, check_many, summary_tests
from host_runtime import now
from root_access import candidates


def root_path(config, report):
    """Find UID 0 evidence usable by the collector's limited candidate policy."""
    access = report.get('access', {})
    login = access.get('login_identity', {}).get('username')
    if not login or report.get('cleanup_error') or access.get('restoration_verified') is not True:
        return None
    if access.get('connection_identity', {}).get('effective_uid') == 0:
        return {'user': login, 'via': 'login'}
    others = {a['user']: a for a in report['accounts'] if a['role'] == 'su'}
    for user in candidates(config, report['host'], login):
        if user == login:
            if access.get('sudo', {}).get('status') == 'success' and access.get('actual_identity', {}).get('effective_uid') == 0:
                return {'user': login, 'via': 'sudo'}
            continue
        account = others.get(user, {})
        checks = account.get('checks', {})
        if account.get('status') != 'success' or checks.get('cleanup_error'):
            continue
        for group in checks.get('groups', []):
            if group.get('cleanup_error') or group['parent_identity_verification']['status'] != 'success':
                continue
            for step in group['steps']:
                su = step.get('su_identity_verification', {})
                if su.get('status') != 'success':
                    continue
                if su['actual']['effective_uid'] == 0:
                    return {'user': user, 'via': 'su'}
                if step['identity_verification']['status'] == 'success' and step['identity']['effective_uid'] == 0:
                    return {'user': user, 'via': 'su+sudo'}
    return None


def project(config, report):
    rows = summary_tests(report)
    if report.get('connection_reason') and not report['connected']:
        rows[0]['reason_code'] = report['connection_reason']
    login = account_label(report)
    return {'host': report['host'], 'status': report['status'], 'login': login,
            'root': root_path(config, report), 'tests': rows,
            'reason': report['reason_code'], 'finished_at': report['finished_at']}


class AccessRuns:
    """One current or completed diagnostic per Profile, independent of the tab."""
    def __init__(self, product):
        self.product = product
        self.lock = Lock()
        self.latest = {}

    def read(self, profile):
        from opsfeast import Instance
        selected = Instance.open(self.product).profile(profile)
        with self.lock:
            return deepcopy(self.latest.get((profile, selected.root)))

    def start(self, profile, hosts, expected_revision, previous_id, scope=None):
        if (not isinstance(hosts, list) or not hosts or not all(isinstance(h, str) and h for h in hosts)
                or len(set(hosts)) != len(hosts)):
            raise HTTPException(422, 'invalid_access_targets')
        selected, config, files = _load(self.product, profile)
        if _revision(selected, files) != expected_revision:
            raise SiteConflict('stale review')
        if any(h not in config.hosts or not config.hosts[h].get('enabled', True) for h in hosts):
            raise HTTPException(422, 'invalid_access_targets')
        if scope is not None:
            if len(hosts) != 1:
                raise HTTPException(422, 'invalid_access_targets')
            validate_scope(config.hosts[hosts[0]], scope)
        key = (profile, selected.root)
        with self.lock:
            last = self.latest.get(key, {})
            if last.get('status') == 'running' or last.get('id') != previous_id:
                raise SiteConflict('check already started')
            run = {'id': str(uuid4()), 'profile': profile, 'revision': expected_revision,
                   'started_at': now(), 'status': 'running',
                   'hosts': {h: {'host': h, 'status': 'pending'} for h in hosts}}
            if scope is not None:
                run['scope'] = scope
            worker = Thread(target=self.execute, args=(run, config, hosts), name='host-access-check')
            worker.start()
            self.latest[key] = run
            return deepcopy(run)

    def execute(self, run, config, hosts):
        def progress(stage, item):
            host = item['host']
            if stage == 'finish':
                value = project(config, item)
            elif stage in ('start', 'account_start'):
                value = {'host': host, 'status': 'running', 'user': item.get('user') or item.get('configured_user')}
            else:
                return
            with self.lock:
                run['hosts'][host] = value

        state = 'error'
        try:
            if 'scope' in run:
                row = check_one(config, hosts[0], run['scope'])
                with self.lock:
                    run['hosts'][hosts[0]] = row
            else:
                check_many(config.root, hosts, threads=4, include_users=True, progress=progress, config=config)
            state = 'complete'
        except Exception:
            # Transport exceptions may contain private connection data.
            pass
        finally:
            with self.lock:
                for row in run['hosts'].values():
                    if row['status'] in ('pending', 'running'):
                        row['status'] = 'unknown'
                run.update(status=state, finished_at=now())


def install(app, *, product, require_admin, human_authenticated, json_body):
    runs = AccessRuns(product)

    def authorize(request):
        require_admin(request)
        if 'authorization' in request.headers or not human_authenticated(request):
            raise HTTPException(401, 'administrator_login_required')

    @app.get('/api/v1/hosts/access')
    def current(request: Request, profile: str):
        authorize(request)
        try:
            return {'run': runs.read(profile)}
        except (ConfigError, OSError):
            raise HTTPException(422, 'access_profile_unavailable') from None

    @app.post('/api/v1/hosts/access', status_code=202)
    async def start(request: Request):
        authorize(request)
        body = await json_body(request, 262144)
        keys = {'profile', 'hosts', 'expected_revision', 'previous_id', 'confirm'}
        if 'scope' in body:
            if not isinstance(body['scope'], dict):
                raise HTTPException(422, 'invalid_access_scope')
            keys.add('scope')
        if set(body) != keys or body.pop('confirm', None) is not True:
            raise HTTPException(422, 'access_confirmation_required')
        try:
            return {'run': await run_in_threadpool(runs.start, **body)}
        except SiteConflict:
            raise HTTPException(409, 'access_review_changed') from None
        except (ConfigError, OSError, ValueError):
            raise HTTPException(422, 'access_configuration_unavailable') from None
