import test from 'node:test';
import assert from 'node:assert/strict';
import {accountPatch,accountRows,mountHostAccounts} from '../web/assets/host-accounts.mjs';
import {uiIcon} from '../web/assets/ui-icons.mjs';
import l from '../web/assets/locales/host-management-zh-TW.mjs';
const e=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
class Element {
  innerHTML='';textContent='';value='';nodes={};disabled=false;checked=false;open=false;dataset={};
  querySelector(selector){return this.nodes[selector]??=new Element();}
  querySelectorAll(selector){
    const attr=selector.slice(1,-1),camel=attr.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase());
    return [...this.querySelector('#account-list').innerHTML.matchAll(new RegExp(attr+'="([^"]*)"','g'))].map(match=>{
      const button=new Element();button.dataset[camel]=match[1];this.nodes[selector+':'+match[1]]=button;return button;
    });
  }
  replaceChildren(){this.innerHTML='';}
  focus(){this.focused=true;}
  showModal(){this.open=true;}
  close(){this.open=false;}
}
function fixture(request,inventory=async()=>({rows:[],available:[],revision:"rev1"})){
  const root=new Element(),revisions=[];
  mountHostAccounts(root,{profile:'prod&qa',host:{host_id:'web-01',login_user:'login',users:[{name:'operator',sudo:true,has_password:true}]},l,e,request:(path,options)=>path.endsWith('/secrets/list')?inventory():request(path,options),getRevision:()=>revisions.at(-1)||'rev1',onSaved:value=>revisions.push(value)});
  return {root,revisions,$:id=>root.querySelector('#'+id)};
}
test('account changes are narrow and escaped rows keep names as inert data',()=>{
  assert.deepEqual(accountPatch('__proto__',false),{users:{['__proto__']:{sudo:false}}});
  assert.deepEqual(accountPatch('operator',true,{remove:true}),{users:{operator:null}});
  const html=accountRows([{name:'<img src=x>',sudo:false}],{l,e});
  assert.doesNotMatch(html,/<img/);assert.match(html,/&lt;img src=x&gt;/);assert.match(html,/scope="row"/);
  assert.match(html,/停用/);
});
test('add defaults sudo off, updates revision and exposes no secret fields',async()=>{
  const requests=[];
  const {root,revisions,$}=fixture(async(path,options)=>{requests.push([path,JSON.parse(options.body)]);return {configuration_changed:true,revision:'rev2'};});
  $('account-add').onclick();assert.equal($('account-dialog').open,true);assert.equal($('account-sudo').checked,false);
  $('account-name').value='auditor';await $('account-form').onsubmit({preventDefault(){}});
  assert.deepEqual(requests,[['/api/v1/hosts',{profile:'prod&qa',host_id:'web-01',expected_revision:'rev1',changes:{users:{auditor:{sudo:false}}}}]]);
  assert.deepEqual(revisions,['rev2']);assert.equal($('account-dialog').open,false);
  assert.match($('account-list').innerHTML,/auditor/);assert.equal($('account-add').focused,true);
  assert.doesNotMatch(root.innerHTML,/type="password"/);
});
test('editing keeps account name fixed and removal requires the dialog submit',async()=>{
  const bodies=[];
  const {root,$}=fixture(async(_,options)=>{bodies.push(JSON.parse(options.body));return {configuration_changed:true,revision:'rev'+(bodies.length+1)};});
  root.nodes['[data-account-edit]:operator'].onclick();assert.equal($('account-name').readOnly,true);
  $('account-sudo').checked=false;await $('account-form').onsubmit({preventDefault(){}});
  assert.deepEqual(bodies[0].changes,{users:{operator:{sudo:false}}});
  root.nodes['[data-account-remove]:operator'].onclick();assert.equal(bodies.length,1);assert.equal($('account-sudo-field').hidden,true);assert.equal($('account-secret-hint').hidden,true);assert.equal($('account-cancel').focused,true);
  await $('account-form').onsubmit({preventDefault(){}});
  assert.equal(bodies[1].expected_revision,'rev2');assert.deepEqual(bodies[1].changes,{users:{operator:null}});
  assert.match($('account-list').innerHTML,/尚未宣告/);
});
test('conflicts keep the draft and displayed accounts; duplicate additions never send',async()=>{
  let calls=0;
  const {root,revisions,$}=fixture(async()=>{calls++;const error=new Error();error.code='revision_conflict';throw error;});
  $('account-add').onclick();$('account-name').value='operator';await $('account-form').onsubmit({preventDefault(){}});assert.equal(calls,0);
  $('account-name').value='auditor';await $('account-form').onsubmit({preventDefault(){}});
  assert.equal(calls,1);assert.equal($('account-dialog').open,true);assert.equal($('account-name').value,'auditor');
  assert.match($('account-error').textContent,/其他人更新/);assert.equal($('account-error').focused,true);
  assert.doesNotMatch($('account-list').innerHTML,/auditor/);assert.deepEqual(revisions,[]);
  assert.equal($('account-save').disabled,false);
});
test('navigation SVGs are decorative and unknown names cannot inject markup',()=>{
  for(const name of ['home','hosts','recipes','work','logs','apps','settings','learn','docs','skills']){
    const svg=uiIcon(name);assert.match(svg,/aria-hidden="true"/);assert.match(svg,/focusable="false"/);assert.doesNotMatch(svg,/<script|onload|<image|<use/);
  }
  assert.throws(()=>uiIcon('<script>'),/unknown_ui_icon/);
});

test('forget is opt-in on existing credentials only, with SSH key guidance',async()=>{
  const sent=[];
  const {root,$}=fixture(async(_,options)=>{
    sent.push(JSON.parse(options.body).changes);
    return {configuration_changed:true,revision:'rev2',secret_cleanup:'unconfirmed'};
  });
  assert.match(root.innerHTML,/不儲存密碼.*SSH 金鑰/s);
  $('account-add').onclick();
  assert.equal($('account-forget-field').hidden,true);
  root.nodes['[data-account-edit]:operator'].onclick();
  assert.equal($('account-forget-field').hidden,false);
  assert.equal($('account-forget').checked,false);
  $('account-forget').checked=true;
  $('account-cancel').onclick();
  root.nodes['[data-account-edit]:operator'].onclick();
  assert.equal($('account-forget').checked,false);
  $('account-forget').checked=true;
  await $('account-form').onsubmit({preventDefault(){}});
  assert.deepEqual(sent,[{users:{operator:{sudo:true,forget_password:true}}}]);
  assert.match($('account-status').textContent,/清理/);
  root.nodes['[data-account-edit]:operator'].onclick();
  assert.equal($('account-forget-field').hidden,true);
});

test('account passwords show only matching bindings, distinguish missing and shared records and reject stale scope',async()=>{
  const row={host:'web-01',user:'operator',field:'password',source:'hosts.yaml',uses:1};
  let state={revision:'rev1',rows:[row,{...row,user:'other'},{...row,host:'other'}],available:[]};
  const {root,$}=fixture(()=>assert.fail('no credential request'),async()=>state);
  const open=async()=>{
    root.nodes['[data-account-edit]:operator'].onclick();
    await new Promise(resolve=>setImmediate(resolve));
    return $('account-password-actions').innerHTML;
  };
  const first=await open();
  assert.equal(first.match(/data-operation="reveal"/g).length,1);
  assert.match(first,/data-operation="update"/);
  state.rows=[{...row,uses:2}];
  assert.doesNotMatch(await open(),/data-operation="update"/);
  state.rows=[];
  assert.match(await open(),/轉換明文密碼/);
  state.available=[row];
  assert.match(await open(),/data-operation="add"/);
  state.revision='other';
  assert.equal(await open(),'');
  assert.equal($('account-password-status').textContent,l.errors.revision_conflict);
});

function checkFooter($,dirty){
  assert.equal($('account-save').hidden,!dirty);
  if(dirty)assert.equal($('account-save').textContent,'儲存變更');
  assert.equal($('account-cancel').textContent,dirty?'取消':'關閉');
}

test('restoring both original choices leaves only Close and prevents implicit submission',async()=>{
  let writes=0;
  const {root,$}=fixture(async()=>{writes++;});
  root.nodes['[data-account-edit]:operator'].onclick();
  checkFooter($,false);
  $('account-sudo').checked=false;$('account-sudo').onchange();
  checkFooter($,true);
  $('account-forget').checked=true;$('account-forget').onchange();
  $('account-sudo').checked=true;$('account-sudo').onchange();
  checkFooter($,true);
  $('account-forget').checked=false;$('account-keep').onchange();
  checkFooter($,false);
  await $('account-form').onsubmit({preventDefault(){}});
  assert.equal(writes,0);
  $('account-cancel').onclick();
  assert.equal($('account-dialog').open,false);
  $('account-add').onclick();
  assert.equal($('account-save').hidden,false);
  assert.equal($('account-cancel').textContent,'取消');
});

for(const scenario of ['clean','pending','refresh failure','concurrent edit','add'])test('password save: '+scenario,async t=>{
  const dirty=scenario==='pending'||scenario==='refresh failure'||scenario==='concurrent edit';
  const operation=scenario==='add'?'add':'update';
  const old={window:globalThis.window,document:globalThis.document};
  t.after(()=>Object.assign(globalThis,old));
  globalThis.window=globalThis.document={addEventListener(){}};
  const row={host:'web-01',user:'operator',field:'password',source:'hosts.yaml',uses:1};
  let revision='rev1';
  const calls=[];
  const {root,$,revisions}=fixture(async(path,options)=>{
    if(path.startsWith('/api/v1/hosts?')){
      if(scenario==='refresh failure')throw new Error('offline');
      return {revision,hosts:[{host_id:'web-01',users:[{name:'operator',sudo:scenario!=='concurrent edit'}]}]};
    }
    calls.push([path,JSON.parse(options.body)]);
    if(path.endsWith('/'+operation)){
      revision='rev2';
      return {previous_record:scenario==='refresh failure'?'unconfirmed':'removed'};
    }
    return {configuration_changed:true,revision:'rev3'};
  },async()=>operation==='add'&&revision==='rev1'?
    {revision,rows:[],available:[row]}:{revision,rows:[row],available:[]});
  root.nodes['[data-account-edit]:operator'].onclick();
  await new Promise(resolve=>setImmediate(resolve));
  if(dirty){$('account-sudo').checked=false;$('account-sudo').onchange();}
  const form=root.querySelector('.secret-dialog').querySelector('form');
  form.elements={admin:{value:'demo-admin'},value1:{value:'demo-new'},value2:{value:'demo-new'}};
  $('account-password-actions').onclick({target:{closest:()=>({dataset:{credential:'0',operation}})}});
  await form.onsubmit({preventDefault(){}});
  assert.deepEqual(calls[0],['/api/v1/secrets/'+operation,{profile:'prod&qa',expected_revision:'rev1',host:'web-01',user:'operator',field:'password',password:'demo-new',admin_password:'demo-admin'}]);
  assert.equal($('account-dialog').open,true);
  checkFooter($,dirty);
  if(scenario==='refresh failure'||scenario==='concurrent edit'){
    const status=$('account-password-status').textContent;
    assert.ok(status.includes(l.passwordRefreshFailed));
    if(scenario==='refresh failure')assert.ok(status.includes(l.cleanupWarning));
    assert.deepEqual(revisions,[]);
    assert.equal($('account-password-actions').innerHTML,'');
    return;
  }
  assert.deepEqual(revisions,['rev2']);
  assert.match($('account-password-actions').innerHTML,/data-operation="update"/);
  assert.equal($('account-password-status').textContent,'密碼已儲存');
  if(!dirty){$('account-cancel').onclick();assert.equal(calls.length,1);return;}
  await $('account-form').onsubmit({preventDefault(){}});
  assert.deepEqual(calls[1],['/api/v1/hosts',{profile:'prod&qa',host_id:'web-01',expected_revision:'rev2',changes:{users:{operator:{sudo:false}}}}]);
});

test('storage choices show only the selected login controls and leave privilege passwords accessible',async()=>{
  const login={host:'web-01',user:'operator',field:'password',uses:1};
  const {root,$}=fixture(()=>assert.fail('switching choices cannot write'),async()=>({
    revision:'rev1',rows:[login,{...login,field:'sudo-password'}],available:[]
  }));
  root.nodes['[data-account-edit]:operator'].onclick();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(root.innerHTML.match(/type="radio" name="storage"/g).length,2);
  for(const forget of [false,true,false]){
    $('account-keep').checked=!forget;
    $('account-forget').checked=forget;
    $(forget?'account-forget':'account-keep').onchange();
    checkFooter($,forget);
    assert.equal($('account-keep-body').hidden,forget);
    assert.equal($('account-forget-hint').hidden,!forget);
    assert.equal($('account-privileges').hidden,false);
    assert.match($('account-privileges').innerHTML,/權限提升密碼/);
  }
});

test('saved account tests follow login identity, sudo policy and host enablement',()=>{
  const users=[{name:'login',sudo:true},{name:'operator',sudo:true},{name:'limited',sudo:false}];
  const host={enabled:true,login_user:'login'};
  const html=accountRows(users,{host,l,e});
  assert.doesNotMatch(html,/data-account-test="su" data-user="login"/);
  assert.match(html,/data-account-test="sudo" data-user="login"/);
  assert.match(html,/data-account-test="su" data-user="limited"/);
  assert.doesNotMatch(html,/data-account-test="sudo" data-user="limited"/);
  assert.match(html,/測試 su → sudo · operator/);
  host.enabled=false;
  assert.doesNotMatch(accountRows(users,{host,l,e}),/data-account-test/);
});
