import test from 'node:test';
import assert from 'node:assert/strict';
import {renderSecrets,mountSecrets} from '../web/assets/secrets.mjs';

const row={host:'front<end>',user:'alice',field:'password',reference:'ref/0',source:'hosts.yaml',uses:1};
const escape=value=>value.replaceAll('<','&lt;').replaceAll('>','&gt;');

test('list shows escaped bindings, filters by source, and never renders values',()=>{
  const rows=[{...row,password:'synthetic-sensitive'}];
  const html=renderSecrets(rows,escape,'YAML',[{...row,state:'unavailable'}]);
  assert.match(html,/front&lt;end&gt;/);
  assert.match(html,/無法解密/);
  assert.doesNotMatch(html,/synthetic-sensitive/);
  assert.equal(renderSecrets(rows,escape,'absent'),'');
  assert.match(renderSecrets(rows,escape,'ALICE'),/data-action="reveal"/);
});

test('host groups keep original action targets across interleaving and filtering',()=>{
  const rows=[row,{...row,host:'other'},{...row,user:'bob'}];
  const html=renderSecrets(rows,escape);
  assert.equal(html.match(/<tbody>/g).length,2);
  assert.equal(html.match(/>front&lt;end&gt;<\/th>/g).length,1);
  assert.match(html,/scope="rowgroup".*alice.*bob.*data-secret="2".*<\/tbody><tbody>.*other.*data-secret="1"/s);
  const filtered=renderSecrets(rows,escape,'bob');
  assert.doesNotMatch(filtered,/other|alice/);
  assert.match(filtered,/front&lt;end&gt;.*data-secret="2" data-action="update".*>修改</s);
});

test('source and shared references appear only when relevant',()=>{
  const html=renderSecrets([row],escape);
  assert.doesNotMatch(html,/hosts.yaml|處共用|尚未檢查|••••/);
  assert.doesNotMatch(html,/Secret ID|ref\/0|password|複製|data-action="copy"/);
  assert.equal(renderSecrets([row],escape,'ref/0'),html);
  const duplicate=renderSecrets([row,{...row,field:'sudo-password'}],escape);
  assert.match(duplicate,/<small>帳號密碼<\/small>/);
  assert.match(duplicate,/<small>權限提升密碼<\/small>/);
  assert.doesNotMatch(duplicate,/sudo|password/);
  const shared=renderSecrets([{...row,source:'hosts/<other>.yaml',uses:2}],escape);
  assert.match(shared,/hosts\/&lt;other&gt;.yaml/);
  assert.match(shared,/2 處共用/);
  assert.match(shared,/data-action="update" disabled/);
  assert.doesNotMatch(html+shared,/data-action="delete"|刪除已存密碼/);
});

test('a reveal expires and hiding the tab invalidates a delayed response',async t=>{
  const writes=[];
  const original=Object.getOwnPropertyDescriptor(globalThis,'navigator');
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{clipboard:{async writeText(text){
    writes.push(text);
    if(writes.length===1)throw Error('denied');
  }}}});
  t.after(()=>{if(original)Object.defineProperty(globalThis,'navigator',original);else delete globalThis.navigator;});
  const nodes=new Map(),events={};
  const element=key=>{
    if(!nodes.has(key))nodes.set(key,{querySelector:element,focus(){},showModal(){this.open=true;},
      replaceChildren(){element('pre').textContent='';},close(){this.open=false;},elements:{admin:{value:''}}});
    return nodes.get(key);
  };
  const browser={hidden:false,addEventListener:(name,fn)=>{events[name]=fn;}};
  const old={window:globalThis.window,document:globalThis.document,setTimeout:globalThis.setTimeout};
  t.after(()=>Object.assign(globalThis,old));
  let timeout,delay,resolve,failed=true;
  globalThis.window=globalThis.document=browser;
  globalThis.setTimeout=(fn,ms)=>{timeout=fn;delay=ms;};
  const request=async(path,options)=>{
    if(path.endsWith('/list'))return {rows:[row],available:[],revision:'version'};
    if(path.endsWith('/check'))return {checks:[{...row,state:failed?'unavailable':'verified'}]};
    assert.equal(path,'/api/v1/secrets/reveal');
    assert.equal(JSON.parse(options.body).admin_password,'test-admin');
    assert.equal(options.cache,'no-store');
    return new Promise(done=>{resolve=done;});
  };
  await mountSecrets(element('root'),{profile:'main',e:escape,request,setBreadcrumb(){}});
  assert.doesNotMatch(element('root').innerHTML,/host-eyebrow|>main</);
  assert.doesNotMatch(element('root').innerHTML,/來源 \/ 引用|<th>密碼<\/th>/);
  assert.match(element('root').innerHTML,/檢查完整性.*不會連線.*檢查全部密碼.*<\/section>.*secret-list/s);
  assert.match(element('table').innerHTML,/<th scope="col">帳號<\/th><th scope="col">操作<\/th>/);
  assert.doesNotMatch(element('root').innerHTML,/用途|secret-copy/);
  const check=async()=>{
    element('#secret-check').onclick();
    await element('form').onsubmit({preventDefault(){}});
    element('button[type=submit]').disabled=false;
  };
  element('#secret-search').value='missing';
  await check();
  assert.equal(element('#secret-search').value,'');
  assert.match(element('#secret-result').textContent,/1 筆無法解密/);
  assert.match(element('table').innerHTML,/無法解密/);
  const show=()=>{
    element('table').onclick({target:{closest:()=>({dataset:{action:'reveal',secret:'0'}})}});
    assert.match(element('dialog').innerHTML,/Profile：main/);
    element('form').elements.admin.value='test-admin';
    return element('form').onsubmit({preventDefault(){}});
  };
  let pending=show();
  resolve({password:'synthetic-private'});
  await pending;
  assert.equal(element('pre').textContent,'synthetic-private');
  assert.doesNotMatch(element('table').innerHTML,/無法解密/);
  assert.equal(element('#secret-result').textContent,'');
  assert.equal(delay,30000);
  assert.deepEqual(writes,[]);
  assert.match(element('dialog').innerHTML,/id="secret-copy">複製/);
  const copy=element('#secret-copy').onclick;
  await copy();
  assert.match(element('#secret-copy-status').textContent,/無法寫入/);
  await copy();
  assert.match(element('#secret-copy-status').textContent,/已複製/);
  timeout();
  await copy();
  assert.deepEqual(writes,['synthetic-private','synthetic-private']);
  assert.equal(element('pre').textContent,'');
  failed=false;
  element('button[type=submit]').disabled=false;
  await check();
  assert.match(element('#secret-result').textContent,/1 筆密碼皆可正常解密/);
  pending=show();
  browser.hidden=true;
  events.visibilitychange();
  resolve({password:'synthetic-private'});
  await pending;
  assert.equal(element('pre').textContent,'');
});
