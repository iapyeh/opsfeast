"""Single-file host settings exchange. Only the human Web adapter authorizes it."""
from contextlib import contextmanager
from copy import deepcopy
import hmac
import json
from pathlib import Path
import secrets
import uuid

import yaml

from . import host_secrets, load_profiles, read_yaml
from .host_conversion import _replace
from .host_settings import _Candidate, _load, _revision, _TextDocument, HostSettingsError
from .identity import _locked
from .site import SiteConflict, _atomic

LIMIT = 2 * 1024 * 1024
_PREVIEW_KEY = secrets.token_bytes(32)


@contextmanager
def _snapshot(product, profile, expected_revision):
    product = Path(product).resolve(strict=True)
    with _locked(product / '.opsfeast-profiles.json'):
        if load_profiles(product)['default_profile'] != profile:
            raise SiteConflict('revision_conflict')
        selected, _, _ = _load(product, profile)
        root = selected.root
        with _locked(root / '.opsfeast-host-settings.json'):
            selected, config, files = _load(product, profile)
            if selected.root != root or _revision(selected, files) != expected_revision:
                raise SiteConflict('revision_conflict')
            entry = root / 'hosts.yaml'
            if entry not in files or entry.is_symlink() or entry.stat().st_nlink != 1:
                raise HostSettingsError('invalid_host_source')
            yield entry, config, files


def _parse(path, text):
    if len(text.encode()) > LIMIT:
        raise HostSettingsError('yaml_too_large')
    # Prevent shared objects (including recursive aliases) before editing any fields.
    depth = 0
    for token in yaml.scan(text):
        if isinstance(token, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken)):
            raise HostSettingsError('yaml_alias_edit_unsupported')
        if isinstance(token, (yaml.tokens.BlockMappingStartToken, yaml.tokens.BlockSequenceStartToken,
                              yaml.tokens.FlowMappingStartToken, yaml.tokens.FlowSequenceStartToken)):
            depth += 1
            if depth > 64:
                raise HostSettingsError('invalid_host_yaml')
        elif isinstance(token, (yaml.tokens.BlockEndToken, yaml.tokens.FlowMappingEndToken,
                                yaml.tokens.FlowSequenceEndToken)):
            depth -= 1
    return read_yaml(_TextDocument(path, text))


def _dump(tree):
    text = yaml.safe_dump(tree, allow_unicode=True, sort_keys=False)
    if len(text.encode()) > LIMIT:
        raise HostSettingsError('yaml_too_large')
    return text


def _flat(config, files):
    entry = config.root / 'hosts.yaml'
    result = {}
    for path, raw in files.items():
        doc = _parse(path, raw.decode())
        for key in ('default', 'recipe_sources'):
            if key in doc:
                result[key] = doc[key]
        for key in ('groups', 'hosts'):
            if key in doc:
                result.setdefault(key, {}).update(doc[key])
        if path.parent != entry.parent:
            # Relative Recipe selectors depend on the declaring file's directory.
            for _, host in _index(doc).values():
                selectors = host.get('recipes', [])
                if isinstance(selectors, list):
                    for item in selectors:
                        values = [item] if isinstance(item, str) else [
                            item.get(k) for k in ('recipe', 'glob', 'directory')]
                        if any(isinstance(v, str) and v.startswith(('./', '../')) for v in values):
                            raise HostSettingsError('relative_recipe_source')
    result.setdefault('hosts', {})
    return result


def _index(tree):
    rows = {}
    for group, source in [(None, tree), *tree.get('groups', {}).items()]:
        for name, host in source.get('hosts', {}).items():
            if name in rows:
                raise HostSettingsError('duplicate_host')
            rows[name] = group, host
    return rows


def _credentials(rows):
    """Yield only real credentials, preserving null, empty and sudo control strings."""
    for name, (_, host) in rows.items():
        for user, owner in [(None, host), *host.get('users', {}).items()]:
            for field in ('password', 'sudo-password', 'vars.su.password', 'vars.sudo.password'):
                if '.' in field:
                    obj = owner.get('vars', {}).get(field.split('.')[1])
                    if not isinstance(obj, dict):
                        continue
                elif user is not None:
                    obj = owner
                else:
                    continue
                key = field.split('.')[-1]
                value = obj.get(key)
                if value is None or value == '' or ('sudo' in field and value == 'false'):
                    continue
                if not (isinstance(value, str) or host_secrets.is_reference(value)):
                    raise HostSettingsError('invalid_host_yaml')
                yield (name, user, field), obj, key


def export_yaml(product, profile, expected_revision, plaintext):
    with _snapshot(product, profile, expected_revision) as (entry, config, files):
        tree = _flat(config, files)
        for binding, obj, key in _credentials(_index(tree)):
            if plaintext:
                obj[key] = host_secrets.resolve(config, *binding, obj[key])
            else:
                del obj[key]
        text = _dump(tree)
        _Candidate(config.root, entry, text).check()
        return text


def _merge(current, incoming, overwrite):
    result = deepcopy(current)
    old = _index(result)
    for key in ('recipe_sources', 'default'):
        if key in incoming and (overwrite or key not in result):
            result[key] = incoming[key]
    for name, group in incoming.get('groups', {}).items():
        groups = result.setdefault('groups', {})
        if overwrite or name not in groups:
            members = groups.get(name, {}).get('hosts', {})
            groups[name] = {k: v for k, v in group.items() if k != 'hosts'}
            if members:
                groups[name]['hosts'] = members
    for name, (group, host) in _index(incoming).items():
        if name in old:
            if not overwrite:
                continue
            parent = old[name][0]
            del (result if parent is None else result['groups'][parent])['hosts'][name]
        target = result if group is None else result['groups'][group]
        target.setdefault('hosts', {})[name] = host
    return result


def _preserve(old, new):
    retained = 0
    for (name, user, field), source, key in _credentials(old):
        if name not in new:
            continue
        host = new[name][1]
        owner = host if user is None else host.get('users', {}).get(user)
        if owner is None:
            continue
        if '.' in field:
            owner = owner.get('vars', {}).get(field.split('.')[1])
        if not isinstance(owner, dict):
            continue
        missing = key not in owner
        if not missing and owner[key] != source[key]:
            continue
        # Do not silently redirect saved credentials, even through a changed jump.
        pending, seen = [name], set()
        while pending:
            target = pending.pop()
            if target in seen:
                continue
            seen.add(target)
            if target not in new or target not in old or (
                    new[target][1].get('connection') != old[target][1].get('connection')):
                raise HostSettingsError('credential_destination_changed')
            connection = new[target][1].get('connection', {})
            while isinstance(connection, dict):
                if 'host' in connection:
                    pending.append(connection['host'])
                connection = connection.get('via')
        if missing:
            owner[key] = source[key]
            retained += 1
    return retained


def import_yaml(product, profile, expected_revision, text, mode, convert, *, preview_id=None):
    if mode not in ('keep', 'overwrite', 'replace') or type(convert) is not bool:
        raise HostSettingsError('invalid_host_request')
    with _snapshot(product, profile, expected_revision) as (entry, config, files):
        current = _flat(config, files)
        incoming = _parse(entry, text)
        if not isinstance(incoming, dict) or not ('hosts' in incoming or 'groups' in incoming):
            raise HostSettingsError('invalid_host_yaml')
        if incoming.get('include', []) != []:
            raise HostSettingsError('single_file_required')
        incoming.pop('include', None)
        if set(incoming) - {'hosts', 'groups', 'default', 'recipe_sources'}:
            raise HostSettingsError('invalid_host_yaml')
        # Validate even conflicting entries that the keep strategy would ignore.
        supplied = _Candidate(config.root, entry, _dump(incoming))
        supplied.load(entry)
        old, uploaded = _index(current), _index(incoming)
        if any(host_secrets.is_reference(obj[key]) for _, obj, key in _credentials(uploaded)):
            raise HostSettingsError('foreign_secret')
        result = incoming if mode == 'replace' else _merge(current, incoming, mode == 'overwrite')
        if mode == 'keep':
            _Candidate(config.root, entry, _dump(_merge(current, incoming, True))).check()
        new = _index(result)
        selected = {k: new[k] for k in uploaded if mode != 'keep' or k not in old}
        retained = _preserve(old, new)
        raw_fields = [(binding, obj[key]) for binding, obj, key in _credentials(selected)
                      if isinstance(obj[key], str)]
        _Candidate(config.root, entry, _dump(result)).check()
        def shared(tree):
            return {**{k: tree.get(k) for k in ('default', 'recipe_sources')},
                    'groups': {g: {k: v for k, v in data.items() if k != 'hosts'}
                               for g, data in tree.get('groups', {}).items()}}
        old_fields = {binding for binding, _, _ in _credentials(old)}
        new_fields = {binding for binding, _, _ in _credentials(new)}
        changes = dict(removed_credentials=len(old_fields - new_fields),
                       added=sorted(new.keys()-old.keys()), removed=sorted(old.keys()-new.keys()),
                       updated=sorted(k for k in new.keys() & old.keys() if new[k] != old[k]),
                       conflicts=sorted(uploaded.keys() & old.keys()), retained=retained,
                       shared_changed=shared(current) != shared(result), sources=len(files),
                       plaintext=len(raw_fields), converted=len(raw_fields) if convert else 0)
        changes['unchanged'] = len(new) - len(changes['added']) - len(changes['updated'])
        payload = json.dumps([profile, expected_revision, mode, convert, text, changes]).encode()
        token = hmac.digest(_PREVIEW_KEY, payload, 'sha256').hex()
        if preview_id is None:
            return dict(changes, preview_id=token)
        if not preview_id.isascii() or not hmac.compare_digest(preview_id, token):
            raise SiteConflict('revision_conflict')
        if not (changes['added'] or changes['removed'] or changes['updated'] or
                changes['shared_changed'] or changes['converted']):
            raise HostSettingsError('no_host_changes')
        batch = uuid.uuid4().hex
        if convert and raw_fields:
            _replace(result, raw_fields, batch)
        output = _dump(result)
        committed = _Candidate(config.root, entry, output).check()
        # The entry backup retains its original include links. Included files stay untouched.
        if convert and raw_fields:
            try:
                host_secrets.save(config.root, batch, 'hosts.yaml', files[entry], raw_fields)
            except Exception:
                raise HostSettingsError('secret_storage_failed') from None
        else:
            backups = config.root / '.host-settings-backups'
            if backups.is_symlink():
                raise HostSettingsError('invalid_backup_directory')
            backups.mkdir(mode=0o700, exist_ok=True)
            folder = backups / batch
            folder.mkdir(mode=0o700)
            _atomic(folder / 'original.yaml', files[entry])
        if any(path.read_bytes() != data for path, data in files.items()):
            raise SiteConflict('revision_conflict')
        _atomic(entry, output.encode())
        return dict(backup_id=batch, converted=changes['converted'], remote_effects=False,
                    secret_cleanup=host_secrets.cleanup_after_write(config, committed))
