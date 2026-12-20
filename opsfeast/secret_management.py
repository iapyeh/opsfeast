"""Host Secrets management 0.1.0. Only the Web adapter authorizes disclosure."""
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat

from . import ConfigError, host_secrets, load_profiles
from .host_conversion import _commit_source
from .host_settings import _definition, _load, _revision, HostSettingsError
from .identity import _locked
from .site import SiteConflict

VERSION = '0.1.0'
FIELDS = ('password', 'sudo-password')
LEGACY = ('vars.su.password', 'vars.sudo.password')


def _slots(config):
    from management_view import user_accounts
    for host, settings in config.hosts.items():
        accounts = dict(settings.get('users', {}))
        login, _ = user_accounts(settings)
        if login:
            accounts.setdefault(login, {})
        for user, owner in [*accounts.items(), (None, settings)]:
            if user is not None:
                for field in FIELDS:
                    if field not in owner or host_secrets.is_reference(owner[field]):
                        yield (host, user, field), owner.get(field)
            for field in LEGACY:
                section = owner.get('vars', {}).get(field.split('.')[1])
                if isinstance(section, dict) and host_secrets.is_reference(section.get('password')):
                    yield (host, user, field), section['password']


def _describe(config, binding):
    host, user, field = binding
    return dict(host=host, user=user, field=field,
                source=config.sources[host].relative_to(config.root).as_posix())


def inventory(installation, profile):
    selected, config, files = _load(installation, profile)
    slots = dict(_slots(config))
    counts = Counter(ref['secret'] for ref in slots.values() if ref)
    rows, available = [], []
    for binding, ref in slots.items():
        row = _describe(config, binding)
        if ref:
            rows.append(dict(row, reference=ref['secret'], uses=counts[ref['secret']]))
        else:
            available.append(row)
    return dict(schema_version=VERSION, profile=profile, revision=_revision(selected, files),
                rows=rows, available=available, provider=host_secrets.PROVIDER)


def audit(root, actor, profile, action, outcome, binding=None):
    event = dict(schema_version=VERSION, at=datetime.now(timezone.utc).isoformat(),
                 actor=actor, profile=profile, action=action, outcome=outcome)
    if binding:
        event.update(zip(('host', 'user', 'field'), binding))
    path = root / 'host-secret-audit.jsonl'
    flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags, 0o600), 'ab') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
                info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise ConfigError('unsafe_audit_file')
        stream.write((json.dumps(event) + '\n').encode())
        stream.flush()
        os.fsync(stream.fileno())


def _remove_record(root, ref):
    batch, index = ref['secret'].split('/')
    directory = host_secrets._private_dir(root / '.opsfeast-secrets')
    path = host_secrets._private_dir(directory / batch) / index
    if path.is_symlink() or not path.is_file():
        raise ConfigError('unsafe_record')
    path.unlink()


def _change(config, files, binding, ref, password):
    host, user, field = binding
    def edit(document, batch):
        owners, _ = _definition(document, host)
        target = owners[host]
        if user is not None:
            target = target.setdefault('users', {}).setdefault(user, {})
        *parts, key = field.split('.')
        for part in parts:
            target = target[part]
        if (ref is None and key in target) or target.get(key) != ref:
            raise SiteConflict('revision_conflict')
        if password is None:
            del target[key]
        else:
            target[key] = {'secret': batch + '/0'}

    records = [] if password is None else [(binding, password)]
    batch = _commit_source(config, files, config.sources[host], records, edit)
    cleanup = 'not_needed'
    if ref:
        try:
            _remove_record(config.root, ref)
            cleanup = 'removed'
        except (ConfigError, OSError):
            cleanup = 'unconfirmed'
    return dict(backup_id=batch, previous_record=cleanup, remote_effects=False)


def operate(installation, audit_root, actor, action, profile, expected_revision, binding=None, password=None):
    installation = Path(installation).resolve(strict=True)
    with _locked(installation / '.opsfeast-profiles.json'):
        if load_profiles(installation)['default_profile'] != profile:
            raise SiteConflict('revision_conflict')
        selected, _, _ = _load(installation, profile)
        root = selected.root
        with _locked(root / '.opsfeast-host-settings.json'):
            selected, config, files = _load(installation, profile)
            if selected.root != root or expected_revision != _revision(selected, files):
                raise SiteConflict('revision_conflict')
            slots = dict(_slots(config))
            if action != 'check':
                if binding not in slots or (slots[binding] is None) != (action == 'add'):
                    raise HostSettingsError('invalid_secret_target')
                ref = slots[binding]
                if action in ('update', 'delete') and list(slots.values()).count(ref) != 1:
                    raise HostSettingsError('secret_still_referenced')
            def record(outcome):
                audit(audit_root, actor, profile, action, outcome, binding)
            record('requested')
            try:
                if action == 'check':
                    checks = []
                    for target, value in slots.items():
                        if value is None:
                            continue
                        try:
                            host_secrets.resolve(config, *target, value)
                            state = 'verified'
                        except ConfigError:
                            state = 'unavailable'
                        checks.append(dict(_describe(config, target), state=state))
                    result = dict(checks=checks)
                elif action in ('reveal', 'copy'):
                    result = dict(password=host_secrets.resolve(config, *binding, ref))
                elif action in ('add', 'update', 'delete'):
                    if action != 'delete' and (not isinstance(password, str) or not password or
                            (binding[2] in ('sudo-password', 'vars.sudo.password') and password == 'false')):
                        raise HostSettingsError('invalid_secret_value')
                    result = _change(config, files, binding, ref, None if action == 'delete' else password)
                else:
                    raise HostSettingsError('invalid_secret_action')
            except Exception:
                record('failed')
                raise
            record('completed')
            return dict(schema_version=VERSION, **result)
