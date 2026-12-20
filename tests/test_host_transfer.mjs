import test from 'node:test';
import assert from 'node:assert/strict';
import {transferMenu,previewMarkup} from '../web/assets/host-transfer.mjs';

test('host exchange distinguishes safe and plaintext download from import',()=>{
  assert.deepEqual([...transferMenu.matchAll(/data-transfer="(.*?)"/g)].map(m=>m[1]),['redacted','plaintext','import']);
  assert.ok(transferMenu.includes('含明文密碼'));
});
test('preview escapes identifiers and warns about password loss, shared settings and includes',()=>{
  const plan={added:['<unsafe>'],removed:['old'],updated:[],conflicts:['same'],unchanged:2,
    retained:1,plaintext:3,converted:0,sources:2,shared_changed:true,removed_credentials:1};
  const html=previewMarkup(plan,s=>s.replaceAll('<','&lt;').replaceAll('>','&gt;'));
  assert.doesNotMatch(html,/<unsafe>/);
  for(const text of ['&lt;unsafe&gt;','移除主機','同名主機','將移除 1 筆','明文寫入','舊引用檔','Recipe 來源'])assert.ok(html.includes(text));
});
