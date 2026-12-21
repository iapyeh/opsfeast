"""Synthetic profiles only. No native keychain, SSH or real configuration."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import json

from opsfeast import ConfigError, Validator, connection_plan, host_conversion as service, host_secrets
from opsfeast.profile_settings import create, inspect
from opsfeast.site import SiteConflict
from opsfeast.storage import initialize_data_root

try:
    import ruamel.yaml
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:
    AESGCM = None


@unittest.skipUnless(AESGCM, 'requires Web dependencies')
class ConversionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.enterContext(patch.object(Path, 'home', return_value=home))
        self.enterContext(patch.object(host_secrets, 'PROVIDER', 'private-file'))
        self.code = home / 'code'
        self.code.mkdir()
        data = home / 'data'
        initialize_data_root(self.code, data)
        create(self.code, data, name='main', expected_revision=inspect(self.code)['revision'])
        self.root = data / 'profiles/main'
        self.entry = self.root / 'hosts.yaml'
        self.extra = self.root / 'hosts/extra.yaml'
        self.entry.write_text("""# keep me
include: [hosts/extra.yaml]
hosts:
  jump:
    connection: {hostname: jump.example, user: alice}
    users:
      alice: {password: 'synthetic-A', sudo-password: "false"}
      bob: {password: '', sudo-password: null}
""")
        self.extra.write_text("""groups:
  linux:
    hosts:
      server:
        connection: {hostname: server.example, user: bob, via: {host: jump}}
        vars: {sudo: {password: synthetic-B}}
        users:
          bob: {password: 'synthetic-C'}
          root:
            sudo-password: synthetic-D
            vars: {su: {password: synthetic-E}}
""")

    def preview(self):
        return service.preview(self.code, 'main')

    def apply(self, source='hosts.yaml'):
        return service.convert(self.code, 'main', source, self.preview()['revision'])

    def test_roundtrip_and_runtime(self):
        from host_runtime import privilege_password
        before = self.entry.read_bytes()
        extra = self.extra.read_bytes()
        self.assertNotIn('synthetic-', json.dumps(self.preview()))
        self.assertFalse((self.root / '.opsfeast-secrets').exists())
        receipt = self.apply()
        self.assertEqual(self.extra.read_bytes(), extra)
        self.assertIn('# keep me', self.entry.read_text())
        self.assertEqual(receipt['converted'], 1)
        batch = receipt['backup_id']
        cipher = AESGCM(host_secrets._key(self.root, batch))
        self.assertEqual(host_secrets._read(self.root, batch, 'original', 'hosts.yaml', cipher), before)
        self.assertEqual(self.apply('hosts/extra.yaml')['converted'], 4)
        self.assertEqual(self.preview()['sources'], [])
        for path in self.root.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'synthetic-', path.read_bytes())
        config = Validator(self.root).check()
        accounts = config.hosts['jump']['users']
        self.assertEqual(accounts['bob']['password'], '')
        self.assertIsNone(accounts['bob']['sudo-password'])
        self.assertEqual(accounts['alice']['sudo-password'], 'false')
        resolver = Mock()
        resolver.resolve_connection.side_effect = lambda name, username, **kw: dict(hostname=name, username=username)
        hops = connection_plan(config, 'server', resolver)
        self.assertEqual([hop['password'] for hop in hops], ['synthetic-A', 'synthetic-C'])
        self.assertEqual(privilege_password(config, 'jump', 'alice', 'sudo', 'alice')[0], 'synthetic-A')
        self.assertEqual(privilege_password(config, 'server', 'bob', 'sudo', 'bob')[0], 'synthetic-B')
        self.assertEqual(privilege_password(config, 'server', 'root', 'sudo', 'bob')[0], 'synthetic-D')
        self.assertEqual(privilege_password(config, 'server', 'root', 'su', 'bob')[0], 'synthetic-E')
        ref = accounts['alice']['password']
        from opsfeast.core import Instance
        hosts = Instance.open(self.code).profile('main').hosts
        self.assertNotIn(ref['secret'], json.dumps(hosts.get('jump')))
        self.assertEqual(hosts.get('jump', reveal_secrets=True)['users']['alice']['password'], ref)
        with self.assertRaises(ConfigError):
            host_secrets.resolve(config, 'other', 'alice', 'password', ref)
        (self.root / '.opsfeast-secrets' / ref['secret']).write_bytes(b'corrupt')
        with self.assertRaisesRegex(ConfigError, 'host_secret_unavailable'):
            connection_plan(config, 'server', resolver)

    def test_default_changed_after_preview(self):
        from opsfeast.profile_settings import use
        revision = self.preview()['revision']
        before = self.entry.read_bytes()
        state = create(self.code, self.root.parent.parent, name='other', expected_revision=inspect(self.code)['revision'])
        use(self.code, name='other', expected_revision=state['revision'])
        with self.assertRaises(SiteConflict):
            self.preview()
        with self.assertRaises(SiteConflict):
            service.convert(self.code, 'main', 'hosts.yaml', revision)
        self.assertEqual(self.entry.read_bytes(), before)
        self.assertFalse((self.root / '.opsfeast-secrets').exists())

    def test_no_overwrite(self):
        before = self.entry.read_bytes()
        revision = self.preview()['revision']
        self.extra.write_bytes(self.extra.read_bytes() + b'# concurrent edit\n')
        with self.assertRaises(SiteConflict):
            service.convert(self.code, 'main', 'hosts.yaml', revision)
        with self.assertRaises(ConfigError):
            self.apply('../outside')
        with patch.object(host_secrets, '_key', side_effect=OSError):
            with self.assertRaises(OSError):
                self.apply()
        with patch.object(service, '_atomic', side_effect=OSError):
            with self.assertRaises(OSError):
                self.apply()
        self.assertEqual(self.entry.read_bytes(), before)
        self.entry.write_bytes(before.replace(b'users:', b'users: &accounts'))
        with self.assertRaisesRegex(ConfigError, 'alias'):
            self.apply()

    def test_keychain_adapter_with_synthetic_security_framework(self):
        import ctypes
        library = Mock()
        saved = {}
        def add(_, service_length, service, account_length, account, length, value, item):
            self.assertEqual((service_length, account_length, length), (len(service), len(account), 64))
            saved[service, account] = ctypes.create_string_buffer(value)
            return 0
        def find(_, service_length, service, account_length, account, length, data, item):
            buffer = saved[service, account]
            ctypes.cast(length, ctypes.POINTER(ctypes.c_uint32))[0] = len(buffer.value)
            ctypes.cast(data, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(buffer)
            return 0
        library.SecKeychainAddGenericPassword.side_effect = add
        library.SecKeychainFindGenericPassword.side_effect = find
        with patch.object(host_secrets, 'PROVIDER', 'keychain'), patch.object(ctypes, 'CDLL', return_value=library):
            self.apply()
            config = Validator(self.root).check()
            value = config.hosts['jump']['users']['alice']['password']
            self.assertEqual(host_secrets.resolve(config, 'jump', 'alice', 'password', value), 'synthetic-A')
            self.assertEqual(library.SecKeychainItemFreeContent.call_count, 2)
            library.SecKeychainFindGenericPassword.side_effect = lambda *args: -1
            with self.assertRaisesRegex(ConfigError, 'host_secret_unavailable'):
                host_secrets.resolve(config, 'jump', 'alice', 'password', value)

    def test_management_rejects_shared_references_and_unsafe_audit(self):
        from opsfeast import secret_management as secrets
        self.apply('hosts/extra.yaml')
        target = ('server', 'root', 'vars.su.password')
        listing = secrets.inventory(self.code, 'main')
        row = next(item for item in listing['rows'] if item['user']=='root' and item['field']==target[2])
        binding = (self.code, self.root, 'administrator', 'delete', 'main')
        original = self.extra.read_bytes()
        log = self.root / 'host-secret-audit.jsonl'
        log.symlink_to(self.entry)
        with self.assertRaises(OSError):
            secrets.operate(*binding, listing['revision'], target)
        self.assertEqual(self.extra.read_bytes(), original)
        log.unlink()
        self.entry.write_text(self.entry.read_text().replace("'synthetic-A'", "{secret: '"+row['reference']+"'}"))
        listing = secrets.inventory(self.code, 'main')
        self.assertEqual([item['uses'] for item in listing['rows'] if item['reference']==row['reference']], [2,2])
        with self.assertRaisesRegex(ConfigError, 'secret_still_referenced'):
            secrets.operate(*binding, listing['revision'], target)
        self.assertEqual(self.extra.read_bytes(), original)

    def test_management_add_and_update_in_group_included_source(self):
        from opsfeast import secret_management as secrets
        from host_runtime import privilege_password
        self.apply('hosts/extra.yaml')
        original = self.entry.read_bytes()
        for action, field, password in [('add', 'sudo-password', 'synthetic-F'), ('update', 'password', 'synthetic-G')]:
            listing = secrets.inventory(self.code, 'main')
            secrets.operate(self.code, self.root, 'operator', action, 'main',
                            listing['revision'], ('server','bob',field), password)
            self.assertNotIn(password, self.extra.read_text())
        config = Validator(self.root).check()
        self.assertEqual(privilege_password(config, 'server', 'bob', 'sudo', 'bob')[0], 'synthetic-F')
        self.assertEqual(privilege_password(config, 'server', 'bob', 'su', 'alice')[0], 'synthetic-G')
        self.assertEqual(original, self.entry.read_bytes())

    def test_account_and_host_cleanup_only_after_commit(self):
        from opsfeast import host_settings, secret_management
        batch = self.apply('hosts/extra.yaml')['backup_id']
        store = self.root / '.opsfeast-secrets'
        key = self.root.parents[2] / '.opsfeast-host-keys' / batch
        inventory = secret_management.inventory(self.code, 'main')
        records = {(row['user'], row['field']): store / row['reference'] for row in inventory['rows']}
        def edit(**kwargs):
            return host_settings.mutate(self.code, profile='main', host_id='server',
                                        expected_revision=self.preview()['revision'], **kwargs)
        with self.assertRaises(ConfigError):
            edit(action='update', changes={'users': {'root': None, 'missing': None}})
        self.assertTrue(all(path.exists() for path in records.values()))
        result = edit(action='update', changes={'users': {'root': None}})
        self.assertEqual(result['secret_cleanup'], 'removed')
        for (user, _), path in records.items():
            self.assertEqual(path.exists(), user != 'root')
        self.assertTrue(key.exists())
        self.assertTrue((store / batch / 'original').exists())
        edit(action='delete', confirmation='server')
        self.assertFalse(any(path.exists() for path in records.values()))
        self.assertTrue(key.exists())
        self.assertTrue((store / batch / 'original').exists())

    def test_forget_login_keeps_separate_credentials_and_other_references(self):
        from opsfeast import host_settings, secret_management
        self.apply()
        row = secret_management.inventory(self.code, 'main')['rows'][0]
        record = self.root / '.opsfeast-secrets' / row['reference']
        self.extra.write_text(self.extra.read_text().replace("'synthetic-C'", '{secret: "'+row['reference']+'"}'))
        def edit(host, users):
            return host_settings.mutate(self.code, profile='main', action='update', host_id=host,
                                        expected_revision=self.preview()['revision'], changes={'users': users})
        self.assertEqual(secret_management.inventory(self.code, 'main')['rows'][0]['uses'], 2)
        edit('jump', {'alice': {'sudo': True, 'forget_password': True}})
        account = Validator(self.root).check().hosts['jump']['users']['alice']
        self.assertNotIn('password', account)
        self.assertEqual(account['sudo-password'], 'false')
        self.assertTrue(record.exists())
        with self.assertRaisesRegex(ConfigError, 'account_password_not_found'):
            edit('jump', {'alice': {'sudo': True, 'forget_password': True}})
        edit('server', {'bob': None})
        self.assertFalse(record.exists())

    def test_cleanup_failure_keeps_committed_change_and_reports_warning(self):
        from opsfeast import host_settings
        self.apply()
        unlink = Path.unlink
        def fail_record(path, **kwargs):
            if '.opsfeast-secrets' in path.parts:
                raise PermissionError
            return unlink(path, **kwargs)
        with patch.object(Path, 'unlink', fail_record):
            result = host_settings.mutate(self.code, profile='main', action='update', host_id='jump',
                    expected_revision=self.preview()['revision'], changes={'users': {'alice': None}})
        self.assertEqual(result['secret_cleanup'], 'unconfirmed')
        self.assertNotIn('alice', Validator(self.root).check().hosts['jump']['users'])

    def test_cleanup_refuses_a_changed_post_commit_snapshot(self):
        batch = self.apply()['backup_id']
        before = Validator(self.root).check()
        self.entry.write_text('hosts: {}')
        candidate = Validator(self.root).check()
        self.entry.write_text('hosts: {other: {connection: {local: true}}}')
        self.assertEqual(host_secrets.cleanup_after_write(before, candidate), 'unconfirmed')
        self.assertTrue((self.root / '.opsfeast-secrets' / batch / '0').exists())
