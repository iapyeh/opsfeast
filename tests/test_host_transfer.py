"""Synthetic host exchange tests. No real credentials, Keychain or network."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import yaml
from opsfeast import ConfigError, host_secrets, host_transfer as transfer, host_conversion
from opsfeast.profile_settings import create, inspect
from opsfeast.site import SiteConflict
from opsfeast.storage import initialize_data_root

try:
    import cryptography
except ImportError:
    cryptography = None


@unittest.skipUnless(cryptography, 'requires Web dependencies')
class TransferTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.enterContext(patch.object(Path, 'home', return_value=home))
        self.enterContext(patch.object(host_secrets, 'PROVIDER', 'private-file'))
        self.product = home / 'code'
        self.product.mkdir()
        data = home / 'data'
        initialize_data_root(self.product, data)
        create(self.product, data, name='main', expected_revision=inspect(self.product)['revision'])
        self.root = data / 'profiles/main'
        self.entry = self.root / 'hosts.yaml'
        self.include = self.root / 'hosts/group.yaml'
        self.entry.write_text("""# private comment
include: [hosts/group.yaml]
hosts:
  hop:
    connection: {hostname: hop.example, user: test}
    users: {test: {password: demo-one, sudo-password: 'false'}}
""")
        self.include.write_text("""groups:
  team:
    hosts:
      remote:
        connection: {hostname: remote.example, via: {host: hop}}
        users:
          joe: {password: demo-two, sudo-password: demo-three, vars: {su: {password: demo-four}}}
        vars: {sudo: {password: demo-five}}
""")

    def args(self):
        return self.product, 'main', host_conversion.preview(self.product, 'main')['revision']

    def apply(self, text, mode='replace', convert=True):
        args = (*self.args(), text, mode, convert)
        plan = transfer.import_yaml(*args)
        self.assertNotIn('demo-', json.dumps(plan))
        return transfer.import_yaml(*args, preview_id=plan['preview_id'])

    def test_grouped_exchange_and_redacted_reimport(self):
        before = self.entry.read_bytes(), self.include.read_bytes()
        full = transfer.export_yaml(*self.args(), True)
        self.assertNotIn('include:', full)
        self.assertNotIn('private comment', full)
        safe = transfer.export_yaml(*self.args(), False)
        self.assertNotIn('demo-', safe)
        self.assertIn("sudo-password: 'false'", safe)
        self.assertEqual(before, (self.entry.read_bytes(), self.include.read_bytes()))
        result = self.apply(full)
        self.assertEqual(result['converted'], 5)
        self.assertNotIn('demo-', self.entry.read_text())
        self.assertEqual(self.include.read_bytes(), before[1])
        self.assertEqual(yaml.safe_load(transfer.export_yaml(*self.args(), True)), yaml.safe_load(full))
        safe = transfer.export_yaml(*self.args(), False)
        self.assertNotIn('secret:', safe)
        updated = safe.replace('remote.example', 'different.example')
        with self.assertRaisesRegex(ConfigError, 'credential_destination_changed'):
            self.apply(updated)
        self.apply(safe.replace('remote:', 'remote:\n        label: changed'))
        restored = transfer.export_yaml(*self.args(), True)
        for i in ('one','two','three','four','five'):
            self.assertIn(f'demo-{i}', restored)

    def test_merge_and_replace(self):
        text = """hosts:
  hop: {connection: {hostname: hop.example, user: test}, label: updated, users: {test: {}}}
  new: {connection: {local: true}}
"""
        before = self.entry.read_bytes()
        receipt = self.apply(text, 'keep')
        self.assertEqual((self.root/'.host-settings-backups'/receipt['backup_id']/'original.yaml').read_bytes(), before)
        self.assertNotIn('updated', self.entry.read_text())
        self.assertIn('remote:', self.entry.read_text())
        self.apply(text, 'overwrite', False)
        self.assertIn('updated', self.entry.read_text())
        self.assertIn('demo-one', self.entry.read_text())
        self.apply(text, 'replace')
        self.assertNotIn('remote:', self.entry.read_text())
        self.assertNotIn('demo-one', self.entry.read_text())

    def test_invalid_inputs_and_stale_plans_never_write(self):
        before = self.entry.read_bytes()
        for text in ['include: [private.yaml]\nhosts: {}','hosts: {}\nhosts: {}',
                     'hosts: {x: &a {connection: {local: true}}, y: *a}',
                     'hosts: {x: {connection: {hostname: x, via: {host: missing}}}}',
                     'hosts: {x: {connection: {hostname: x}, users: {a: {password: {secret: "'+'a'*32+'/1"}}}}}']:
            with self.assertRaises(ConfigError):
                transfer.import_yaml(*self.args(), text, 'replace', True)
        args = self.args()
        text = 'hosts: {test: {connection: {local: true}}}'
        plan = transfer.import_yaml(*args, text, 'replace', True)
        for change in [(text+'\n', 'replace', True), (text, 'keep', True), (text, 'replace', False)]:
            with self.assertRaises(SiteConflict):
                transfer.import_yaml(*args, *change, preview_id=plan['preview_id'])
        self.include.write_text(self.include.read_text()+'\n')
        with self.assertRaises(SiteConflict):
            transfer.import_yaml(*args, text, 'replace', True, preview_id=plan['preview_id'])
        self.assertEqual(self.entry.read_bytes(), before)

    def test_key_failure_does_not_write_or_fall_back_to_plaintext(self):
        before = self.entry.read_bytes()
        with patch.object(host_secrets, 'save', side_effect=RuntimeError('private')):
            with self.assertRaisesRegex(ConfigError, 'secret_storage_failed'):
                self.apply(transfer.export_yaml(*self.args(), True))
        self.assertEqual(self.entry.read_bytes(), before)

    def test_replace_cleans_only_superseded_records(self):
        batch = self.apply(transfer.export_yaml(*self.args(), True))['backup_id']
        directory = self.root / '.opsfeast-secrets' / batch
        self.assertTrue((directory / '0').exists())
        result = self.apply('hosts: {local: {connection: {local: true}}}')
        self.assertEqual(result['secret_cleanup'], 'removed')
        self.assertEqual([p.name for p in directory.iterdir()], ['original'])
