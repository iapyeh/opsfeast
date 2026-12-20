#!/usr/bin/env python3
"""Manage OpsFeast profiles, inspect configuration and explicitly test connections."""
from __future__ import annotations

import argparse
import copy
import fnmatch
import getpass
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import traceback
import unicodedata

try:
    import yaml
except ImportError:
    raise SystemExit('PyYAML is required. Install it with this Python: python -m pip install PyYAML')


class ConfigError(ValueError):
    pass


class RuntimeEnvironmentError(ConfigError):
    """A controlled local runtime diagnostic, safe to preserve in failure reports."""

    def __init__(self, report):
        self.report = report
        super().__init__(f'{report["summary"]} Required SSHScript: {report["required_version"]}; '
                         f'import: {report["import_version"]}; distribution: {report["distribution_version"]}; '
                         f'Python: {report["interpreter"]}. No Session was created. '
                         + '\n' + json.dumps(report, indent=2, ensure_ascii=False))


class _MissingAuthenticationSource(ConfigError):
    """A resolved SSH hop has no user-selected authentication source."""


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if not (REPOSITORY_ROOT / 'tools' / 'opsfeast.py').is_file():
    from importlib.resources import files
    REPOSITORY_ROOT = Path(str(files('_opsfeast_data')))
# Transitional private tool imports; callers only import the public package.
_tools = str(REPOSITORY_ROOT / 'tools')
if Path(_tools).is_dir() and _tools not in sys.path:
    sys.path.append(_tools)
REPOSITORY_RECIPES = REPOSITORY_ROOT / 'recipes'
INSTANCE_DEFINITION = 'feast.yaml'
INSTANCE_SCHEMA = {'schema_version': 1, 'kind': 'opsfeast'}
DEFAULT_HOST_ICON = '🍎'
DEFAULT_USER_ICON = '👤'

LEGACY_INSTANCE_DEFINITION = 'my-ops.yaml'
LEGACY_INSTANCE_SCHEMA = {'schema_version': 1, 'kind': 'sshscript-ops'}


def validate_icon(value, where):
    if not isinstance(value, str) or len(value) != 1 or not unicodedata.category(value).startswith('S'):
        raise ConfigError(f'{where}: expected exactly one Unicode Symbol code point')
    return value


def exclusive_path(root, current, legacy, label):
    """Use one naming generation; never silently choose between two files."""
    current_path, legacy_path = root / current, root / legacy
    current_present = current_path.exists() or current_path.is_symlink()
    legacy_present = legacy_path.exists() or legacy_path.is_symlink()
    if current_present and legacy_present:
        raise ConfigError(f'conflicting {label}: {current_path} and {legacy_path}; keep one after reviewing both')
    return legacy_path if legacy_present else current_path


def registry_path(installation=None):
    return exclusive_path(Path(installation) if installation is not None else REPOSITORY_ROOT, '.opsfeast.yaml', '.my-ops.yaml', 'profile registries')


def definition_path(root):
    return exclusive_path(root, INSTANCE_DEFINITION, LEGACY_INSTANCE_DEFINITION, 'Feast definitions')


def instance_definition(root):
    path = definition_path(root)
    if path.is_symlink():
        raise ConfigError(f'refuses scaffold symlink: {path}')
    expected = LEGACY_INSTANCE_SCHEMA if path.name == LEGACY_INSTANCE_DEFINITION else INSTANCE_SCHEMA
    data = mapping(read_yaml(path), str(path), (*expected, 'namespace', 'overview_months', 'vault', 'consumers', 'services'))
    if type(data.get('schema_version')) is not int or any(data.get(k) != v for k, v in expected.items()):
        raise ConfigError(f'{path}: unsupported management directory definition')
    if 'namespace' in data:
        from retention_store import validate_settings
        validate_settings(data)
    elif any(k in data for k in ('overview_months', 'vault', 'consumers', 'services')):
        raise ConfigError('overview_months requires a namespace')


def profile_name(value):
    string(value, 'profile name')
    if (value in ('.', '..') or value != value.strip() or '/' in value or '\\' in value or
            any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ConfigError('profile name cannot contain path separators, control characters or surrounding whitespace, or be . or ..')
    return value


def profile_root(location, installation=None):
    path = Path(location).expanduser()
    return (path if path.is_absolute() else (Path(installation) if installation is not None else REPOSITORY_ROOT) / path).resolve()


def profile_description(value):
    if not isinstance(value, str) or len(value) > 1000 or any((ord(c) < 32 and c not in '\n\t') or ord(c) == 127 for c in value):
        raise ConfigError('profile description must be text of at most 1000 characters without control characters')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise ConfigError('profile description must contain valid Unicode text') from None
    return value


def load_profiles(installation=None):
    pointer = registry_path(installation)
    if not pointer.exists() and not pointer.is_symlink():
        return {'schema_version': 2, 'default_profile': None, 'profiles': {}}
    if pointer.is_symlink() or not pointer.is_file():
        raise ConfigError(f'profile registry must be a regular file: {pointer}')
    data = mapping(read_yaml(pointer), str(pointer))
    version = data.get('schema_version')
    if type(version) is not int:
        raise ConfigError(f'{pointer}: unsupported locator version')
    if version == 1:
        mapping(data, str(pointer), ('schema_version', 'root'))
        location = string(data.get('root'), f'{pointer}: root')
        return {'schema_version': 2, 'default_profile': 'default',
                'profiles': {'default': {'root': location}}}
    if version != 2:
        raise ConfigError(f'{pointer}: unsupported locator version')
    mapping(data, str(pointer), ('schema_version', 'default_profile', 'profiles', 'web'))
    if 'web' in data:
        from .web_settings import validate
        validate(data['web'])
    if 'default_profile' not in data:
        raise ConfigError('profile registry must contain default_profile')
    profiles = mapping(data.get('profiles'), f'{pointer}: profiles')
    paths = set()
    for name, item in profiles.items():
        profile_name(name)
        item = mapping(item, f'{pointer}: profile', ('root', 'description'))
        if 'description' in item: profile_description(item['description'])
        root = profile_root(string(item.get('root'), f'{pointer}: root'), installation)
        if root in paths:
            raise ConfigError('multiple profiles refer to the same management directory')
        paths.add(root)
    default = data.get('default_profile')
    if (profiles and (not isinstance(default, str) or default not in profiles)) or (not profiles and default is not None):
        raise ConfigError('default_profile must identify a registered profile')
    return data


def save_profiles(data, installation=None):
    pointer = registry_path(installation)
    if pointer.is_symlink() or (pointer.exists() and not pointer.is_file()):
        raise ConfigError(f'profile registry must be a regular file: {pointer}')
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=pointer.parent,
                                     prefix='.opsfeast-', suffix='.tmp', delete=False) as stream:
        temporary = Path(stream.name)
        try:
            yaml.safe_dump(data, stream, sort_keys=False, allow_unicode=True)
            stream.close()
            os.replace(temporary, pointer)
        finally:
            temporary.unlink(missing_ok=True)


def registered_root(data, name, installation=None):
    if name not in data['profiles']:
        raise ConfigError(f'unknown profile: {name}')
    root = profile_root(data['profiles'][name]['root'], installation)
    if not root.is_dir():
        raise ConfigError(f'management directory not found: {root}')
    definition = definition_path(root)
    if definition.exists() or definition.is_symlink():
        instance_definition(root)
    entry = root / 'hosts.yaml'
    if not entry.is_file() or not entry.resolve().is_relative_to(root):
        raise ConfigError(f'management entry hosts.yaml missing or outside root: {root}')
    return root


def resolve_root(root=None, profile=None):
    if root is not None:
        if profile is not None:
            raise ConfigError('specify either a management directory or --profile, not both')
        root = Path(root).expanduser()
        definition = definition_path(root)
        if definition.exists() or definition.is_symlink():
            instance_definition(root)
        return root
    data = load_profiles()
    name = profile if profile is not None else data['default_profile']
    if name is None:
        raise ConfigError('no registered profiles; run opsfeast.py init or specify a directory')
    return registered_root(data, name)


def init_plan(argument=None, profile=None):
    if argument is None:
        name = 'main'
        root = REPOSITORY_ROOT / 'feasts' / name
    elif '/' in argument or '\\' in argument or Path(argument).is_absolute():
        root = Path(argument).expanduser()
    else:
        name = profile_name(argument)
        root = REPOSITORY_ROOT / 'feasts' / name
    if argument is None or not ('/' in argument or '\\' in argument or Path(argument).is_absolute()):
        registered = load_profiles()['profiles'].get(name)
        if registered is not None:
            root = profile_root(registered['root'])
    return registration_plan(root, profile)


def registration_plan(root, profile=None):
    data = load_profiles()
    root = root.expanduser().resolve()
    for existing, item in data['profiles'].items():
        if profile_root(item['root']) == root:
            if profile is not None and profile != existing:
                raise ConfigError(f'directory already registered as {existing}; its profile name is preserved')
            return root, existing, data
    name = profile_name(profile if profile is not None else root.name)
    suggestion = f'{root.parent.name}.{root.name}'
    while name in data['profiles']:
        message = f'profile {name} already refers to another directory; choose a name (suggestion: {suggestion})'
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise ConfigError(message + '; pass --profile NAME')
        print(message)
        try:
            choice = input('New profile name (Enter to cancel): ').strip()
        except (EOFError, KeyboardInterrupt):
            raise ConfigError('registration cancelled') from None
        if not choice:
            raise ConfigError('registration cancelled')
        try:
            name = profile_name(choice)
        except ConfigError:
            print('Invalid profile name; try again.')
    return root, name, data


def register_profile(root, name, data):
    checkout = REPOSITORY_ROOT.resolve(strict=True)
    location = root.relative_to(checkout).as_posix() if root.is_relative_to(checkout) else str(root)
    data['profiles'][name] = {**data['profiles'].get(name, {}), 'root': location}
    if data['default_profile'] is None:
        data['default_profile'] = name
    save_profiles(data)


def list_profiles(data=None, numbered=False, json_output=False):
    from console_output import human_output, table, print_report
    data = load_profiles() if data is None else data
    if not data['profiles']:
        if json_output:
            print_report({'report_version': '0.1.0', 'profiles': []}, json_output=True)
        else:
            print('No registered profiles. Run opsfeast.py init or opsfeast.py attach <directory> first.')
        return
    rows = []
    if not human_output(json_output) and not json_output:
        print('PROFILE  ROOT  STATUS  DEFAULT  DESCRIPTION')
    for index, (name, item) in enumerate(data['profiles'].items(), 1):
        prefix = f'{index}. ' if numbered else ''
        mark = (' [current default]' if numbered else ' *') if name == data['default_profile'] else ''
        root = profile_root(item['root'])
        status = 'available'
        try:
            registered_root(data, name)
        except ConfigError:
            try:
                root.stat()
                status = 'invalid'
            except FileNotFoundError:
                status = 'missing'
            except OSError:
                status = 'unavailable'
        except OSError:
            status = 'unavailable'
        rows.append([index if numbered else name, name, str(root), status, name == data["default_profile"], item.get('description','')])
        if not human_output(json_output) and not json_output:
            print(f"{prefix}{name}  {root}  {status}{mark}")
            if item.get('description'): print('  '+json.dumps(item['description'],ensure_ascii=False))
    if json_output:
        print_report({"report_version": "0.1.0", "profiles": [{"name": r[1], "root": r[2], "status": r[3], "default": r[4], "description": r[5]} for r in rows]}, json_output=True)
    elif human_output():
        print(table(["selection", "profile", "root", "status", "default", "description"] if numbered else
                    ["profile", "root", "status", "default", "description"], rows if numbered else [row[1:] for row in rows]))


def detach_profile(name):
    name = profile_name(name)
    if name == 'main':
        raise ConfigError('main is a reserved profile and cannot be detached')
    data = load_profiles()
    if name not in data['profiles']:
        raise ConfigError(f'unknown profile: {name}')
    root = profile_root(data['profiles'][name]['root'])
    was_default = data['default_profile'] == name
    if was_default:
        if 'main' not in data['profiles']:
            raise ConfigError('cannot detach the default profile: main is not registered; use another profile first')
        registered_root(data, 'main')
        data['default_profile'] = 'main'
    del data['profiles'][name]
    save_profiles(data)
    print(f'Detached profile: {name}  {root}')
    print(f'Default profile: {data["default_profile"]}')
    print('Management directory and its contents preserved; no connection or recipe execution performed.')
    return 0


def set_default_profile(name):
    data = load_profiles()
    registered_root(data, name)
    data['default_profile'] = name
    save_profiles(data)
    return name


def use_profile(name=None):
    data = load_profiles()
    if not data['profiles']:
        list_profiles(data)
        return 1
    if name is None:
        list_profiles(data, numbered=True)
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            print('Select explicitly with opsfeast.py use <profile>.')
            return 1
        names = list(data['profiles'])
        while True:
            try:
                selection = input('Enter number or profile name (Enter to cancel): ').strip()
            except (EOFError, KeyboardInterrupt):
                print('Cancelled.')
                return 0
            if not selection:
                print('Cancelled.')
                return 0
            if selection in data['profiles']:
                name = selection
                break
            if selection.isdecimal() and 1 <= int(selection) <= len(names):
                name = names[int(selection) - 1]
                break
            print('Invalid selection; choose a listed number or profile name.')
    set_default_profile(name)
    print(f'Default profile: {name}')
    return 0


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate keys and YAML merge keys rather than silently overriding."""


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        if key_node.tag == 'tag:yaml.org,2002:merge':
            raise ConfigError('YAML merge keys (<<) are not supported')
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str):
            raise ConfigError(f'mapping keys must be strings (line {key_node.start_mark.line + 1})')
        if key in result:
            raise ConfigError(f'duplicate YAML key (line {key_node.start_mark.line + 1})')
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


from .inspection_snapshot import cached as _inspection_cached


@_inspection_cached(watch=lambda path: [path])
def read_yaml(path):
    try:
        return yaml.load(path.read_text(encoding='utf-8'), Loader=UniqueLoader)
    except yaml.YAMLError as exc:
        # Parser snippets may contain passwords; report location without the input.
        mark = getattr(exc, 'problem_mark', None)
        location = f' line {mark.line + 1}, column {mark.column + 1}' if mark else ''
        raise ConfigError(f'{path}:{location} invalid YAML or unsupported tag') from None
    except (OSError, UnicodeError, ConfigError) as exc:
        raise ConfigError(f'{path}: {exc}') from None


def mapping(value, where, allowed=None):
    if not isinstance(value, dict):
        raise ConfigError(f'{where}: expected a mapping')
    if allowed is not None and set(value) - set(allowed):
        raise ConfigError(f'{where}: unsupported fields')
    return value


def string(value, where):
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f'{where}: expected a non-empty string')
    return value


def group_names(value, where):
    """Validate membership without rewriting the user's scalar/list representation."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        raise ConfigError(f'{where}: expected a string or list of strings')
    for name in value:
        string(name, where + ': group name')
    return value


def plain_values(value, where, active=None):
    """Keep vars JSON-like; reject dates, binary values, and recursive YAML aliases."""
    active = set() if active is None else active
    if isinstance(value, (list, dict)):
        if id(value) in active:
            raise ConfigError(f'{where}: recursive YAML alias')
        active.add(id(value))
        if isinstance(value, dict):
            for item in value.values():
                plain_values(item, where, active)
        else:
            for item in value:
                plain_values(item, where, active)
        active.remove(id(value))
    elif type(value) is float and not math.isfinite(value):
        raise ConfigError(f'{where}: non-finite numbers are not supported')
    elif value is not None and type(value) not in (str, int, float, bool):
        raise ConfigError(f'{where}: unsupported YAML value type; quote date-like strings')


class Validator:
    def __init__(self, root):
        self.root = root.resolve(strict=True)
        if not self.root.is_dir():
            raise ConfigError('management root must be a directory')
        self.default_recipes = {}
        self.effective_recipes = {}
        self.default_host_icon = DEFAULT_HOST_ICON
        self.default_user_icon = DEFAULT_USER_ICON
        self.group_icon_defaults = {}
        self.user_icon_defaults = {}
        self.host_user_icons = {}
        self.hosts = {}
        self._raw_hosts = {}
        self.groups = {}
        self._group_definitions = {}
        self.group_sources = {}
        self.sources = {}
        self.documents = {}
        self.loaded = set()
        self.active = []
        self.edges = {}
        self.selected = {}
        self.recipe_sources = {}
        self.default_recipe_sources = {name: {'enabled': True, 'vars': {}} for name in ('bundle', 'profile')}
        self.recipe_entries = {}
        self.recipe_skips = {}
        self.execution_recipe = None
        self.notes = []

    def inside(self, path):
        resolved = path.resolve()
        if not resolved.is_relative_to(self.root):
            raise ConfigError(f'path outside management root: {path}')
        return resolved

    def read_document(self, path):
        """Internal seam for validating an uncommitted configuration document."""
        return read_yaml(path)

    def path(self, text, source):
        string(text, f'{source}: path')
        if '://' in text:
            raise ConfigError(f'{source}: remote URLs are not supported')
        path = Path(text)
        return self.inside(path if path.is_absolute() else source.parent / path)

    def recipe_location(self, text, source, cli=False, check_exists=True):
        """Resolve one source explicitly; never fall back to another source."""
        string(text, f'{source}: recipe path')
        if '://' in text:
            raise ConfigError('remote recipe URLs are not supported')
        path = Path(text)
        canonical_text = text[len('bundle:'):] if text.startswith('bundle:') else text
        info = {'name': 'repository', 'root': REPOSITORY_RECIPES, 'reference': canonical_text,
                **self.default_recipe_sources['bundle']}
        if ':' in text and not path.is_absolute() and not text.startswith(('./', '../')):
            name, relative = text.split(':', 1)
            if not relative or Path(relative).is_absolute() or relative.startswith('~'):
                raise ConfigError('source-qualified recipe requires a nonempty relative path')
            if name == 'bundle':
                pattern = relative
            elif name:
                if name not in self.recipe_sources:
                    raise ConfigError(f'unknown recipe source: {name}')
                info.update(self.recipe_sources[name], name=name)
            else:
                info.update(self.default_recipe_sources['profile'], name='profile', root=self.root / 'recipes')
            pattern = relative
        elif text == 'recipes' or text.startswith('recipes/'):
            if cli:
                raise ConfigError('omit the recipes/ prefix from --recipe; use system/inventory/overview')
            pattern = text[len('recipes'):].lstrip('/') or '.'
        elif path.is_absolute() and path.is_relative_to(REPOSITORY_RECIPES):
            pattern = text
        elif path.is_absolute() or text.startswith(('./', '../')):
            info.update(self.default_recipe_sources['profile'], name='profile', root=self.root)
            self.path(text, source)  # Check containment even when this source is disabled.
            info['scope'] = self
            info['pattern'], info['origin'] = text, source
            return info
        else:
            pattern = text
        # Validate relative containment even for a disabled/missing source,
        # without requiring the source to exist or opening recipe files.
        root = Path(info['root']).resolve()
        candidate = Path(pattern)
        candidate = (candidate if candidate.is_absolute() else root / candidate).resolve()
        if not candidate.is_relative_to(root):
            raise ConfigError('recipe path outside its source root')
        info.update(root=root, pattern=pattern, origin=root / 'selection.yaml')
        info['scope'] = Validator(root) if info['enabled'] and check_exists else None
        return info

    def recipe_scope(self, text, source):
        info = self.recipe_location(text, source)
        if not info['enabled']:
            raise ConfigError('recipe source is disabled')
        return info['scope'], info['pattern'], info['origin']

    def recipe_inside(self, path):
        if path.is_relative_to(REPOSITORY_RECIPES):
            return Validator(REPOSITORY_RECIPES).inside(path)
        for item in self.recipe_sources.values():
            if item['enabled'] and path.is_relative_to(item['root']):
                return Validator(item['root']).inside(path)
        return self.inside(path)

    def icon_default(self, kind, groups=()):
        for group in groups:
            values = self.group_icon_defaults.get(group, {})
            if kind in values:
                return values[kind]
        return getattr(self, f'default_{kind}_icon')

    def load(self, path):
        path = self.inside(path)
        if path in self.active:
            raise ConfigError('include cycle: ' + ' -> '.join(map(str, self.active + [path])))
        if path in self.loaded:
            return
        entry = path == self.inside(self.root / 'hosts.yaml') and not self.active
        data = mapping(self.read_document(path), str(path), ('include', 'hosts', 'groups', 'recipe_sources', 'default') if entry else ('include', 'hosts', 'groups'))
        if entry:
            defaults = mapping(data.get('default', {}), f'{path}: default')
            if 'groups' in defaults:
                raise ConfigError(f'{path}: default.groups has moved to top-level groups; move group icon definitions to groups.<id>.icon')
            mapping(defaults, f'{path}: default', ('icon', 'users', 'recipes'))
            from recipe_settings import normalize
            self.default_recipes = normalize(defaults.get('recipes', {}))
            icons = mapping(defaults.get('icon', {}), f'{path}: default.icon', ('host', 'user'))
            for kind in ('host', 'user'):
                if kind in icons:
                    setattr(self, f'default_{kind}_icon', validate_icon(icons[kind], f'{path}: default.icon.{kind}'))
            users = mapping(defaults.get('users', {}), f'{path}: default.users')
            for user, values in users.items():
                string(user, f'{path}: default.users: account name')
                where = f'{path}: default.users.{user}'
                values = mapping(values, where, ('icon', 'email'))
                if 'icon' in values:
                    self.user_icon_defaults[user] = validate_icon(values['icon'], where + '.icon')
                if 'email' in values and (not isinstance(values['email'], str) or '\x00' in values['email']):
                    raise ConfigError(f'{where}.email: expected a string without NUL')
            for name, settings in mapping(data.get('recipe_sources', {}), 'recipe_sources').items():
                if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', name) or name == 'repository':
                    raise ConfigError('recipe source names must be simple identifiers; repository is reserved')
                where = f'{path}: recipe_sources.{name}'
                if name in self.default_recipe_sources:
                    settings = mapping(settings, where, ('path', 'enabled', 'vars'))
                    if 'path' in settings:
                        text = string(settings['path'], where + '.path')
                        if '://' in text:
                            raise ConfigError(f'{where}.path: must be a local default recipe root')
                        supplied = Path(text).expanduser()
                        supplied = (supplied if supplied.is_absolute() else path.parent / supplied).resolve()
                        expected = (REPOSITORY_RECIPES if name == 'bundle' else self.root / 'recipes').resolve()
                        if supplied != expected:
                            raise ConfigError(f'{where}.path: must resolve to the default recipe root; register a separate source for another path')
                    enabled = settings.get('enabled', True)
                    if type(enabled) is not bool:
                        raise ConfigError(f'{where}.enabled: expected a boolean')
                    variables = mapping(settings.get('vars', {}), where + '.vars')
                    plain_values(variables, where + '.vars')
                    self.default_recipe_sources[name] = {'enabled': enabled, 'vars': variables}
                    continue
                settings = mapping(settings, where, ('path', 'enabled', 'vars'))
                text = string(settings.get('path'), where + '.path')
                if '://' in text:
                    raise ConfigError(f'{where}: source path must be local')
                enabled = settings.get('enabled', True)
                if type(enabled) is not bool:
                    raise ConfigError(f'{where}.enabled: expected a boolean')
                variables = mapping(settings.get('vars', {}), where + '.vars')
                plain_values(variables, where + '.vars')
                location = Path(text).expanduser()
                location = (location if location.is_absolute() else path.parent / location).resolve()
                self.recipe_sources[name] = {'root': location, 'enabled': enabled, 'vars': variables}
        self.documents[path] = data
        includes = data.get('include', [])
        if not isinstance(includes, list):
            raise ConfigError(f'{path}: include must be a list')
        self.active.append(path)
        for item in includes:
            string(item, f'{path}: include')
            if any(char in item for char in '*?['):
                raise ConfigError(f'{path}: include cannot contain glob patterns')
            self.load(self.path(item, path))
        definitions = mapping(data.get('groups', {}), f'{path}: groups')
        for group, definition in definitions.items():
            string(group, f'{path}: group ID')
            where = f'{path}: groups.{group}'
            definition = mapping(definition, where, ('label', 'description', 'icon', 'hosts', 'recipes'))
            if group in self._group_definitions:
                raise ConfigError(f'duplicate group {group}: {self.group_sources[group]} and {path}')
            label = string(definition.get('label', group), where + '.label')
            description = definition.get('description', '')
            if not isinstance(description, str) or '\x00' in description:
                raise ConfigError(f'{where}.description: expected a string without NUL')
            if '\x00' in label:
                raise ConfigError(f'{where}.label: expected a string without NUL')
            icons = mapping(definition.get('icon', {}), where + '.icon', ('host', 'user'))
            self._group_definitions[group] = {
                'label': label, 'description': description,
                'icon': {kind: validate_icon(value, f'{where}.icon.{kind}') for kind, value in icons.items()},
                'recipes': __import__('recipe_settings').normalize(definition.get('recipes', {}))}
            self.group_sources[group] = path
        self._add_hosts(mapping(data.get('hosts', {}), f'{path}: hosts'), path)
        for group, definition in definitions.items():
            self._add_hosts(mapping(definition.get('hosts', {}), f'{path}: groups.{group}.hosts'), path, group)
        self.active.pop()
        self.loaded.add(path)
        if not self.active:
            self._resolve_groups()

    def _add_hosts(self, hosts, path, primary=None):
        for host, config in hosts.items():
            string(host, f'{path}: host ID')
            if host in self.hosts:
                raise ConfigError(f'duplicate host {host}: {self.sources[host]} and {path}')
            if isinstance(config, dict) and 'groups' in config:
                raise ConfigError(f'{path}: {host}: groups has been renamed to group; use group: NAME or group: [NAME, ...]')
            host_config = dict(mapping(config, f'{path}: {host}', ('connection', 'enabled', 'group', 'users', 'vars', 'recipes', 'identity_key', 'label', 'description', 'icon')))
            memberships = group_names(host_config.get('group', []), f'{path}: {host}.group')
            if primary is not None:
                host_config['group'] = list(dict.fromkeys([primary, *memberships]))
            self._raw_hosts[host] = host_config
            self.hosts[host] = host_config
            self.sources[host] = path

    def _resolve_groups(self):
        """Build one catalog and apply presentation after the whole include tree loads."""
        self.groups = copy.deepcopy(self._group_definitions)
        for definition in self.groups.values():
            if not definition.get('recipes'):
                definition.pop('recipes', None)
        for definition in self.groups.values():
            definition['hosts'] = []
        self.group_icon_defaults = {group: definition['icon'] for group, definition in self.groups.items()}
        self.host_user_icons = {}
        for host, raw in self._raw_hosts.items():
            host_config = copy.deepcopy(raw)
            path = self.sources[host]
            groups = group_names(host_config.get('group', []), f'{path}: {host}.group')
            from recipe_settings import normalize, resolved
            local = raw.get('recipes', {})
            local_options = normalize(local) if isinstance(local, dict) else {}
            if not isinstance(local, (dict, list)):
                raise ConfigError('recipes must be a reference mapping or selection list')
            self.effective_recipes[host] = resolved(self.default_recipes,
                [self.groups.get(group, {}).get('recipes', {}) for group in groups], local_options)
            from opsfeast.recipe_execution import normalize as execution_policy
            for options in self.effective_recipes[host].values():
                execution_policy(options.get('execution'))
            fallback = self.icon_default('host', groups)
            self.host_user_icons[host] = self.icon_default('user', groups)
            host_config['icon'] = validate_icon(host_config.get('icon', fallback), f'{path}: {host}.icon')
            if 'users' in host_config:
                users = mapping(host_config['users'], f'{path}: {host}.users')
                host_config['users'] = {}
                for user, account in users.items():
                    where = f'{path}: {host}.users.{user}'
                    account = dict(mapping(account, where))
                    account['icon'] = validate_icon(account.get('icon', self.user_icon_defaults.get(user, self.host_user_icons[host])), where + '.icon')
                    host_config['users'][user] = account
            for group in dict.fromkeys(groups):
                self.groups.setdefault(group, {'label': group, 'description': '', 'icon': {}, 'hosts': []})['hosts'].append(host)
            self.hosts[host] = host_config

    def connection(self, value, where, active=None, reference=False):
        active = set() if active is None else active
        value = mapping(value, where)
        if id(value) in active:
            raise ConfigError(f'{where}: recursive connection alias')
        active.add(id(value))
        if 'local' in value:
            mapping(value, where, ('local',))
            if value['local'] is not True or reference:
                raise ConfigError(f'{where}: local must be true and cannot be used as a jump host')
            active.remove(id(value))
            return []
        if 'host' in value:
            if not reference or set(value) != {'host'}:
                raise ConfigError(f'{where}: host reference is only allowed alone under via')
            target = string(value['host'], where + '.host')
            if target not in self.hosts:
                raise ConfigError(f'{where}: unknown host reference {target}')
            target_connection = self.hosts[target].get('connection')
            if isinstance(target_connection, dict) and target_connection.get('local') is True:
                raise ConfigError(f'{where}: local host cannot be used as a jump host')
            active.remove(id(value))
            return [target]
        alias = 'ssh_config_alias' in value
        allowed = {'ssh_config_alias', 'via'} if alias else {'hostname', 'port', 'user', 'identity_file', 'via', 'proxy_command'}
        allowed |= {'allow_agent', 'look_for_keys', 'proxy_environment'}
        mapping(value, where, allowed)
        if 'proxy_environment' in value:
            from process_environment import validate
            validate(value['proxy_environment'], where + '.proxy_environment')
            if not alias and 'proxy_command' not in value:
                raise ConfigError(f'{where}: proxy_environment requires proxy_command or an SSH config proxy')
        for field in ('allow_agent', 'look_for_keys'):
            if field in value and type(value[field]) is not bool:
                raise ConfigError(f'{where}.{field}: must be a Boolean')
        string(value.get('ssh_config_alias' if alias else 'hostname'), where)
        for field in ('user', 'identity_file', 'proxy_command'):
            if field in value:
                string(value[field], where + '.' + field)
        if 'proxy_command' in value and 'via' in value:
            raise ConfigError(f'{where}: proxy_command and via cannot be combined')
        if 'port' in value and (type(value['port']) is not int or not 1 <= value['port'] <= 65535):
            raise ConfigError(f'{where}: port must be an integer from 1 to 65535')
        if alias:
            self.notes.append(f'{where}: SSH config alias and jump conflicts require execution-time validation')
        result = self.connection(value['via'], where + '.via', active, True) if 'via' in value else []
        active.remove(id(value))
        return result

    def check_cycles(self):
        done, active = set(), []
        def visit(host):
            if host in active:
                start = active.index(host)
                chain = active[start:] + [host]
                sources = ', '.join(f'{h}: {self.sources[h]}' for h in dict.fromkeys(chain))
                raise ConfigError('via cycle: ' + ' -> '.join(chain) + f' ({sources})')
            if host in done:
                return
            active.append(host)
            for target in self.edges[host]:
                visit(target)
            active.pop()
            done.add(host)
        for host in self.hosts:
            visit(host)

    def child_dirs(self, parent):
        """Inspect boundaries before descending; do not follow directory symlinks."""
        for child in sorted(parent.iterdir()):
            checked = self.inside(child)
            if child.is_dir():
                yield child, checked

    def descendants(self, parent, recursive):
        for child, checked in self.child_dirs(parent):
            yield checked
            if recursive and not child.is_symlink():
                yield from self.descendants(checked, True)

    def glob_dirs(self, pattern, source):
        string(pattern, f'{source}: glob')
        if '://' in pattern:
            raise ConfigError(f'{source}: remote glob is not supported')
        path = Path(pattern)
        parts = path.parts
        first = next((i for i, part in enumerate(parts) if any(c in part for c in '*?[')), len(parts))
        if first == len(parts):
            candidate = self.path(pattern, source)
            return [candidate] if candidate.is_dir() else []
        if '..' in parts[first:]:
            raise ConfigError(f'{source}: glob cannot contain .. after a wildcard')
        prefix = Path(*parts[:first]) if first else Path('.')
        start = self.path(str(prefix), source)
        if not start.is_dir():
            raise ConfigError(f'{source}: glob search directory does not exist')
        def expand(parent, remaining, ancestry):
            if not remaining:
                yield parent
                return
            part, rest = remaining[0], remaining[1:]
            if part == '**':
                yield from expand(parent, rest, ancestry)
                for child, checked in self.child_dirs(parent):
                    if not child.is_symlink() and checked not in ancestry:
                        yield from expand(checked, remaining, ancestry | {checked})
            else:
                for child, checked in self.child_dirs(parent):
                    if fnmatch.fnmatchcase(child.name, part):
                        yield from expand(checked, rest, ancestry | {checked})
        return list(expand(start, parts[first:], {start}))

    def recipe_selector(self, selector, where):
        if isinstance(selector, str):
            selector = {'recipe': selector}
        selector = mapping(selector, where, ('recipe', 'directory', 'glob', 'recursive', 'vars'))
        kinds = set(selector) & {'recipe', 'directory', 'glob'}
        if len(kinds) != 1:
            raise ConfigError(f'{where}: specify exactly one of recipe, directory, glob')
        kind = next(iter(kinds))
        string(selector[kind], where)
        if 'recursive' in selector and (kind != 'directory' or type(selector['recursive']) is not bool):
            raise ConfigError(f'{where}: recursive is a boolean for directory only')
        variables = mapping(selector.get('vars', {}), where + '.vars')
        plain_values(variables, where + '.vars')
        return selector, kind

    def recipe_candidates(self, selector, kind, info):
        scope, pattern, source = info['scope'], info['pattern'], info['origin']
        if kind == 'glob':
            return scope.glob_dirs(pattern, source)
        directory = scope.path(pattern, source)
        if not directory.is_dir():
            raise ConfigError('recipe/directory does not exist')
        return [directory] if kind == 'recipe' else list(scope.descendants(directory, selector.get('recursive', False)))

    def validate_recipe_settings(self, values, source):
        where = str(source) + ": recipes"
        for reference, options in values.items():
            info = self.recipe_location(reference, source, check_exists=False)
            scope = Validator(info['root'])
            directory = scope.path(info['pattern'], info['origin'])
            metadata = mapping(read_yaml(scope.inside(directory / 'recipe.yaml')), 'recipe.yaml')
            from recipe_inputs import validate_value
            from opsfeast.recipe_execution import normalize as execution_policy
            execution = execution_policy(options.get('execution'), partial=True)
            if (execution['via'] != 'login' or execution['user'] is not None) and metadata.get('runner', {}).get('contract') != 'python-recipe':
                raise ConfigError('configured su/sudo execution requires a python-recipe entrypoint')
            definitions = metadata.get('inputs', {}).get('variables', {})
            for name, value in options.get('vars', {}).items():
                if name not in definitions:
                    raise ConfigError(f'{where}: recipe vars contain undeclared inputs')
                validate_value(name, definitions[name], value)


    def recipes(self, host, config):
        source = self.sources[host]
        where = f'{source}: {host}.recipes'
        selectors = config.get('recipes', {})
        if isinstance(selectors, dict):
            selectors = [ref for ref, opts in self.effective_recipes.get(host, {}).items() if opts.get('enabled', False)]
        if not isinstance(selectors, list):
            raise ConfigError(f'{where}: expected a reference mapping or selection list')
        self.validate_recipe_settings(self.effective_recipes.get(host, {}), source)

        selected, ids, entries, skipped = [], {}, [], []
        host_enabled = config.get('enabled', True)
        for selector in selectors:
            selector, kind = self.recipe_selector(selector, where)
            info = self.recipe_location(selector[kind], source, check_exists=host_enabled)
            if not host_enabled or not info['enabled']:
                skipped.append({'reference': selector[kind], 'source': info['name'], 'status': 'skipped',
                                'reason_code': 'host_disabled' if not host_enabled else 'source_disabled'})
                continue
            scope = info['scope']
            candidates = self.recipe_candidates(selector, kind, info)
            matches = []
            for directory in candidates:
                descriptor = scope.inside(directory / 'recipe.yaml')
                if not descriptor.is_file():
                    if kind == 'recipe':
                        raise ConfigError(f'{where}: recipe.yaml missing: {directory}')
                    continue
                matches.append(directory)
            if not matches:
                raise ConfigError(f'{where}: selector matched no recipes')
            for directory in sorted(set(matches), key=lambda p: p.relative_to(scope.root).as_posix()):
                if directory in selected:
                    continue
                data = mapping(read_yaml(scope.inside(directory / 'recipe.yaml')), str(directory / 'recipe.yaml'))
                if 'id' in data:
                    recipe_id = string(data['id'], str(directory / 'recipe.yaml') + ': id')
                    qualified = (info['name'], recipe_id)
                    ids[qualified] = directory
                selected.append(directory)
                entries.append(dict(info, directory=directory, host_vars=selector.get('vars', {})))
        self.selected[host], self.recipe_entries[host], self.recipe_skips[host] = selected, entries, skipped

    def matching_recipe_vars(self, host, directory, selected_info):
        # CLI selects one concrete directory. Do not validate/expand unrelated
        # host selections; the first matching selector supplies its vars.
        selectors = self.hosts[host].get('recipes', [])
        effective = self.recipe_options(host, selected_info['reference']).get('vars', {})
        if not isinstance(selectors, list):
            return copy.deepcopy(effective)
        for raw in selectors:
            candidate = {'recipe': raw} if isinstance(raw, str) else raw
            if not isinstance(candidate, dict):
                continue
            kinds = set(candidate) & {'recipe', 'directory', 'glob'}
            if len(kinds) != 1:
                continue
            kind = next(iter(kinds))
            text = candidate[kind]
            if not isinstance(text, str):
                continue
            try:
                info = self.recipe_location(text, self.sources[host], check_exists=False)
                if info['name'] != selected_info['name'] or not info['enabled']:
                    continue
                scope = info['scope'] or Validator(info['root'])
                if kind == 'glob':
                    matches = directory in scope.glob_dirs(info['pattern'], info['origin'])
                else:
                    base = scope.path(info['pattern'], info['origin'])
                    matches = (directory == base if kind == 'recipe' else
                               directory != base and (directory.is_relative_to(base) if candidate.get('recursive') is True
                                                      else directory.parent == base))
            except (ConfigError, OSError):
                continue
            if matches:
                selector, _ = self.recipe_selector(candidate, f'{self.sources[host]}: {host}.recipes')
                return __import__('recipe_settings').merge(effective, selector.get('vars', {}))
        return copy.deepcopy(effective)

    def recipe_options(self, host, reference):
        from recipe_settings import reference as canonical
        try:
            key = canonical(reference)
        except ConfigError:
            return {}
        return copy.deepcopy(self.effective_recipes.get(host, {}).get(key, {}))

    def check_connections(self):
        from .host_secrets import is_reference
        identity_keys = set()
        for host, config in self.hosts.items():
            for name in ('label', 'description'):
                if name in config and (not isinstance(config[name], str) or '\x00' in config[name]):
                    raise ConfigError(f'host {host}: {name} must be a string')
            if 'identity_key' in config:
                key = string(config['identity_key'], f'host {host}: identity_key')
                if key != key.strip() or any(ord(char) < 32 for char in key):
                    raise ConfigError(f'host {host}: identity_key must not contain edge whitespace or control characters')
                if key in identity_keys:
                    raise ConfigError('duplicate identity_key within the resolved host configuration')
                identity_keys.add(key)
            where = f'{self.sources[host]}: {host}'
            if type(config.get('enabled', True)) is not bool:
                raise ConfigError(f'{where}.enabled: expected a boolean')
            self.edges[host] = self.connection(config.get('connection'), where + '.connection')
            group_names(config.get('group', []), where + '.group')
            if 'users' in config:
                users = mapping(config['users'], where + '.users')
                for user, account in users.items():
                    string(user, where + '.users: account name')
                    account_where = where + '.users.' + user
                    account = mapping(account, account_where, ('password', 'vars', 'sudo', 'sudo-password', 'icon'))
                    if 'password' in account and not isinstance(account['password'], str) and not is_reference(account['password']):
                        raise ConfigError(f'{account_where}.password: expected a string or secret reference')
                    if 'sudo' in account and type(account['sudo']) is not bool:
                        raise ConfigError(f'{account_where}.sudo: expected a boolean; use false to disable or true to enable')
                    if 'sudo-password' in account and account['sudo-password'] is not None and not isinstance(account['sudo-password'], str) and not is_reference(account['sudo-password']):
                        raise ConfigError(f'{account_where}.sudo-password: expected string or null or secret reference')
                    if 'vars' in account:
                        mapping(account['vars'], account_where + '.vars')
                        plain_values(account['vars'], account_where + '.vars')
            if 'vars' in config:
                mapping(config['vars'], where + '.vars')
                plain_values(config['vars'], where + '.vars')
        self.check_cycles()
        return self

    def check(self):
        self.load(self.root / 'hosts.yaml')
        self.check_connections()
        self.validate_recipe_settings(self.default_recipes, self.root / 'hosts.yaml')
        for group, definition in self._group_definitions.items():
            self.validate_recipe_settings(definition.get('recipes', {}), self.group_sources[group])
        for host, config in self.hosts.items():
            self.recipes(host, config)
        return self


TEMPLATE = '''# First host: read docs/first-host.md for minimal examples and test commands.
# host-01 / host.example below is synthetic and NOT ready to connect.
# Replace the example host ID and hostname before use.
# Optional entry-file display defaults (exactly one Unicode Symbol each):
# default:
#   icon:
#     user: 👤
#     host: 🍎
#   groups:
#     web-server:
#       icon: {user: 👨, host: 🖥}
#     backup-server:
#       icon: {host: 🗂}
#   users:
#     operator: {icon: 👨, email: operator@example.org}
#     maintainer: {icon: 👩}
# Bare recipe names select this checkout; :names select this profile's recipes/.
# Optional recipe_sources at this entrypoint registers external local roots.
# recipe_sources:
#   bundle: {enabled: true}  # Optional controls for checkout recipes; no path.
#   profile: {enabled: true}  # Optional controls for :profile recipes; no path.
#   community:
#     path: ~/Download/recipes
#     enabled: true
#     vars: {command_timeout_seconds: 15}
# Optional group catalog and bulk host definitions:
# groups:
#   backup:
#     label: BACKUP-SERVERS  # Defaults to backup.
#     description: Backup servers  # Defaults to an empty string.
#     icon: {host: 🗂, user: 👩}
#     hosts: {}  # Same host definitions as hosts below; backup becomes first group.
default:
  recipes:
    system/inventory/overview:
      enabled: true

hosts:
  # Each host ID requires connection; icon resolves through defaults (built-in 🍎).
  # enabled, group, users, vars, recipes, identity_key, label and description are optional.
  # Available fields, for example:
  # host-01:
  #   connection:
  #     hostname: host.example  # Required hostname or IP address.
  #     port: 22  # Optional SSH port (1-65535).
  #     user: operator  # Optional SSH login user.
  #     # Password login: set users.operator.password below, not connection.password.
  #     identity_file: /path/to/id_rsa  # RSA key on the parent Session's host; omit for password login.
  #     allow_agent: false  # Set true to use the local Python process's SSH agent.
  #     look_for_keys: false  # Set true to discover local default private-key files.
  #     # For a target reached via a jump host, the key file is on that jump host.
  #     # Paths are passed literally to parent_key_filename; prefer absolute paths.
  #     # For key login, users.operator.password may be omitted.
  #     # Optional proxy command, instead of via; use literal destination values:
  #     # proxy_command: "ssh -W host.example:22 jump-user@jump.example"
  #     # Alternatively, replace hostname/port/user/identity_file with:
  #     # ssh_config_alias: my-host  # Host alias from SSH config.
  #     via:  # Optional jump host; choose a reference or inline connection.
  #       host: jump-host-id  # Reference another host ID in this configuration.
  #     # Or use an inline connection under via (which may have its own via):
  #     # via:
  #     #   hostname: jump.example
  #     #   port: 22
  #     #   user: operator
  #   enabled: true  # False excludes bulk execution and use as a jump host; --host overrides only the target.
  #   group: web  # Optional; a string for one group or [web, production] for multiple.
  #   users:  # Optional account names, credentials and account-specific vars.
  #     operator:  # SSH login account selected by connection.user.
  #       password: example-login-password  # Optional string; omit for key auth.
  #       vars:
  #         workspace: /home/operator
  #     appuser:  # An account you may explicitly select for su.
  #       password: example-su-password
  #       vars:
  #         app_root: /srv/app
  #   vars:  # Optional host variables passed to recipes.
  #     sudo:
  #       user: root
  #       password: example-password
  #   recipes:  # Exact references; host > first group > later groups > default.
  #     system/inventory/overview:
  #       enabled: true
  #       vars: {command_timeout_seconds: 15}
  #     community:system/network/check/port:
  #       enabled: false
  # Bare references and bundle: select the bundled recipes/ tree.
  # Use :classified/path for this profile's recipes/ tree.
  # Recipes default to disabled unless explicitly enabled through inheritance.
  # See docs/hosts-yaml.md in the OpsFeast repository for details.
  localhost:
    connection:
      local: true  # Execute locally without SSH; no hostname is required.
    users: {}
    vars: {}
    recipes: {}
  host-01:
    connection:
      hostname: host.example
    users: {}
    vars: {}
    recipes: {}
# Optional split files, relative to this YAML:
# include:
#   - hosts/production.yaml
'''


def initialize(root, *, quiet=False, profile=None, namespace=None):
    from retention_store import choose_namespace, enable_configuration, locked, rebuild_unlocked, reject_old_layout
    reject_old_layout(root)
    namespace = choose_namespace(root, namespace, profile)
    root.mkdir(parents=True, exist_ok=True)
    root = root.resolve(strict=True)
    # Preflight existing entries before writing anything inside the root.
    definition = definition_path(root)
    for name in ('hosts', 'observations', 'records', 'runs', 'retention', 'vault', 'hosts.yaml', INSTANCE_DEFINITION, LEGACY_INSTANCE_DEFINITION):
        item = root / name
        if item.is_symlink():
            raise ConfigError(f'init refuses scaffold symlink: {item}')
        if item.exists() and (not item.is_file() if name in ('hosts.yaml', INSTANCE_DEFINITION, LEGACY_INSTANCE_DEFINITION) else not item.is_dir()):
            raise ConfigError(f'wrong scaffold entry type: {item}')
    if definition.exists():
        instance_definition(root)
    for name in ('hosts', 'observations', 'records', 'runs'):
        (root / name).mkdir(exist_ok=True)
    path = root / 'hosts.yaml'
    if not path.exists():
        with path.open('x', encoding='utf-8') as handle:
            handle.write(TEMPLATE)
        if not quiet:
            print(f'Created {path}')
    else:
        if not quiet:
            print(f'Preserved {path}')
    if not definition.exists():
        with definition.open('x', encoding='utf-8') as handle:
            yaml.safe_dump(INSTANCE_SCHEMA, handle, sort_keys=False)
    with locked(root):
        runtime = Validator(root)
        runtime.load(root / 'hosts.yaml')
        enable_configuration(root, namespace)
        rebuild_unlocked(root)
    from retention_consumers import bootstrap
    content = bootstrap(root)
    if content['status'] == 'failed':
        raise ConfigError('profile initialized but vault content update failed; run vault rebuild --root ' + str(root))
    return root


def load_session_class():
    from host_runtime import runtime_class
    return runtime_class()


def connection_plan(config, host, session_class, contexts=None):
    """Resolve every hop before connecting; credentials belong to each hop's host."""
    def expand(connection, owner, source, host_id):
        if host_id in config.hosts and not config.hosts[host_id].get('enabled', True):
            raise ConfigError(f'host is disabled and cannot participate in a connection: {host_id}')
        if 'host' in connection:
            target = connection['host']
            return expand(config.hosts[target]['connection'], config.hosts[target], config.sources[target], target)
        if connection.get('local') is True:
            return []
        hops = expand(connection['via'], {}, source, f'{host_id}.via') if 'via' in connection else []
        options = {}
        if 'identity_file' in connection:
            options['parent_key_filename'] = connection['identity_file']
        if 'proxy_command' in connection:
            options['proxy_command'] = connection['proxy_command']
        alias = 'ssh_config_alias' in connection
        settings = session_class.resolve_connection(
            connection['ssh_config_alias' if alias else 'hostname'],
            username=connection.get('user'), port=connection.get('port'),
            ssh_config=None if alias else False, **options,
        )
        # Each hop opts into ambient credentials independently. Apply after SSH
        # config resolution so it cannot override the management configuration.
        for field in ('allow_agent', 'look_for_keys'):
            settings[field] = connection.get(field, False)
        if hops and settings.get('proxy_command'):
            raise ConfigError('SSH config proxy or proxy_command conflicts with YAML via')
        if 'proxy_environment' in connection:
            if not settings.get('proxy_command'):
                raise ConfigError('proxy_environment requires a resolved proxy command')
            settings['proxy_environment'] = dict(connection['proxy_environment'])
        if settings.get('username') is None:
            settings['username'] = getpass.getuser()
        account = owner.get('users', {}).get(settings['username'], {})
        if 'password' in account:
            from .host_secrets import resolve
            settings['password'] = resolve(config, host_id, settings['username'], 'password', account['password'])
        if ('password' not in settings
                and not any(settings.get(field) for field in
                            ('pkey', 'parent_key_filename', 'key_filename', 'allow_agent', 'look_for_keys'))):
            raise _MissingAuthenticationSource(
                f'{host_id}.connection: no SSH authentication source configured; '
                'provide a login password or identity_file (SSH config IdentityFile '
                'for an alias), or enable allow_agent/look_for_keys')
        hops.append(settings)
        if contexts is not None:
            contexts.append({'host': host_id, 'hostname': settings['hostname'],
                             'user': settings['username'], 'port': settings['port']})
        return hops

    return expand(config.hosts[host]['connection'], config.hosts[host], config.sources[host], host)


def connection_error(exc):
    """Expose actionable categories without echoing third-party exception text."""
    error = {'type': type(exc).__name__}
    if isinstance(exc, RuntimeEnvironmentError):
        error.update(reason=exc.report['reason'], message=exc.report['summary'],
                     hint=exc.report['hint'], environment=exc.report)
        return error
    message = str(exc).lower()
    if isinstance(exc, _MissingAuthenticationSource):
        error['reason'] = 'missing_authentication_source'
        error['hint'] = ('Configure a login password or identity_file (SSH config '
                         'IdentityFile for an alias), or explicitly enable '
                         'connection.allow_agent/connection.look_for_keys for each SSH hop.')
    elif error['type'] == 'BadHostKeyException':
        error['reason'] = 'host_key_mismatch'
    elif error['type'] == 'AuthenticationException':
        error['reason'] = 'authentication_failed'
    elif isinstance(exc, TimeoutError):
        error['reason'] = 'timeout'
    elif error['type'] == 'gaierror':
        error['reason'] = 'name_resolution_failed'
    elif isinstance(exc, ConnectionRefusedError):
        error['reason'] = 'connection_refused'
    elif error['type'] == 'SSHException':
        if 'not found in known_hosts' in message:
            error['reason'] = 'unknown_host_key'
        elif 'error reading ssh protocol banner' in message:
            error['reason'] = 'ssh_banner_unavailable'
    return error


def diagnostic_traceback(exc):
    # Omit source lines, locals and exception text, which may contain credentials.
    print(f'Traceback (frames only): {type(exc).__name__}', file=sys.stderr)
    for frame, lineno in traceback.walk_tb(exc.__traceback__):
        print(f'  {frame.f_code.co_filename}:{lineno} in {frame.f_code.co_name}', file=sys.stderr)


def test_connection(root, host, timeout, verbose=False, debug=False, show_traceback=False, init_host=False, json_output=False, *, _report_only=False):
    from console_output import DisplayIcons, prepare, print_report, cell
    prepare(json_output)
    config = Validator(root)
    config.load(config.root / 'hosts.yaml')
    if host not in config.hosts:
        raise ConfigError(f'unknown host ID: {host}')
    config.check_connections()
    report = {'host': host, 'connected': False, 'hops': [], 'commands': [], 'success': False}
    local = None
    current_hop = None
    stage = 'connection settings'
    def progress(message):
        from terminal_events import emit
        emit('stage', host=host, stage=message)
        if verbose or debug:
            print(cell(message), file=sys.stderr, flush=True)

    def trace(exc):
        if show_traceback:
            diagnostic_traceback(exc)

    try:
        if init_host:
            from host_runtime import runtime_class
            session_class = runtime_class()
        else:
            session_class = load_session_class()
        contexts = []
        plan = connection_plan(config, host, session_class, contexts)
        local = session_class()
        session = local
        stage = 'connection'
        parent = 'localhost'
        for index, (settings, context) in enumerate(zip(plan, contexts), 1):
            current_hop = dict(context, hop=index, parent=parent, connected=False)
            if settings.get('parent_key_filename'):
                current_hop['key_source'] = parent
            report['hops'].append(current_hop)
            progress(f'[{index}/{len(plan)}] {parent} -> {context["host"]}: connecting')
            if debug:
                details = dict(current_hop, timeout=timeout,
                               proxy_command=bool(settings.get('proxy_command')),
                               password_supplied='password' in settings,
                               identity_file=bool(settings.get('parent_key_filename')),
                               local_key_filename=bool(settings.get('key_filename')),
                               allow_agent=settings.get('allow_agent', False),
                               look_for_keys=settings.get('look_for_keys', False))
                print('DEBUG ' + json.dumps(details, ensure_ascii=False), file=sys.stderr)
            options = dict(settings)
            hostname = options.pop('hostname')
            from process_environment import proxy_options
            with proxy_options(options, current_hop) as prepared:
                if debug and 'proxy_environment' in current_hop:
                    print('DEBUG ' + json.dumps({'proxy_environment': current_hop['proxy_environment']},
                                               ensure_ascii=False), file=sys.stderr)
                session = session.connect(
                    hostname, ssh_config=False, timeout=timeout,
                    banner_timeout=timeout, auth_timeout=timeout, **prepared,
                )
            current_hop['connected'] = True
            progress(f'[{index}/{len(plan)}] {context["host"]}: connected')
            parent = context['host']
        report['connected'] = True
        for command in ('hostname', 'date'):
            stage = command
            progress(f'{host}: executing {command}')
            try:
                stdout, stderr, exitcode = session.exec_command(
                    [command], check=False, command_timeout=timeout,
                )
                report['commands'].append({'command': command, 'stdout': stdout, 'stderr': stderr, 'exitcode': exitcode})
            except Exception as exc:
                # Third-party errors may contain proxy commands or credentials.
                report['commands'].append({'command': command, 'error': type(exc).__name__})
                trace(exc)
        report['success'] = all(item.get('exitcode') == 0 for item in report['commands'])
    except Exception as exc:
        report['error'] = {'stage': stage, **connection_error(exc)}
        if isinstance(exc, RuntimeEnvironmentError):
            from host_runtime import diagnostic_error
            diagnostic_error(exc)
            report['reason_code'] = exc.report['reason']
        if current_hop is not None:
            report['error']['hop'] = dict(current_hop)
            if not current_hop['connected']:
                hint = f'Check SSH reachability and authentication for {current_hop["host"]} via {current_hop["parent"]}.'
                if 'key_source' in current_hop:
                    hint += f' identity_file must be readable by the SSH login account on {current_hop["key_source"]} (RSA; path passed literally).'
                report['error']['hint'] = hint
        progress(f'{host}: failed at {stage} ({type(exc).__name__})')
        trace(exc)
    finally:
        if local is not None:
            try:
                local.close(strict=True)
            except Exception as exc:
                report['success'] = False
                report['cleanup_error'] = type(exc).__name__
                trace(exc)
    if init_host:
        if report['connected']:
            from host_runtime import initialize_host
            report['host_init'] = initialize_host(config, host, timeout, session_class, refresh=True)
            report['success'] = report['success'] and report['host_init']['status'] == 'success'
        else:
            report['host_init'] = {'status': 'skipped', 'reason_code': 'connection_failed'}
    if _report_only:
        return report
    print_report(report, json_output=json_output, kind='diagnostic', test='connection', indent=4,
                 icons=DisplayIcons(config), user=config.hosts[host]['connection'].get('user'))
    return 0 if report['success'] else 1


def _test_connections(args):
    """CLI selection/controller; each target uses its own connection lifecycle."""
    from recipe_runner import select_hosts
    from console_output import DisplayIcons, diagnostic, human_output, table, host_label, cell
    selectors = [('host', args.host)] if args.host else []
    selectors.extend(('group', name) for name in args.group)
    if bool(selectors) == bool(args.all_hosts):
        raise ConfigError('choose a host/--group or --all')
    excluded = []
    hosts = select_hosts(args.root, selectors, args.all_hosts, excluded=excluded)
    config = Validator(args.root)
    config.load(config.root / 'hosts.yaml')
    icons = DisplayIcons(config)
    tty = bool(sys.stdout.isatty())
    verbose = args.verbose or args.debug or (tty and not args.quiet)
    batch = bool(args.group or args.all_hosts)
    reports = []
    for index, host in enumerate(hosts, 1):
        if not config.hosts[host].get('enabled', True):
            report = {'host': host, 'status': 'skipped', 'reason_code': 'host_disabled',
                      'success': False}
        else:
            if verbose:
                print(f'[{index}/{len(hosts)}] {cell(host_label(host, icons))}: checking', file=sys.stderr, flush=True)
            report = test_connection(args.root, host, args.timeout, verbose, args.debug,
                                     args.traceback, args.host_init, args.json, _report_only=True)
        reports.append(report)
        if verbose:
            state = report.get('status') or ('PASS' if report['success'] else 'FAIL')
            print(f'[{index}/{len(hosts)}] {cell(host_label(host, icons))}: {state}', file=sys.stderr, flush=True)
        if human_output(args.json):
            print(diagnostic(report, 'connection', icons, config.hosts[host]['connection'].get('user')), flush=True)
    success = all(report['success'] for report in reports)
    report = {'report_version': '0.1.0', 'status': 'success' if success else 'failed',
              'hosts': reports, 'excluded_hosts': excluded,
              'counts': {'total': len(reports), 'passed': sum(item['success'] for item in reports),
                         'failed': sum(not item['success'] and item.get('status') != 'skipped' for item in reports),
                         'skipped': sum(item.get('status') == 'skipped' for item in reports)}}
    if human_output(args.json):
        if excluded:
            print(table(['excluded host', 'reason'], [[host_label(item['host'], icons), item['reason_code']] for item in excluded]))
        if batch:
            print(table(['total', 'passed', 'failed', 'skipped'], [list(report['counts'].values())]))
    else:
        print(json.dumps(report if batch else reports[0], indent=4, ensure_ascii=False))
    return 0 if success else 1


def positive_timeout(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError('timeout must be a positive finite number')
    return seconds


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(flag in argv for flag in ('-h', '--help')):
        # Help belongs to the requested command, even when the UI flag comes first.
        argv = [argument for argument in argv if argument != '--tui']
    if not argv:
        from landing_ui import launch as launch_home
        return launch_home()
    if argv == ['recipes']:
        from recipe_workbench import launch as launch_workbench
        return launch_workbench()
    if '--tui' in argv:
        from terminal_ui import launch
        return launch(REPOSITORY_ROOT / 'tools' / 'opsfeast.py', argv)
    if argv[:1] == ['recipes']:
        from recipe_cli import main as recipe_main
        return recipe_main(argv[1:])
    if argv[:1] == ['observation']:
        from observation_cli import main as observation_main
        return observation_main(argv[1:])
    if argv[:1] == ['profiling']:
        from profiling_cli import main as profiling_main
        return profiling_main(argv[1:])
    if argv[:1] == ['inventory']:
        from inventory_cli import main as inventory_main
        return inventory_main(argv[1:])
    if argv[:1] == ['hosts']:
        from hosts_cli import main as hosts_main
        return hosts_main(argv[1:])
    if argv[:1] == ['host-notes']:
        from .host_notes import main as notes_main
        return notes_main(argv[1:])
    if argv[:1] == ['retention']:
        from retention_store import main as retention_main
        return retention_main(argv[1:])
    if argv[:1] == ['consumers']:
        from retention_consumers import main as consumer_main
        return consumer_main(argv[1:])
    if argv[:1] == ['transfer']:
        from transfer_cli import main as transfer_main
        return transfer_main(argv[1:])
    if argv[:1] == ['services']:
        from services_cli import main as services_main
        return services_main(argv[1:])
    if argv[:1] == ['vault']:
        from host_vault import main as vault_main
        return vault_main(argv[1:])
    from cli_help import COMMAND_GROUPS, TaskHelpFormatter
    parser = argparse.ArgumentParser(prog='opsfeast.py', formatter_class=TaskHelpFormatter, description=(
        'Manage Feast profiles and configuration, discover and execute reviewed recipes, '
        'and inspect retained data, consumer deliveries and Vault content. '
        'Run without arguments to open the optional interactive Home; '
        'use a subcommand with --help to read its purpose and effects.'))
    parser.epilog = (
        'After cloning and preparing dependencies, use init for a new Feast or attach for an existing one, '
        'then edit its hosts.yaml. Groups guide discovery; commands can be reused at any stage. '
        'Reports, consumers and Vault can use saved data without a new collection. '
        'Use COMMAND --help for details, or --tui on supported commands for an optional Textual display.')
    commands = parser.add_subparsers(dest='command', required=True, metavar='COMMAND', title='Commands by task')
    commands.help_groups = COMMAND_GROUPS
    commands.add_parser('observation', help='list saved batches or inspect a batch/latest with host status filters')
    commands.add_parser('inventory', help='query inventory properties, save refreshes and manage opt-in collection schedules')
    commands.add_parser('profiling', help='discover system profiling coverage and read retained host evidence without connecting')
    commands.add_parser('hosts', help='read configured hosts and last successfully saved reference IP addresses')
    commands.add_parser('host-notes', help='search and manage private host notes; JSON CLI, no host connections')
    commands.add_parser('recipes', help='catalog, execution, results, report artifacts, packages and reusable jobs')
    commands.add_parser('retention', help='query, export, replay and manage retained data; use retention --help')
    commands.add_parser('consumers', help='discover retention consumers, inspect deliveries and dispatch pending events')
    commands.add_parser('transfer', help='portable recipe/data packages, reviewed import and recoverable space-reclaiming archive')
    commands.add_parser('services', help='inspect notification/todo services, manage objects and dispatch adapters')
    commands.add_parser('vault', help='rebuild/inspect bundled vault content and group indexes; use vault --help')
    profiles_parser = commands.add_parser('profiles', help='list all registered profiles',
        description=('List registered Feast management directories and identify the selected default. '
                     'show returns the revision snapshot; set-description edits registration text using --expected-revision. '
                     'These operations run without connecting to hosts or changing the default selection.'))
    profiles_parser.add_argument('--json', action='store_true')
    profiles_parser.add_argument('action', nargs='?', choices=('show','set-description'))
    profiles_parser.add_argument('name', nargs='?')
    profiles_parser.add_argument('--description', help='Profile registration description; empty text clears it, maximum 1000 characters.')
    profiles_parser.add_argument('--expected-revision', help='Registry revision from the profile settings inspection; required for set-description.')
    instance_parser = commands.add_parser('instance', help='inspect or explicitly initialize/update installation identity',
        description=('Inspect or maintain the UUID, name and description of this OpsFeast installation. '
                     'inspect is read-only; init, set, renew and relocate write identity metadata. '
                     'renew assigns a new UUID, while relocate acknowledges the installation path without moving files.'))
    instance_parser.add_argument('action', choices=('inspect', 'init', 'set', 'renew', 'relocate'))
    instance_parser.add_argument('--installation', type=Path, default=REPOSITORY_ROOT)
    instance_parser.add_argument('--name')
    instance_parser.add_argument('--description')
    instance_parser.add_argument('--json', action='store_true')

    inspection = commands.add_parser('inspect-recipe', help='inspect recipe metadata, platform coverage and entrypoints without executing code',
        description=('Inspect one recipe directory or recursively discover the bundle. Show declared platform '
                     'coverage, entrypoint validity and retention definitions without executing recipe code '
                     'or connecting to hosts. Declarations are not evidence of successful execution.'),
        epilog='Example: opsfeast.py inspect-recipe system/inventory/overview --json')
    inspection.add_argument('recipe', nargs='?', help='checkout short path or explicit directory; omitted: discover checkout recipes')
    inspection.add_argument('--platform', action='append', default=[], help='requested os_name to compare with declared implemented platforms; repeat as needed')
    inspection_output = inspection.add_mutually_exclusive_group()
    inspection_output.add_argument('--json', action='store_true', help='emit complete descriptor and static inspection report as JSON')
    inspection_output.add_argument('--details', action='store_true', help='show the full human-readable report instead of a focused summary')
    use = commands.add_parser('use', help='select the default profile',
        description=('Select the registered Feast used by later commands that omit --profile/--root. '
                     'This changes the default in the profile registry; it does not move data or connect to hosts.'))
    use.add_argument('profile', nargs='?')
    attach = commands.add_parser('attach', help='validate and register an existing management directory without modifying it',
        description=('Validate an existing Feast management directory and register it as a profile. '
                     'This writes the installation profile registry and preserves the directory contents; '
                     'it does not initialize another copy or connect to hosts.'))
    attach.add_argument('root', type=Path)
    attach.add_argument('--profile', help='registration name (default: directory name)')
    detach = commands.add_parser('detach', help='remove a profile registration and preserve its directory; main is protected',
        description=('Remove a profile from the registry for this installation while preserving all files in its management '
                     'directory. main is protected; detaching the default switches to a valid registered main profile.'))
    detach.add_argument('profile', help='exact registered profile name; main cannot be detached')
    for command in ('init', 'check', 'dump', 'test-connection'):
        summary, description = {
            'init': ('initialize or reuse a Feast management directory',
                     'Create or reuse a Feast management directory, establish its namespace/data storage and '
                     'bundled Vault landing content, and register the profile while preserving existing settings. '
                     'This performs local setup without connecting to hosts or executing user recipes/consumers.'),
            'check': ('validate local configuration and recipe selections',
                      'Validate hosts.yaml, includes, connection definitions and configured recipe selections. '
                      'Print configuration errors without testing connectivity or executing recipes.'),
            'dump': ('print a selected value from resolved configuration',
                     'Read the resolved Feast configuration and print the selected dot-separated setting. '
                     'Values are not masked and can include credentials. This does not connect or execute recipes.'),
            'test-connection': ('test configured login and simple remote commands',
                                'Connect through each selected host connection plan and run hostname/date to test '
                                'the session. Print login/command evidence; --host-init also refreshes saved platform '
                                'facts. This makes real connections but does not run an operational recipe.'),
        }[command]
        command_parser = commands.add_parser(command, help=summary, description=description)
        if command in ('init', 'check', 'test-connection'):
            command_parser.add_argument('--json', action='store_true')
        if command == 'init':
            command_parser.add_argument('--namespace', help='vault namespace; defaults to the saved value or profile name on first initialization')
        if command == 'dump':
            command_parser.add_argument('setting', help='dot-separated setting path, such as hosts.host-01')
        if command == 'test-connection':
            command_parser.add_argument('host', nargs='?', help='host ID from hosts.yaml')
            command_parser.add_argument('--all', dest='all_hosts', action='store_true')
            command_parser.add_argument('--group', nargs='+', action='extend', default=[])
            command_parser.add_argument('--root', dest='root_override', type=Path, help='management directory; recommended for batch selection')
            command_parser.add_argument('--host-init', action='store_true', help='also refresh saved platform facts after connecting')
            command_parser.add_argument('--timeout', type=positive_timeout, default=30, help='per-stage connection and command timeout in seconds (default: 30)')
            output = command_parser.add_mutually_exclusive_group()
            output.add_argument('-v', '--verbose', action='store_true', help='show hop and command progress on stderr (default on a terminal)')
            output.add_argument('-q', '--quiet', action='store_true', help='suppress automatic terminal progress')
            command_parser.add_argument('--debug', action='store_true', help='show safe effective connection details on stderr; implies verbose')
            command_parser.add_argument('--traceback', action='store_true', help='show exception stack frames on stderr, without source, locals or exception text')
        command_parser.add_argument('root', type=str if command == 'init' else Path, nargs='?', help='init: name or path (default: feasts/main; existing named profiles are reused); other commands: optional management directory')
        command_parser.add_argument('--profile', help='init: registration name; other commands: profile for this invocation')
    for command in ('host-init', 'test-su', 'test-sudo', 'test-host'):
        summary, description = {
            'host-init': ('refresh and save platform facts for one host',
                          'Connect to one configured host, collect its platform facts and refresh their local cache. '
                          'This explicitly refreshes facts even when cached values exist; no operational recipe runs.'),
            'test-su': ('test independent or ordered su account transitions',
                        'Connect to one host and test su to declared accounts, independently or through explicit '
                        '--chain sequences. Print transition/identity and cleanup evidence without running a recipe.'),
            'test-sudo': ('test sudo capabilities of selected account actors',
                          'Connect to one host and test sudo as the connection account or selected declared '
                          'actors toward --run-as. Other actors require su first. Print access/cleanup evidence '
                          'without collecting inventory or running a recipe.'),
            'test-host': ('diagnose login, platform facts and declared account access',
                          'Connect to one host, reuse valid platform facts or save missing facts, then test the '
                          'enabled sudo for the login account and independent su to other declared users. '
                          'Print failed/skipped/cleanup evidence; no operational recipe runs.'),
        }[command]
        diagnostic = commands.add_parser(command, help=summary, description=description)
        diagnostic.add_argument('--json', action='store_true')
        diagnostic.add_argument('host', help='host ID from hosts.yaml')
        if command in ('test-su', 'test-sudo'):
            diagnostic.add_argument('usernames', nargs='*', help='independent account tests')
        if command == 'test-su':
            diagnostic.add_argument('--chain', nargs='+', action='append', help='one ordered su chain; repeat for independent chains')
        if command == 'test-sudo':
            diagnostic.add_argument('--run-as', default='root', help='sudo target account (default: root)')
        diagnostic.add_argument('--root', type=Path, help='management directory (default: selected profile)')
        diagnostic.add_argument('--profile', help='profile for this invocation')
        diagnostic.add_argument('--timeout', type=positive_timeout, default=30)
        diagnostic.add_argument('-v', '--verbose', action='store_true', help='show diagnostic progress on stderr')
        diagnostic.add_argument('--debug', action='store_true', help='show safe connection and credential-source details on stderr; implies verbose')
        diagnostic.add_argument('--traceback', action='store_true', help='show exception frames without source, locals or exception text')
    access = commands.add_parser('check-access', help='test login and configured users via su/sudo without inventory',
        description=('Connect to selected hosts and test the login account plus declared user access through '
                     'independent su and enabled sudo attempts. Print per-account identity, failure and skipped '
                     'evidence without collecting inventory or running operational recipes.'),
        epilog='Example: opsfeast.py check-access --all --profile main --json')
    access.add_argument('--root', type=Path)
    access.add_argument('--profile')
    access.add_argument('--host', nargs='+', action='extend', default=[])
    access.add_argument('--group', nargs='+', action='extend', default=[])
    access.add_argument('--all', dest='all_hosts', action='store_true')
    access.add_argument('--exclude', nargs='+')
    access.add_argument('--threads', type=int, default=1)
    access.add_argument('--timeout', type=positive_timeout, default=30)
    access.add_argument('--json', action='store_true', help='output the full access report as JSON')
    access.add_argument('-q', '--quiet', action='store_true', help='suppress access progress on stderr')
    args = parser.parse_args(argv)
    from console_output import DisplayIcons, human_output, prepare, print_report, table
    try:
        table_commands = {'instance', 'profiles', 'check', 'init', 'test-connection', 'host-init',
                          'test-host', 'test-su', 'test-sudo'}
        if (args.command in table_commands or args.command == 'use' and args.profile is None or
                args.command == 'inspect-recipe' and not args.details):
            prepare(getattr(args, 'json', False))
        if args.command == 'instance':
            from .core import Instance
            instance = Instance.open(args.installation)
            if args.action in ('inspect', 'renew', 'relocate') and (args.name is not None or args.description is not None):
                raise ConfigError('name/description apply only to init or set')
            if args.action == 'inspect':
                result = instance.inspect()
            elif args.action == 'init':
                result = instance.initialize(name=args.name, description=args.description)
            elif args.action == 'set':
                result = instance.update_metadata(name=args.name, description=args.description)
            elif args.action == 'renew':
                result = instance.renew_identity()
            else:
                result = instance.relocate_identity()
            print_report(result, json_output=args.json)
            return 1 if result.get('status') == 'partial' else 0
        if args.command == 'check-access':
            from recipe_runner import select_hosts
            from access_check import check_many, format_summary, progress_printer, table_formatter, host_icons
            root = resolve_root(args.root, args.profile)
            targets = [('host', h) for h in args.host] + [('group', g) for g in args.group]
            if args.threads <= 0:
                raise ConfigError('--threads must be positive')
            if not targets and not args.all_hosts or targets and args.all_hosts or args.exclude and not args.all_hosts:
                raise ConfigError('choose --host/--group or --all; --exclude requires --all')
            excluded = []
            hosts = select_hosts(root, targets, args.all_hosts, args.exclude, excluded)
            icons = host_icons(root, hosts + [item['host'] for item in excluded])
            if not args.json:
                table_formatter()
            report = check_many(root, hosts, args.timeout, args.threads,
                                progress=None if args.quiet else progress_printer(len(hosts), icons), include_users=True)
            report['excluded_hosts'] = excluded
            print(json.dumps(report, indent=2) if args.json else format_summary(report, icons))
            return 0 if report['status'] == 'success' else 1
        if args.command == 'inspect-recipe':
            from recipe_inspection import inspect_recipes, format_report
            report = inspect_recipes(args.recipe, args.platform)
            if human_output(args.json) and not args.details:
                from console_output import inspection
                print(inspection(report))
            else:
                print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else format_report(report, details=args.details))
            return 1 if report['status'] == 'failed' else 0
        if args.command == 'profiles':
            if args.action == 'set-description':
                if args.name is None or args.description is None or args.expected_revision is None:
                    parser.error('profiles set-description requires NAME, --description and --expected-revision')
                from .profile_settings import update
                value = update(REPOSITORY_ROOT, name=args.name, description=args.description, expected_revision=args.expected_revision)
                print(json.dumps(value, ensure_ascii=False, indent=2))
                return 0
            if args.name is not None or args.description is not None or args.expected_revision is not None:
                parser.error('profile metadata arguments require set-description')
            if args.action == 'show':
                from .profile_settings import inspect
                print(json.dumps(inspect(REPOSITORY_ROOT),ensure_ascii=False,indent=2))
                return 0
            list_profiles(json_output=args.json)
            return 0
        if args.command == 'use':
            return use_profile(args.profile)
        if args.command == 'detach':
            return detach_profile(args.profile)
        if args.command == 'attach':
            root = args.root.expanduser().resolve(strict=True)
            definition = definition_path(root)
            if definition.exists() or definition.is_symlink():
                instance_definition(root)
            Validator(root).check()
            root, name, registry = registration_plan(root, args.profile)
            register_profile(root, name, registry)
            print(f'Registered profile: {name}  {root}')
            print('Existing management files preserved; no connection or recipe execution performed.')
            return 0
        if args.command == 'init':
            args.root, name, registry = init_plan(args.root, args.profile)
        else:
            if args.command == 'test-connection' and args.root_override is not None:
                if args.root is not None:
                    raise ConfigError('choose positional root or --root, not both')
                args.root = args.root_override
            if args.command == 'test-connection' and args.quiet and args.debug:
                raise ConfigError('--quiet and --debug cannot be combined')
            args.root = resolve_root(args.root, args.profile)
        if args.command in ('host-init', 'test-su', 'test-sudo', 'test-host'):
            from host_runtime import load_config, initialize_host, privilege_test, test_host, diagnostic_options
            config = load_config(args.root, args.host)
            with diagnostic_options(args.verbose, args.debug, args.traceback):
                if args.command == 'host-init':
                    report = initialize_host(config, args.host, args.timeout, refresh=True)
                elif args.command == 'test-host':
                    report = test_host(config, args.host, args.timeout)
                else:
                    report = privilege_test(config, args.host, args.command[5:], args.usernames,
                                            getattr(args, 'chain', None), getattr(args, 'run_as', 'root'), args.timeout)
            print_report(report, json_output=args.json, kind='diagnostic', test=args.command.removeprefix('test-'),
                         icons=DisplayIcons(config), user=config.hosts[args.host]['connection'].get('user'))
            return 1 if report['status'] == 'failed' else 0
        if args.command == 'test-connection':
            return _test_connections(args)
        if args.command == 'dump':
            result = Validator(args.root)
            result.load(result.root / 'hosts.yaml')
            value = dict(result.documents[result.root / 'hosts.yaml'])
            value['hosts'] = result.hosts
            value['groups'] = result.groups
            for key in args.setting.split('.'):
                if not key or not isinstance(value, dict) or key not in value:
                    raise ConfigError(f'setting not found: {args.setting}')
                value = value[key]
            plain_values(value, args.setting)
            try:
                output = json.dumps(value, indent=4, ensure_ascii=False, allow_nan=False)
            except ValueError:
                raise ConfigError('selected setting cannot be represented as JSON') from None
            print(output)
            return 0
        root = initialize(args.root, quiet=args.json, profile=name, namespace=args.namespace) if args.command == 'init' else args.root
        result = Validator(root).check()
        if args.command == 'init':
            register_profile(root, name, registry)
            from .identity import initialize_identity
            initialize_identity(REPOSITORY_ROOT)
            if not args.json:
                from retention_store import settings
                print(f'Registered profile: {name}  {root}')
                print(f"Vault: {root / 'vault'}  namespace: {settings(root)['namespace']}")
        if getattr(args, 'json', False):
            report = {'report_version': '0.1.0', 'status': 'success', 'yaml_files': len(result.loaded),
                          'hosts': [{'host': h, 'selected_recipes': len(items), 'skipped': result.recipe_skips.get(h, [])}
                                    for h, items in result.selected.items()], 'notes': result.notes}
            if args.command == 'init':
                from retention_store import settings
                report.update(profile=name, root=str(root), namespace=settings(root)['namespace'], vault_directory=str(root / 'vault'))
            print_report(report, json_output=True)
            return 0
        if human_output() and args.command == 'check':
            from console_output import configuration_summary
            print(f'OK: {len(result.loaded)} YAML files, {len(result.groups)} groups, {len(result.hosts)} hosts; configuration checks passed.')
            print(configuration_summary(result))
        else:
            print(f'OK: {len(result.loaded)} YAML files, {len(result.hosts)} hosts; configuration checks passed.')
            if human_output():
                print(table(["host", "selected recipes", "skipped"],
                            [[result.hosts[h]["icon"] + " " + h, len(items), result.recipe_skips.get(h, [])]
                             for h, items in result.selected.items()]))
        for host, recipes in ([] if human_output() else result.selected.items()):
            print(f'  {host}: {len(recipes)} selected recipes')
            for skipped in result.recipe_skips.get(host, []):
                print(f"    skipped {skipped['reference']}: {skipped['reason_code']}")
        for note in result.notes:
            print(f'NOTE: {note}')
        print('No SSH connection or recipe execution performed; platform, authentication and full recipe contracts are not validated.')
        return 0
    except (ConfigError, OSError, RuntimeError, RecursionError, sqlite3.Error) as exc:
        if getattr(args, 'traceback', False):
            diagnostic_traceback(exc)
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())


API_VERSION = '0.1.0'

def __getattr__(name):
    if name in {'Instance', 'Profile', 'Recipe', 'CoreError', 'RootUnavailableError'}:
        from . import core
        return getattr(core, name)
    raise AttributeError(name)

__all__ = ['API_VERSION', 'Instance', 'Profile', 'Recipe', 'CoreError', 'RootUnavailableError', 'ConfigError']
