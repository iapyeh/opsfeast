"""Preview and convert one host source per administrator confirmation."""
from copy import deepcopy
import io
from pathlib import Path
import uuid

import yaml

from . import host_secrets, load_profiles, read_yaml
from .host_settings import _Candidate, _definition, _load, _revision, _TextDocument, HostSettingsError
from .identity import _locked
from .site import SiteConflict, _atomic


def _records(config, path):
    for host, settings in config.hosts.items():
        if config.sources[host] != path:
            continue
        owners = list(settings.get('users', {}).items())
        for user, account in owners:
            for field in ('password', 'sudo-password'):
                value = account.get(field)
                if isinstance(value, str) and value and not (field == 'sudo-password' and value == 'false'):
                    yield (host, user, field), value
        for user, owner in [*owners, (None, settings)]:
            for mode in ('su', 'sudo'):
                section = owner.get('vars', {}).get(mode)
                if isinstance(section, dict):
                    value = section.get('password')
                    if isinstance(value, str) and value and not (mode == 'sudo' and value == 'false'):
                        yield (host, user, f'vars.{mode}.password'), value


def preview(installation, profile):
    if load_profiles(installation)['default_profile'] != profile:
        raise SiteConflict('revision_conflict')
    selected, config, files = _load(installation, profile)
    sources = []
    for path in files:
        rows = [dict(host=host, user=user, field=field)
                for (host, user, field), _ in _records(config, path)]
        if rows:
            sources.append(dict(source=path.relative_to(selected.root).as_posix(), rows=rows))
    return dict(schema_version='0.1.0', profile=profile, revision=_revision(selected, files),
                provider=host_secrets.PROVIDER, sources=sources)


def _replace(document, records, batch):
    for index, ((host, user, field), password) in enumerate(records):
        hosts, _ = _definition(document, host)
        target = hosts[host]
        if user is not None:
            target = target['users'][user]
        *parts, key = field.split('.')
        for part in parts:
            target = target[part]
        if target[key] != password:
            raise HostSettingsError('yaml_semantics_changed')
        target[key] = {'secret': f'{batch}/{index}'}


def convert(installation, profile, source, expected_revision):
    installation = Path(installation).resolve(strict=True)
    with _locked(installation / '.opsfeast-profiles.json'):
        if load_profiles(installation)['default_profile'] != profile:
            raise SiteConflict('revision_conflict')
        selected, _, _ = _load(installation, profile)
        root = selected.root
        with _locked(root / '.opsfeast-host-settings.json'):
            selected, config, files = _load(installation, profile)
            if selected.root != root or _revision(selected, files) != expected_revision:
                raise SiteConflict('revision_conflict')
            path = next((p for p in files if p.relative_to(root).as_posix() == source), None)
            if path is None:
                raise HostSettingsError('invalid_host_source')
            records = list(_records(config, path))
            if not records:
                raise HostSettingsError('no_plaintext_credentials')
            batch, _ = _commit_source(config, files, path, records,
                                   lambda tree, batch: _replace(tree, records, batch))
            return dict(schema_version='0.1.0', profile=profile, source=source, converted=len(records),
                        backup_id=batch, remote_effects=False)


def _commit_source(config, files, path, records, edit):
    """Called under the Profile and host-settings locks with a checked revision."""
    from ruamel.yaml import YAML
    root = config.root
    source = path.relative_to(root).as_posix()
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise HostSettingsError('invalid_host_source')
    raw = files[path]
    text = raw.decode('utf-8')
    if any(isinstance(t, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken)) for t in yaml.scan(text)):
        raise HostSettingsError('yaml_alias_edit_unsupported')
    batch = uuid.uuid4().hex
    editor = YAML(typ='rt')
    editor.preserve_quotes = True
    editor.version = (1, 1)
    document = editor.load(text)
    expected = deepcopy(config.documents[path])
    for tree in (document, expected):
        edit(tree, batch)
    output = io.StringIO()
    editor.dump(document, output)
    candidate = output.getvalue()
    if read_yaml(_TextDocument(path, candidate)) != expected:
        raise HostSettingsError('yaml_semantics_changed')
    committed = _Candidate(root, path, candidate).check()
    host_secrets.save(root, batch, source, raw, records)
    if any(p.read_bytes() != content for p, content in files.items()):
        raise SiteConflict('revision_conflict')
    _atomic(path, candidate.encode())
    return batch, committed
