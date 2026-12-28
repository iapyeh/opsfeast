"""One saved-host diagnostic. Only return allowlisted evidence to Web."""
import access_check
from host_runtime import connected, now, privilege_test, username, verify_connection_identity
from management_view import user_accounts
from opsfeast import ConfigError, connection_error


def validate_scope(settings, scope):
    if not isinstance(scope, dict) or set(scope) != {'test', 'user'}:
        raise ConfigError('invalid diagnostic scope')
    mode, user = scope['test'], scope['user']
    if mode == 'connection' and user is None:
        return
    username(user)
    accounts = settings.get('users', {})
    if mode not in ('su', 'sudo') or user not in accounts:
        raise ConfigError('invalid diagnostic target')
    if mode == 'su' and user_accounts(settings)[0] == user:
        raise ConfigError('cannot switch to login')
    if mode == 'sudo' and accounts[user].get('sudo') is False:
        raise ConfigError('sudo disabled')


def connection_test(config, host, cls):
    report = {'connected': False, 'status': 'failed'}
    try:
        with connected(config, host, cls, 30, report) as session:
            verify_connection_identity(session, 30, report,
                authenticated_user=report.get('login_identity', {}).get('username'),
                configured_user=config.hosts[host]['connection'].get('user'))
            report['status'] = 'success'
    except Exception as exc:
        if not report['connected']:
            report['connection_reason'] = connection_error(exc).get('reason')
    return report


def check_one(config, host, scope):
    mode, user = scope['test'], scope['user']
    cls = access_check.runtime_class()
    if mode == 'connection':
        report = connection_test(config, host, cls)
    else:
        report = privilege_test(config, host, mode, targets=[user], session_class=cls)
    login = report.get('login_identity', {}).get('username') or user_accounts(config.hosts[host])[0] or '—'
    tests = []

    def add(test, account, status, reason=None):
        tests.append(dict(test=test, user=account, status=status, reason_code=reason))

    def login_checks(result, verified):
        if not result['connected']:
            add('connection', login, 'failed', result.get('connection_reason') or 'connection_failed')
            return
        add('connection', login, 'success')
        if verified:
            add('identity', login, 'success')
        else:
            add('identity', login, 'failed', 'identity_failed')

    login_checks(report, bool(report.get('connection_identity')))
    groups = report.get('groups', [])
    if mode != 'connection' and not groups:
        add(mode, user, 'skipped', 'login_unavailable')
    for group in groups:
        steps = group['steps']
        if not steps:
            login_checks(group, False)
            add(mode, user, 'skipped', 'login_unavailable')
            continue
        step = steps[0]
        stage = step.get('stage', '')
        reason = stage + '_failed' if stage else step.get('reason_code')
        if mode == 'sudo' and user != login:
            if step.get('su_identity_verification', {}).get('status') != 'success':
                add('su', user, step['status'], reason)
                add('sudo', user, 'skipped', 'su_failed')
            else:
                add('su', user, 'success')
                add(mode, user, step['status'], reason)
        else:
            add(mode, user, step['status'], reason)
        restored = group['parent_identity_verification']['status'] == 'success'
        add('restoration', login, 'success' if restored else 'failed', None if restored else 'restoration_failed')
    if any(item.get('cleanup_error') for item in [report, *groups]):
        add('cleanup', login, 'failed', 'cleanup_failed')
    elif report['connected']:
        add('cleanup', login, 'success')
    failure = next((t for t in tests if t['status'] == 'failed'), None)
    return dict(host=host, login=login, tests=tests, root=None, finished_at=now(),
                status='failed' if failure else report['status'],
                reason=failure['reason_code'] if failure else None)
