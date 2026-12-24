import test from 'node:test';
import assert from 'node:assert/strict';
import {getMessages} from '../web/assets/i18n.mjs';
import {mountAgentGuide} from '../web/assets/agent-guide.mjs';

test('guide shares only the document origin and preserves manual copy', async t => {
  const handlers = {}, status = {}, copy = getMessages('zh-TW').agentGuide;
  const container = {
    querySelector: selector => selector === '[role="status"]' ? status : selector,
    querySelectorAll: () => ['url','setup','prompt','example','note','upload','download','webview'].map(key => ({
      dataset: {copy:key}, parentElement:{querySelector:()=>status}, addEventListener: (_, handler) => handlers[key] = handler
    }))
  };
  mountAgentGuide({querySelector:()=>container}, {copy, e:String, origin:'http://localhost:9123', search:'?guide=agent&tab=use'});
  const url = 'http://localhost:9123/api/v1/library/content?path=skills/opsfeast-external-agent/SKILL.md';
  const guide = 'http://localhost:9123/assets/agent.md';
  assert.ok(container.innerHTML.includes(`href="${url}"`));
  assert.deepEqual([...container.innerHTML.matchAll(/<h2>(.*?)<\/h2>/g)].map(match=>match[1]),
    [copy.setupTitle,copy.next]);
  const optional = container.innerHTML.indexOf(`<details><summary>${copy.send}</summary>`);
  assert.ok(optional > container.innerHTML.indexOf('data-copy="example"'));
  assert.ok(container.innerHTML.indexOf('data-copy="prompt"') > optional);
  assert.ok(container.innerHTML.includes(copy.limit));
  assert.ok(container.innerHTML.includes(`<details><summary>${copy.trouble}</summary><p>${copy.recovery}</p></details>`));
  let text, selected;
  t.after(() => {delete globalThis.window; delete globalThis.document; delete navigator.clipboard;});
  navigator.clipboard = {writeText: async value => {text = value;}};
  await handlers.url();
  assert.equal(text, url);
  await handlers.setup();
  assert.equal(text,copy.setupPrompt.replace('{url}', url));
  assert.match(text,/主動使用/);
  assert.match(text,/不提出申請/);
  assert.doesNotMatch(text,/\{url\}|127\.0\.0\.1|[?&]token=/);
  await handlers.prompt();
  assert.equal(text, copy.prompt.replace('{url}',url));
  assert.equal(status.textContent,copy.done);
  await handlers.example();
  assert.equal(text, copy.example.replace('{url}',guide));
  for (const key of ['upload','download','note','webview']) {
    assert.ok(container.innerHTML.includes(`data-copy="${key}"`));
    await handlers[key]();
    assert.equal(text, copy[key+'Example'].replace('{url}',key==='webview' ? 'http://localhost:9123/assets/webview.md' : guide));
  }
  delete navigator.clipboard;
  globalThis.document = {createRange:()=>({selectNodeContents:node=>{selected=node;}})};
  globalThis.window = {getSelection:()=>({removeAllRanges(){},addRange(){}})};
  for (const key of Object.keys(handlers)) {
    await handlers[key]();
    assert.equal(selected,`[data-sample="${key}"]`);
    assert.ok(container.innerHTML.includes(selected.slice(1,-1)));
    assert.equal(status.textContent,copy.manual);
  }
});

import {reviewPlan} from '../web/assets/agent-approval.mjs';
import {loginDestination} from '../web/assets/login-navigation.mjs';

test('review quotes submitted commands, withholds approval and retains scoped login', () => {
  const copy = getMessages('zh-TW').agentGuide;
  const data = {id:'00000000-0000-0000-0000-000000000001', state:'pending',
    plan:{client:'example', purpose:'check', host:'lab', commands:['echo <script>'], account:'root'}};
  const render = () => reviewPlan(data, copy, v=>String(v).replaceAll('<','&lt;'));
  assert.doesNotMatch(render(), /data-decision="approve"|<script>/);
  data.target = {profile:'lab',login:'ops',hostname:'test'};
  assert.match(render(), /data-confirm/);
  assert.deepEqual([...render().matchAll(/<option value="(\d+)"/g)].map(m=>Number(m[1])),
    [1800,3600,14400,28800,86400]);
  assert.match(render(), /value="28800" selected>8 小時/);
  assert.match(render(), /data-decision="approve"/);
  assert.match(render(), /echo &lt;script>/);
  data.state='approved';
  data.lease_seconds = 14400;
  assert.match(render(), /4 小時/);
  assert.doesNotMatch(render(), /data-lease/);
  assert.doesNotMatch(render(), /data-decision="approve"/);
  assert.match(render(), /data-decision="revoke"/);
  const dest='/docs?guide=agent&request='+data.id;
  assert.equal(loginDestination('?next='+encodeURIComponent(dest)),dest);
  assert.equal(loginDestination('?next='+encodeURIComponent(dest+'&other=1')),'/workspace');
});

test('overview, instructions, and review each show only their own content', async () => {
  const copy = getMessages('zh-TW').agentGuide;
  const render = async search => {
    const approval = {};
    const panel = {querySelector:()=>approval, querySelectorAll:()=>[]};
    const container = {querySelector:()=>panel};
    await mountAgentGuide(container, {copy, e:String, origin:'http://localhost:9123', search});
    return container.innerHTML + panel.innerHTML + (approval.innerHTML || '');
  };
  const overview = await render('?guide=agent');
  assert.match(overview,/aria-current="page">功能介紹/);
  assert.ok(overview.includes(copy.overview));
  assert.equal(copy.steps.length,4);
  for (const row of copy.steps) for (const part of row) assert.ok(overview.includes(part));
  assert.ok(overview.includes('href="/docs?guide=agent&tab=use"'));
  assert.doesNotMatch(overview,/data-copy|agent-approval|\/login\?/);
  const use = await render('?guide=agent&tab=use');
  assert.match(use,/data-copy="example"/);
  assert.doesNotMatch(use,/agent-services|agent-approval/);
  const dest = '/docs?guide=agent&tab=review';
  const review = await render(dest.slice(5));
  assert.match(review,/aria-current="page">審核與連線/);
  assert.doesNotMatch(review,/data-copy|agent-services/);
  assert.ok(review.includes(encodeURIComponent(dest)));
  assert.equal(loginDestination('?next='+encodeURIComponent(dest)),dest);
  const request = '/docs?guide=agent&request=00000000-0000-0000-0000-000000000001';
  assert.ok((await render(request.slice(5))).includes(encodeURIComponent(request)));
});

test('the administrator sends the chosen lease with the approved revision', async t => {
  const {mountApproval} = await import('../web/assets/agent-approval.mjs');
  const approve = {dataset:{decision:'approve'}}, confirm = {};
  const fields = {'[data-direct-note]':{checked:false}, '[data-broad]':{checked:false}, '[data-lease]':{value:'86400'}, '[data-confirm]':confirm,
    '[data-decision="approve"]':approve, '[data-refresh]':{}};
  const node = {querySelector:key=>fields[key], querySelectorAll:()=>[approve]};
  const original = globalThis.fetch;
  t.after(()=>{globalThis.fetch=original;});
  let body;
  const data = {state:'pending', target:{revision:'r1'}, plan:{commands:['hostname']}};
  globalThis.fetch = async (path, init) => {
    if(init) body=JSON.parse(init.body);
    return {ok:true,json:async()=>data};
  };
  await mountApproval(node,{copy:getMessages('zh-TW').agentGuide,e:String,authenticated:true,
    search:'?request=00000000-0000-0000-0000-000000000001'});
  assert.equal(approve.disabled,true);
  confirm.onchange({target:{checked:true}});
  assert.equal(approve.disabled,false);
  await approve.onclick();
  assert.deepEqual(body,{op:'approve',revision:'r1',lease_seconds:86400,broad:false,direct_note:false});
  fields['[data-broad]'].checked=true;
  await approve.onclick();
  assert.equal(body.broad,true);
  assert.equal(body.direct_note,false);
  fields['[data-direct-note]'].checked=true;
  fields['[data-broad]'].checked=false;
  await approve.onclick();
  assert.equal(body.direct_note,true);
  assert.equal(body.broad,false);
});

test('review distinguishes a new record, continuation and unavailable history', () => {
  const copy = getMessages('zh-TW').agentGuide;
  const session_id = '00000000-0000-0000-0000-000000000002';
  const data = {session_id, state:'pending', plan:{commands:['hostname']}, target:{}};
  const render = () => reviewPlan(data, copy, String);
  assert.ok(render().includes(copy.newSession));
  assert.ok(render().includes(session_id));
  assert.ok(!render().includes('/history'));
  data.plan.session_id = session_id;
  assert.ok(render().includes(copy.resumeSession));
  assert.ok(render().includes('/console/'+session_id+'/history'));
  data.target = null;
  data.review_issue = 'external_task_busy';
  assert.ok(render().includes(copy.sessionBusy));
  assert.doesNotMatch(render(), /data-decision="approve"|\/history/);
  data.review_issue = 'external_task_unavailable';
  assert.ok(render().includes(copy.sessionUnavailable));
});

test('broad approval is opt-in and remains revocable after the shell closes', () => {
  const copy = getMessages('zh-TW').agentGuide;
  const data = {state:'pending', target:{}, plan:{commands:['hostname']}};
  const render = () => reviewPlan(data, copy, String);
  assert.ok(render().includes('type="checkbox" data-broad>'));
  assert.ok(render().includes(copy.broadWarning));
  data.state = 'closed';
  data.broad_active = true;
  assert.ok(render().includes(copy.revokeBroad));
  assert.doesNotMatch(render(), /data-broad/);
  data.auto_approved = true;
  assert.ok(render().includes(copy.automatic));
  data.broad_active = false;
  assert.doesNotMatch(render(), /data-decision="revoke"/);
});

test('note drafts use text fields, with separate decisions and no injected HTML', () => {
  const c = getMessages('zh-TW').agentGuide;
  const data = {state:'pending', target:{profile:'lab'}, plan:{commands:[],host:'test'}};
  const render = () => reviewPlan(data,c,String);
  assert.ok(render().includes('type="checkbox" data-direct-note>'));
  assert.match(render(), /允許直接寫入主機紀錄/);
  Object.assign(data,{state:'closed',note_state:'pending',draft:{title:'<img>',content:'</textarea><script>'}});
  assert.doesNotMatch(render(), /<img>|<script>|data-direct-note/);
  assert.match(render(), /data-decision="save_note"/);
  assert.match(render(), /data-decision="reject_note"/);
});

test('administrator reviews plain text and sends edits only to the review endpoint', async t => {
  const {mountApproval} = await import('../web/assets/agent-approval.mjs');
  const id = '00000000-0000-0000-0000-000000000001';
  const data = {state:'closed', target:{profile:'lab'}, plan:{commands:[],host:'test'},
    note_state:'pending', draft:{title:'Title',content:'<script>untrusted</script>'}};
  const fields = {'[data-note-title]':{}, '[data-note-content]':{}, '[data-refresh]':{}};
  const button = {dataset:{decision:'save_note'}};
  const node = {querySelector:key=>fields[key],querySelectorAll:()=>[button]};
  const original = globalThis.fetch;
  t.after(()=>{globalThis.fetch=original;});
  let payload;
  globalThis.fetch = async (path, init) => {
    assert.equal(path, '/api/v1/agent/consoles/'+id+'/review');
    if (init) {
      assert.equal(init.headers['X-OpsFeast-Review'],'1');
      payload = JSON.parse(init.body);
    }
    return {ok:true,json:async()=>data};
  };
  await mountApproval(node,{copy:getMessages('zh-TW').agentGuide,e:String,authenticated:true,search:'?request='+id});
  assert.equal(fields['[data-note-content]'].value,data.draft.content);
  fields['[data-note-content]'].value = 'Checked';
  await button.onclick();
  assert.deepEqual(payload,{op:'save_note',title:'Title',content:'Checked'});
});

test('file review shows exact scope, escapes paths and excludes broad approval', () => {
  const c = getMessages('zh-TW').agentGuide;
  for (const direction of ['upload','download']) {
    const transfer = {direction, path:'/a/<script>', ...(direction === 'upload'
      ? {size:0,sha256:'a'.repeat(64)} : {max_bytes:123})};
    const html = reviewPlan({id:'example',state:'pending',target:{profile:'lab',login:'ops',hostname:'test'},
      plan:{client:'agent',purpose:'copy',host:'lab',account:'login',transfer}}, c,
      v=>String(v).replaceAll('<','&lt;'));
    assert.ok(html.includes(c[direction]) && html.includes(c.fileConfirm));
    assert.match(html, /&lt;script>/);
    assert.doesNotMatch(html, /data-broad|<script>/);
    assert.match(html, direction === 'upload' ? /0 bytes/ : /123 bytes/);
    if (direction === 'upload') assert.ok(html.includes(transfer.sha256));
  }
});

test('review list and details label and escape the applicant purpose', async t => {
  const {mountApproval} = await import('../web/assets/agent-approval.mjs');
  const copy = getMessages('zh-TW').agentGuide;
  const e = value => String(value).replaceAll('<','&lt;');
  const row = {id:'example', state:'pending', client:'Agent', requester:{agent:'<Agent>', project:'Lab', source_ip:'127.0.0.1'}, purpose:'確認備份空間 <script>'};
  const original = globalThis.fetch;
  t.after(()=>{globalThis.fetch=original;});
  globalThis.fetch = async () => ({ok:true, json:async()=>({requests:[row]})});
  const node = {querySelector:()=>({})};
  await mountApproval(node, {copy, e, authenticated:true, search:'?tab=review'});
  const detail = reviewPlan({...row,plan:{...row,commands:['df'],host:'test'}},copy,e);
  for (const html of [node.innerHTML, detail]) {
    assert.match(html,/&lt;Agent>/);
    assert.match(html,/專案.*Lab/);
    assert.match(html,/來源 IP.*127\.0\.0\.1/);
    assert.match(html,/申請目的.*確認備份空間 &lt;script>/);
    assert.doesNotMatch(html,/<script>/);
  }
});

test('review explains a repeat request without implying that files inherit broad approval',()=>{
  const c=getMessages('zh-TW').agentGuide;
  const data={plan:{client:'Agent',commands:['true']},state:'pending'};
  assert.match(reviewPlan({...data,review_reason:'missing_task_credential'},c,String),/--resume/);
  assert.match(reviewPlan({...data,review_reason:'file_review_required'},c,String),/檔案傳輸需要個別審查/);
  assert.doesNotMatch(reviewPlan(data,c,String),/--resume/);
});

test('only an exact WebView review path survives login', () => {
  const path='/webviews/12345678-1234-1234-1234-123456789abc';
  const after=target=>loginDestination('?next='+encodeURIComponent(target));
  assert.equal(after(path),path);
  for(const bad of ['//example.invalid'+path,path+'?approve=1',path+'/review',path+'#token'])
    assert.equal(after(bad),'/workspace');
});
