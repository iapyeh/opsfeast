"""Public Core API 0.1.0. No network or writes occur on open/inspection."""
from contextlib import contextmanager
import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import metadata
import math
from pathlib import Path
import shlex
import threading
from uuid import uuid4

from . import (API_VERSION, ConfigError, Validator, REPOSITORY_ROOT, load_profiles,
               registered_root, profile_root, profile_name, profile_description, save_profiles, initialize)
from .identity import read_identity, initialize_identity, update_identity


class CoreError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class RootUnavailableError(CoreError):
    """No candidate established root; the original login is verified usable."""
    def __init__(self, report):
        super().__init__('root_unavailable')
        self._evidence = copy.deepcopy(report)

    @property
    def report(self):
        return copy.deepcopy(self._evidence)


def _timeout(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ConfigError('timeout must be positive finite seconds')
    return value


def _masked(value):
    from management_view import masked
    return masked(copy.deepcopy(value))


class Hosts:
    """A validated configuration snapshot; execution uses its private raw values."""
    def __init__(self, root):
        self.root = root
        self.reload()

    def reload(self):
        config = Validator(self.root)
        config.load(config.root / 'hosts.yaml')
        config.check_connections()
        self._config = config
        self.loaded_at = datetime.now(timezone.utc).isoformat()
        return self

    def list(self):
        return {host: self.get(host) for host in self._config.hosts}

    def groups(self):
        """Return an independent group catalog with metadata and member host IDs."""
        return _masked(self._config.groups)

    def reference_ips(self, host_id):
        """Last successfully saved inventory addresses, for reference only. No connection."""
        if host_id not in self._config.hosts:
            raise ConfigError('unknown host ID')
        from .host_reference import read
        return read(self.root, host_id)

    def get(self, host_id, *, reveal_secrets=False):
        if host_id not in self._config.hosts:
            raise ConfigError('unknown host ID')
        value = copy.deepcopy(self._config.hosts[host_id])
        return value if reveal_secrets else _masked(value)


class Profiles:
    def __init__(self, instance):
        self.instance = instance

    def list(self):
        data = load_profiles(self.instance.root)
        items = {}
        for name, item in data['profiles'].items():
            try:
                root = registered_root(data, name, self.instance.root)
                status = 'available'
            except (ConfigError, OSError):
                root = profile_root(item['root'], self.instance.root)
                status = 'unavailable'
            items[name] = {'root': str(root), 'status': status, 'active': name == data['default_profile'], 'description': item.get('description','')}
        return items

    def set_description(self, name, description, *, expected_revision=None):
        from .identity import _locked
        name = profile_name(name)
        description = profile_description(description)
        with _locked(self.instance.root / '.opsfeast-profiles.json'):
            if expected_revision is not None:
                from .profile_settings import check_revision
                check_revision(self.instance.root, expected_revision)
            data = load_profiles(self.instance.root)
            if name not in data['profiles']: raise ConfigError('unknown profile')
            data['profiles'][name]['description'] = description
            save_profiles(data, self.instance.root)
        return self.list()[name]

    def use(self, name, *, expected_revision=None):
        from .identity import _locked
        with _locked(self.instance.root / '.opsfeast-profiles.json'):
            if expected_revision is not None:
                from .profile_settings import check_revision
                check_revision(self.instance.root, expected_revision)
            data = load_profiles(self.instance.root)
            registered_root(data, name, self.instance.root)
            data['default_profile'] = name
            save_profiles(data, self.instance.root)
        return self.instance.profile(name)

    def attach(self, root, *, name=None, expected_revision=None, description=None):
        from . import instance_definition, definition_path
        from .identity import _locked
        root = Path(root).expanduser().resolve(strict=True)
        name = profile_name(root.name if name is None else name)
        if description is not None: profile_description(description)
        definition = definition_path(root)
        if definition.exists() or definition.is_symlink():
            instance_definition(root)
        Validator(root).check()
        with _locked(self.instance.root / '.opsfeast-profiles.json'):
            if expected_revision is not None:
                from .profile_settings import check_revision
                check_revision(self.instance.root, expected_revision)
            data = load_profiles(self.instance.root)
            if name in data['profiles']:
                if profile_root(data['profiles'][name]['root'], self.instance.root) != root:
                    raise ConfigError('profile name already refers to another root')
            elif any(profile_root(item['root'], self.instance.root) == root for item in data['profiles'].values()):
                raise ConfigError('management root is already registered under another name')
            data['profiles'][name] = {**data['profiles'].get(name, {}), 'root': str(root.relative_to(self.instance.root)) if root.is_relative_to(self.instance.root) else str(root)}
            if description is not None: data['profiles'][name]['description'] = description
            if data['default_profile'] is None:
                data['default_profile'] = name
            save_profiles(data, self.instance.root)
        return self.instance.profile(name)

    def detach(self, name, *, expected_revision=None):
        from .identity import _locked
        if name == 'main':
            raise ConfigError('main cannot be detached')
        with _locked(self.instance.root / '.opsfeast-profiles.json'):
            if expected_revision is not None:
                from .profile_settings import check_revision
                check_revision(self.instance.root, expected_revision)
            data = load_profiles(self.instance.root)
            if name not in data['profiles']:
                raise ConfigError('unknown profile')
            if data['default_profile'] == name:
                registered_root(data, 'main', self.instance.root)
                data['default_profile'] = 'main'
            del data['profiles'][name]
            save_profiles(data, self.instance.root)


class Instance:
    def __init__(self, installation):
        self.root = Path(installation).expanduser().resolve(strict=True)
        if not self.root.is_dir():
            raise ConfigError('installation must be a directory')
        self.profiles = Profiles(self)

    @classmethod
    def open(cls, installation=None):
        return cls(REPOSITORY_ROOT if installation is None else installation)

    @property
    def identity(self):
        return read_identity(self.root)

    def initialize(self, *, name=None, description=None):
        return initialize_identity(self.root, name=name, description=description)

    def renew_identity(self):
        return initialize_identity(self.root, renew=True)

    def relocate_identity(self):
        return initialize_identity(self.root, relocate=True)

    def update_metadata(self, *, name=None, description=None):
        return update_identity(self.root, name=name, description=description)

    def init_profile(self, name='main', *, root=None, namespace=None, expected_revision=None, create_only=False, description=None):
        name = profile_name(name)
        if description is not None: profile_description(description)
        registry = load_profiles(self.root)
        if expected_revision is not None:
            from .profile_settings import check_revision
            check_revision(self.root, expected_revision)
        if create_only and name in registry['profiles']:
            raise ConfigError('profile name is already registered')
        if root is None and name in registry['profiles']:
            target = profile_root(registry['profiles'][name]['root'], self.root)
        else:
            target = self.root / 'feasts' / name if root is None else Path(root).expanduser().resolve()
        # Resolve conflicts before scaffolding; attach preserves existing names.
        if name in registry['profiles'] and profile_root(registry['profiles'][name]['root'], self.root) != target:
            raise ConfigError('profile name already refers to another root')
        if any(n != name and profile_root(item['root'], self.root) == target for n, item in registry['profiles'].items()):
            raise ConfigError('management root is already registered')
        if create_only:
            try:
                target.mkdir(parents=True, exist_ok=False)
            except FileExistsError:
                raise ConfigError('new profile directory already exists; inspect or attach explicitly') from None
        initialize(target, quiet=True, profile=name, namespace=namespace)
        profile = self.profiles.attach(target, name=name, expected_revision=expected_revision, description=description)
        self.initialize()
        return profile

    def profile(self, name=None, *, root=None):
        if name is not None and root is not None:
            raise ConfigError('select either profile or management root')
        if root is not None:
            target = Path(root).expanduser().resolve(strict=True)
            data = load_profiles(self.root)
            name = next((n for n, item in data['profiles'].items()
                         if profile_root(item['root'], self.root) == target), None)
            return Profile(self, name, target)
        data = load_profiles(self.root)
        name = data['default_profile'] if name is None else name
        if name is None:
            raise ConfigError('no active profile')
        return Profile(self, name, registered_root(data, name, self.root))

    def inspect(self):
        errors = []
        try:
            identity = self.identity
        except (ConfigError, OSError) as exc:
            identity = None
            errors.append({'component': 'identity', 'type': type(exc).__name__})
        try:
            profiles = self.profiles.list()
        except (ConfigError, OSError) as exc:
            profiles = {}
            errors.append({'component': 'profiles', 'type': type(exc).__name__})
        for name, item in profiles.items():
            if item['status'] != 'available':
                continue
            try:
                current = Hosts(Path(item['root']))
                item['configuration_status'] = 'valid'
                item['host_count'] = len(current._config.hosts)
            except (ConfigError, OSError, RuntimeError, RecursionError) as exc:
                item['configuration_status'] = 'invalid'
                errors.append({'component': 'configuration', 'profile': name, 'type': type(exc).__name__})
        dependencies = {}
        for distribution in ('PyYAML', 'sshscript'):
            try:
                dependencies[distribution] = metadata.version(distribution)
            except metadata.PackageNotFoundError:
                dependencies[distribution] = None
        try:
            product_version = (self.root / 'VERSION').read_text(encoding='utf-8').strip()
        except OSError:
            product_version = None
        return {'product_version': product_version, 'api_version': API_VERSION, 'inspected_at': datetime.now(timezone.utc).isoformat(),
                'status': 'partial' if errors or any(p['status'] != 'available' for p in profiles.values()) else 'success',
                'identity': identity, 'installation': str(self.root), 'profiles': profiles,
                'dependencies': dependencies, 'errors': errors}


class Profile:
    def __init__(self, instance, name, root):
        self.instance, self.name, self.root = instance, name, root
        self.hosts = Hosts(root)
        self.sessions = Sessions(self)

    @classmethod
    def _from_config(cls, instance, config):
        value = object.__new__(cls)
        data = load_profiles(instance.root)
        value.instance, value.root = instance, config.root
        value.name = next((name for name, item in data['profiles'].items()
                           if profile_root(item['root'], instance.root) == config.root), None)
        value.hosts = object.__new__(Hosts)
        value.hosts.root, value.hosts._config = config.root, config
        value.hosts.loaded_at = datetime.now(timezone.utc).isoformat()
        value.sessions = Sessions(value)
        return value

    @property
    def retention(self):
        """Read-only retained-data selection, independent of vault content."""
        from retention_store import Reader
        return Reader(self.root)

    @property
    def services(self):
        from .services import Services
        return Services(self.root)

    @property
    def transfer(self):
        from .transfer import Space
        return Space(self.root)

    def reload(self):
        self.hosts.reload()
        return self

    def inspect(self):
        current = Hosts(self.root)
        paths = {name: str(self.root / relative) for name, relative in
                 {'hosts': 'hosts.yaml', 'results': 'observations', 'records': 'records',
                  'runs': 'runs', 'reports': 'reports', 'jobs': 'jobs', 'retention': 'retention', 'vault': 'vault'}.items()}
        return {'api_version': API_VERSION, 'instance': self.instance.identity, 'profile': self.name,
                'root': str(self.root), 'status': 'success', 'hosts': current.list(),
                'groups': current.groups(), 'paths': paths,
                'configuration_loaded_at': current.loaded_at,
                'loaded_files': sorted(str(p) for p in current._config.loaded),
                'services': {'logging': 'unimplemented', **self.services.inspect()},
                'verification': 'configuration snapshot only; no host/provider probes'}

    def results(self, **filters):
        from recipe_reports import results
        return results(self.root, **filters)

    def jobs(self):
        from recipe_jobs import listing
        return listing(self.root)

    @contextmanager
    def recipe(self, host_id, *, vars=None, timeout=30, execution=None):
        from . import plain_values
        if vars is not None and not isinstance(vars, dict):
            raise ConfigError('recipe vars must be a mapping')
        plain_values(vars or {}, 'recipe vars')
        from .recipe_execution import normalize as execution_policy
        execution = execution_policy(execution)
        with self.sessions.connect(host_id, timeout=timeout) as connection:
            recipe = Recipe._borrow(connection, vars=vars)
            with recipe.execution(execution) as selected:
                yield selected


@dataclass
class _State:
    active: bool = True
    failed: bool = False
    thread: int = 0
    top: object = None
    identity: object = None


class SessionView:
    """Scoped command facade; close/connect/privilege ownership stays with Core."""
    def __init__(self, owner):
        self._owner = owner

    def exec_command(self, argv, **kwargs):
        owner = self._owner
        owner._check()
        kwargs.setdefault('command_timeout', owner.timeout)
        if owner._console:
            if not isinstance(argv, (list, tuple)) or any(not isinstance(v, str) for v in argv):
                raise ConfigError('privileged exec_command requires a string argv sequence')
            from .recipe_execution import console_exec
            return console_exec(owner._actor, argv, kwargs)
        return owner._actor.exec_command(argv, **kwargs)

    def start(self, argv, **kwargs):
        owner = self._owner
        owner._check()
        kwargs.setdefault('timeout', owner.timeout)
        if owner._console:
            if not isinstance(argv, (list, tuple)) or any(not isinstance(v, str) for v in argv):
                raise ConfigError('privileged start requires a string argv sequence')
            from .recipe_execution import console_command, ConsoleJob
            command, kwargs = console_command(argv, kwargs)
            return ConsoleJob(owner._actor.start(command, **kwargs), argv)
        return owner._actor.start(argv, **kwargs)

    def close(self, *args, **kwargs):
        raise CoreError('session_not_owned')


class _RootConsole:
    """Callable SSHScript console surface tied to one active Recipe scope."""
    def __init__(self, owner, console):
        self._owner, self._console = owner, console
        self._active = True

    def _check(self):
        state = self._owner._state
        if (not self._active or not state.active or state.failed or state.top is not self
                or state.thread != threading.get_ident()):
            raise CoreError('session_scope_unavailable')

    def __call__(self, command, **kwargs):
        self._check()
        kwargs.setdefault('command_timeout', self._owner.timeout)
        return self._console(command, **kwargs)

    exec_command = __call__

    def start(self, command, **kwargs):
        self._check()
        kwargs.setdefault('timeout', self._owner.timeout)
        return self._console.start(command, **kwargs)

    def enter(self, *args, **kwargs):
        self._check()
        return self._console.enter(*args, **kwargs)

    def expect(self, *args, **kwargs):
        self._check()
        kwargs.setdefault('timeout', self._owner.timeout)
        return self._console.expect(*args, **kwargs)

    def input(self, *args, **kwargs):
        self._check()
        kwargs.setdefault('timeout', self._owner.timeout)
        return self._console.input(*args, **kwargs)

    def send(self, *args, **kwargs):
        self._check()
        return self._console.send(*args, **kwargs)

    @property
    def stdout(self):
        self._check()
        return self._console.stdout

    @property
    def stderr(self):
        self._check()
        return self._console.stderr

    @property
    def exitcode(self):
        self._check()
        return self._console.exitcode


class Recipe:
    """One execution scope, never a shared mutable recipe definition."""
    def __init__(self):
        raise TypeError('use profile.recipe() or the runner-provided Recipe')

    @classmethod
    def _create(cls, profile, config, host_id, actor, timeout, report, *, state=None, console=False, vars=None, run_id=None, owner='core'):
        value = object.__new__(cls)
        value.profile, value.host_id, value.timeout = profile, host_id, timeout
        value._config, value._actor, value._report = config, actor, report
        value._state = state or _State(thread=threading.get_ident())
        if value._state.identity is None:
            value._state.identity = profile.instance.identity
        value.connection_owner = owner
        value._console, value._active = console, True
        value.vars = copy.deepcopy(vars or {})
        value.run_id = run_id or str(uuid4())
        value.session = SessionView(value)
        value._state.top = value
        return value

    @classmethod
    def _borrow(cls, connection, *, vars=None):
        connection._check()
        connection.vars = copy.deepcopy(vars or {})
        return connection

    @contextmanager
    def child(self, *, vars=None, report=None, timeout=None):
        """Independent borrowed execution scope; parent owns identity and transport."""
        self._check()
        from . import plain_values
        if vars is not None and not isinstance(vars,dict) or report is not None and not isinstance(report,dict):raise ConfigError('child vars/report must be mappings')
        plain_values(vars or {},'child variables')
        child=Recipe._create(self.profile,self._config,self.host_id,self._actor,
                             self.timeout if timeout is None else _timeout(timeout),
                             {} if report is None else report,state=self._state,
                             console=self._console,vars=vars,run_id=self.run_id,owner='borrowed')
        try:
            yield child
        finally:
            child._active=False
            self._state.top=self

    @property
    def host_info(self):
        """Copied latest usable host-init facts; no probe or session operation."""
        from host_runtime import cached_facts
        cached = cached_facts(self._config, self.host_id)
        facts = cached['facts'] if cached else {}
        fields = ('os_name', 'os_version', 'distribution_id', 'distribution_name',
                  'distribution_version', 'kernel_name', 'kernel_release',
                  'architecture', 'python_version', 'python_executable')
        return {'host_id': self.host_id,
                'observed_at': cached['observed_at'] if cached else None,
                **{key: facts[key] if isinstance(facts.get(key), str) and facts[key] else None
                   for key in fields}}

    @property
    def instance_id(self):
        return self._state.identity['id']

    @property
    def services(self):
        self._check()
        from .services import Services
        return Services(self.profile.root, guard=self._check)

    @property
    def report(self):
        return copy.deepcopy(self._report)

    def _check(self):
        if (not self._active or not self._state.active or self._state.failed or
                self._state.top is not self or self._state.thread != threading.get_ident()):
            raise CoreError('session_scope_unavailable')

    @contextmanager
    def execution(self, policy=None, *, prefer_root=False):
        """Yield the verified configured actor. Acquisition failure never runs the body."""
        if self.connection_owner=='borrowed':raise CoreError('privilege_owned_by_executor')
        from .recipe_execution import normalize
        from host_runtime import identity, verify_connection_identity
        selected = normalize(policy)
        self._check()
        if self._console:
            raise CoreError('execution_requires_login_scope')
        evidence = {'contract_version': '0.1.0', 'requested': selected, 'login': None,
                    'actual': None, 'verified': False, 'restoration_verified': False}
        self._report['execution_identity'] = evidence
        try:
            login = verify_connection_identity(self._actor, self.timeout, self._report,
                authenticated_user=self._report.get('login_identity', {}).get('username'),
                configured_user=self._config.hosts[self.host_id]['connection'].get('user'))
            evidence['login'] = dict(login)
            if selected['via'] == 'login':
                if selected['user'] is not None:
                    identity(self._actor, self.timeout, target=selected['user'])
                try:
                    if prefer_root and selected['user'] is None and login['effective_uid'] != 0:
                        with self._collection_actor(login, evidence) as collector:
                            yield collector
                    else:
                        evidence.update(actual=dict(login), verified=True)
                        yield self
                finally:
                    restored = identity(self._actor, self.timeout)
                    evidence['restoration_verified'] = restored == login and not self._state.failed
                    if not evidence['restoration_verified']:
                        self._state.failed = True
                        self._report.setdefault('scope_error', 'identity_restoration_failed')
                        raise CoreError(self._report['scope_error'])
            else:
                privilege_index = len(self._report.get('privileges', []))
                try:
                    with self._privilege(selected['via'], selected['user']) as child:
                        actual = self._report['privileges'][privilege_index]['actual_identity']
                        evidence.update(actual=dict(actual), verified=True)
                        yield child
                finally:
                    privileges = self._report.get('privileges', [])
                    if len(privileges) > privilege_index:
                        evidence['restoration_verified'] = privileges[privilege_index]['restoration_verified']
        except BaseException as exc:
            evidence['error_type'] = type(exc).__name__
            # Preserve failed acquisition versus failed operation separately.
            if not evidence['verified']:
                self._report['execution_identity_error'] = 'execution_identity_failed'
            raise

    @contextmanager
    def _collection_actor(self, login, evidence):
        """Only a safely exhausted acquisition permits login collection."""
        from contextlib import ExitStack
        from root_access import root_actor
        from host_runtime import identity
        access = self._report['root_access'] = {}
        try:
            with ExitStack() as stack:
                try:
                    actor = stack.enter_context(root_actor(
                        self._actor, self._config, self.host_id, self.timeout, access, get_pty=False,
                        authenticated_user=self._report.get('login_identity', {}).get('username')))
                except RootUnavailableError:
                    if not access.get('restoration_verified') or identity(self._actor, self.timeout) != login:
                        raise CoreError('identity_restoration_failed') from None
                    evidence.update(actual=dict(login), verified=True)
                    yield self
                    return
                console = actor is not self._actor
                actual = identity(actor, self.timeout, console=console)
                if actual['effective_uid'] != 0:
                    raise CoreError('identity_verification_failed')
                evidence.update(actual=dict(actual), verified=True)
                child = self._create(self.profile, self._config, self.host_id, actor, self.timeout,
                                     self._report, state=self._state, console=console, vars=self.vars,
                                     run_id=self.run_id, owner=self.connection_owner)
                try:
                    yield child
                finally:
                    child._active = False
                    self._state.top = self
        finally:
            if not access.get('restoration_verified'):
                self._state.failed = True

    def sudo(self, user='root', *, get_pty=False):
        if self.connection_owner=='borrowed':raise CoreError('privilege_owned_by_executor')
        return self._privilege('sudo', user, get_pty=get_pty)

    def su(self, user, *, get_pty=False):
        if self.connection_owner=='borrowed':raise CoreError('privilege_owned_by_executor')
        return self._privilege('su', user, get_pty=get_pty)

    @contextmanager
    def root(self):
        """Yield a callable verified root console, or raise before the body runs."""
        if self.connection_owner=='borrowed':raise CoreError('privilege_owned_by_executor')
        from contextlib import ExitStack
        from host_runtime import identity
        from root_access import root_actor
        self._check()
        if self._console:
            selected = self._report.get('execution_identity', {})
            actual = identity(self._actor, self.timeout, console=True)
            if not selected.get('verified') or actual['effective_uid'] != 0:
                raise CoreError('root_requires_login_scope')
            view = _RootConsole(self, self._actor)
            self._state.top = view
            try:
                yield view
            finally:
                view._active = False
                self._state.top = self
            return
        evidence = {'operation': 'root', 'target': 'root', 'status': 'failed',
                    'restoration_verified': False}
        self._report.setdefault('privileges', []).append(evidence)
        view = None
        body_error = None
        try:
            with ExitStack() as stack:
                actor = stack.enter_context(root_actor(self._actor, self._config, self.host_id,
                    self.timeout, evidence,
                    authenticated_user=self._report.get('login_identity', {}).get('username')))
                if actor is self._actor:
                    # Already-root exec sessions still expose the same console API.
                    context = actor.shell('bash')
                    console = context.__enter__()
                    evidence['console_cleanup_verified'] = False

                    def leave_shell():
                        context.__exit__(None, None, None)
                        evidence['console_cleanup_verified'] = True

                    stack.callback(leave_shell)
                    actual = identity(console, self.timeout, console=True)
                    if actual['effective_uid'] != 0:
                        raise CoreError('identity_verification_failed')
                    evidence['actual_identity'] = actual
                else:
                    console = actor
                view = _RootConsole(self, console)
                self._state.top = view
                evidence['status'] = 'success'
                try:
                    yield view
                except BaseException as exc:
                    body_error = exc
                    raise
        except RootUnavailableError:
            evidence.update(status='failed', error_type='RootUnavailableError')
            if body_error is not None:
                raise
            if evidence.get('restoration_verified') is not True:
                self._state.failed = True
                self._report['scope_error'] = 'identity_restoration_failed'
                raise CoreError('identity_restoration_failed') from None
            raise RootUnavailableError(evidence) from None
        except BaseException as exc:
            evidence.update(status='failed', error_type=type(exc).__name__)
            unsafe = (view is None or evidence.get('restoration_verified') is not True
                      or evidence.get('console_cleanup_verified') is False)
            if unsafe:
                self._state.failed = True
                self._report['scope_error'] = 'root_scope_failed'
            if body_error is not None and exc is not body_error:
                evidence['error_type'] = type(body_error).__name__
                evidence['cleanup_error'] = type(exc).__name__
                body_error.add_note('Root cleanup/restoration failed; session disabled.')
                raise body_error from None
            raise
        finally:
            if view is not None:
                view._active = False
            self._state.top = self

    @contextmanager
    def _privilege(self, mode, user, *, get_pty=False):
        from host_runtime import identity, verify_connection_identity, privilege_password, username
        self._check()
        user = username(user)
        if type(get_pty) is not bool:
            raise ConfigError('get_pty must be Boolean')
        try:
            before = identity(self._actor, self.timeout, console=self._console)
            login = self._report.get('connection_identity')
            if login is None:
                configured = self._config.hosts[self.host_id]['connection'].get('user')
                login = verify_connection_identity(self._actor, self.timeout, self._report,
                    authenticated_user=self._report.get('login_identity', {}).get('username'),
                    configured_user=configured)
        except Exception:
            self._state.failed = True
            self._report['scope_error'] = 'identity_verification_failed'
            raise CoreError('identity_verification_failed') from None
        if mode == 'su' and user not in self._config.hosts[self.host_id].get('users', {}):
            raise ConfigError('su target must be declared in hosts users')
        principal = self._report.get('login_identity', {}).get('username', login['username'])
        credential_user = user if mode == 'su' else before['username'] if self._console else principal
        password, source = privilege_password(self._config, self.host_id, credential_user, mode, principal)
        if source == 'sudo_disabled':
            raise CoreError('sudo_disabled')
        if mode == 'su' and password is None:
            raise CoreError('missing_su_password')
        evidence = {'operation': mode, 'target': user, 'status': 'failed', 'password_source': source,
                    'restoration_verified': False}
        self._report.setdefault('privileges', []).append(evidence)
        context = None
        entered = False
        child = None
        error = None
        try:
            context = (self._actor.su(user, password=password, enter_timeout=self.timeout, get_pty=get_pty) if mode == 'su'
                       else self._actor.sudo(username=user, password=password, enter_timeout=self.timeout, get_pty=get_pty))
            actor = context.__enter__()
            entered = True
            actual = identity(actor, self.timeout, console=True, target=user)
            evidence.update(status='success', actual_identity=actual)
            child = self._create(self.profile, self._config, self.host_id, actor, self.timeout, self._report,
                                 state=self._state, console=True, vars=self.vars, run_id=self.run_id, owner=self.connection_owner)
            yield child
        except BaseException as exc:
            error = exc
            evidence['status'] = 'failed'
            evidence['error_type'] = type(exc).__name__
            raise
        finally:
            if child is not None:
                child._active = False
            self._state.top = self
            try:
                if entered:
                    context.__exit__(type(error) if error else None, error, error.__traceback__ if error else None)
                restored = identity(self._actor, self.timeout, console=self._console)
                evidence['restoration_verified'] = restored == before
                if not evidence['restoration_verified']:
                    raise CoreError('identity_restoration_failed')
            except BaseException as cleanup:
                self._state.failed = True
                evidence.update(status='failed', cleanup_error=type(cleanup).__name__)
                self._report['cleanup_error'] = type(cleanup).__name__
                if error is not None:
                    error.add_note('Privilege cleanup/restoration failed; session disabled.')
                else:
                    raise CoreError('identity_restoration_failed') from None


class Sessions:
    def __init__(self, profile):
        self.profile = profile

    @contextmanager
    def connect(self, host_id, *, timeout=30):
        from host_runtime import runtime_class
        timeout = _timeout(timeout)
        with self._connect(host_id, timeout=timeout, session_class=runtime_class()) as connection:
            yield connection

    def console_target(self, host_id):
        """Read configured target metadata and a private-settings digest, no network."""
        import hashlib
        import json
        from . import connection_plan
        from host_runtime import runtime_class
        from retention_store import settings
        config=self.profile.hosts._config
        if host_id not in config.hosts:raise ConfigError('unknown host ID')
        if not config.hosts[host_id].get('enabled',True):raise CoreError('host_disabled')
        plan=connection_plan(config,host_id,runtime_class())
        definition=settings(self.profile.root) or {}
        material={'root':str(self.profile.root),'namespace':definition.get('namespace'),'plan':plan}
        digest=hashlib.sha256(json.dumps(material,sort_keys=True,default=str).encode()).hexdigest()
        return {'namespace':definition.get('namespace'),'fingerprint':digest,
                'hostname':plan[-1]['hostname'],'username':plan[-1]['username'],'hops':len(plan)}

    @contextmanager
    def console(self, host_id, *, timeout=30, expected_fingerprint=None, switch_authorizer=None,
                stdout=None, stderr=None, password_func=None):
        """Borrow a headless SSHScript Console over this profile's owned connection.

        Construct/use/close on the calling thread. This is trusted code, not a
        sandbox; callers own input authorization and output confidentiality.
        """
        from sshscript import Console, SwitchCredentials
        if switch_authorizer is not None and not callable(switch_authorizer):
            raise ConfigError('switch_authorizer must be callable')
        config = copy.deepcopy(self.profile.hosts._config) if switch_authorizer else None
        if expected_fingerprint is not None and self.console_target(host_id)['fingerprint'] != expected_fingerprint:
            raise CoreError('console_target_changed')
        def resolve_switch(request):
            env = request.environment
            if (request.kind not in ('sudo', 'su') or request.credential_supplied
                    or not env.identity_verified or env.kind not in ('ssh', 'sudo', 'su')
                    or not isinstance(request.username, str) or not request.username
                    or request.username == env.effective_user
                    or switch_authorizer is None or switch_authorizer(request) is not True):
                raise CoreError('console_privilege_switch_unsupported')
            from host_runtime import privilege_password
            actor = env.effective_user
            if request.kind == 'su' and actor == 'root':
                password, source = None, 'root_su'
            else:
                user = actor if request.kind == 'sudo' else request.username
                password, source = privilege_password(config, host_id, user, request.kind, env.connection_user)
            if source == 'sudo_disabled':
                raise CoreError('sudo_disabled')
            if request.kind == 'su' and source == 'none':
                if password_func is None:
                    raise CoreError('su_password_required')
                password = password_func('su password for ' + request.username)
                if not isinstance(password, str):
                    raise CoreError('invalid_su_password')
            return SwitchCredentials(password=password)
        with self.connect(host_id, timeout=timeout) as connection:
            with Console(connection._actor, terminal=False, get_pty=True,
                         credential_resolver=resolve_switch, stdout=stdout, stderr=stderr,
                         password_func=password_func) as console:
                yield console

    @contextmanager
    def _connect(self, host_id, *, timeout=30, session_class):
        from host_runtime import connected
        timeout = _timeout(timeout)
        config = copy.deepcopy(self.profile.hosts._config)
        if host_id not in config.hosts:
            raise ConfigError('unknown host ID')
        if not config.hosts[host_id].get('enabled', True):
            raise CoreError('host_disabled')
        report = {'status': 'failed', 'host_id': host_id, 'instance_id': self.profile.instance.identity['id'],
                  'profile': self.profile.name}
        value, error = None, None
        try:
            with connected(config, host_id, session_class, timeout, report) as session:
                value = Recipe._create(self.profile, config, host_id, session, timeout, report)
                report['status'] = 'success'
                yield value
        except BaseException as exc:
            error = exc
            report['status'] = 'failed'
            raise
        finally:
            if value:
                value._state.active = False
                value._active = False
            if report.get('scope_error') and not error:
                raise CoreError(report['scope_error'])
            if report.get('cleanup_error'):
                report['status'] = 'failed'
                if error:
                    error.add_note('Session cleanup failed; see connection.report.')
                else:
                    raise CoreError('session_cleanup_failed') from None
