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
  assert.match(renderSecrets(rows,escape,'ALICE'),/data-action="copy"/);
});

test('a reveal expires and hiding the tab invalidates a delayed response',async t=>{
  const nodes=new Map(),events={};
  const element=key=>{
    if(!nodes.has(key))nodes.set(key,{querySelector:element,focus(){},showModal(){this.open=true;},
      replaceChildren(){element('pre').textContent='';},close(){this.open=false;},elements:{admin:{value:''}}});
    return nodes.get(key);
  };
  const browser={hidden:false,addEventListener:(name,fn)=>{events[name]=fn;}};
  const old={window:globalThis.window,document:globalThis.document,setTimeout:globalThis.setTimeout};
  t.after(()=>Object.assign(globalThis,old));
  let timeout,delay,resolve;
  globalThis.window=globalThis.document=browser;
  globalThis.setTimeout=(fn,ms)=>{timeout=fn;delay=ms;};
  const request=async(path,options)=>{
    if(path.endsWith('/list'))return {rows:[row],available:[],revision:'version'};
    assert.equal(path,'/api/v1/secrets/reveal');
    assert.equal(JSON.parse(options.body).admin_password,'test-admin');
    assert.equal(options.cache,'no-store');
    return new Promise(done=>{resolve=done;});
  };
  await mountSecrets(element('root'),{profile:'main',e:escape,request,setBreadcrumb(){}});
  assert.doesNotMatch(element('root').innerHTML,/host-eyebrow|>main</);
  const show=()=>{
    element('tbody').onclick({target:{closest:()=>({dataset:{action:'reveal',secret:'0'}})}});
    assert.match(element('dialog').innerHTML,/Profile：main/);
    element('form').elements.admin.value='test-admin';
    return element('form').onsubmit({preventDefault(){}});
  };
  let pending=show();
  resolve({password:'synthetic-private'});
  await pending;
  assert.equal(element('pre').textContent,'synthetic-private');
  assert.equal(delay,30000);
  timeout();
  assert.equal(element('pre').textContent,'');
  pending=show();
  browser.hidden=true;
  events.visibilitychange();
  resolve({password:'synthetic-private'});
  await pending;
  assert.equal(element('pre').textContent,'');
});
