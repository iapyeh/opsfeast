import test from 'node:test';
import assert from 'node:assert/strict';
import {getMessages} from '../web/assets/i18n.mjs';
import {mountAgentGuide} from '../web/assets/agent-guide.mjs';

test('guide shares only the document origin and preserves manual copy', async t => {
  const handlers = {}, status = {}, copy = getMessages('zh-TW').agentGuide;
  const container = {
    querySelector: selector => selector === '[role="status"]' ? status : selector,
    querySelectorAll: () => ['url','prompt','example'].map(key => ({
      dataset: {copy:key}, parentElement:{querySelector:()=>status}, addEventListener: (_, handler) => handlers[key] = handler
    }))
  };
  mountAgentGuide({querySelector:()=>container}, {copy, e:String, origin:'http://localhost:9123', search:'?guide=agent&tab=use'});
  const url = 'http://localhost:9123/assets/agent.md';
  assert.ok(container.innerHTML.includes(`href="${url}"`));
  assert.deepEqual([...container.innerHTML.matchAll(/<h2>(.*?)<\/h2>/g)].map(match=>match[1]),
    [copy.next]);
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
  await handlers.prompt();
  assert.equal(text, copy.prompt.replace('{url}',url));
  assert.equal(status.textContent,copy.done);
  await handlers.example();
  assert.equal(text, copy.example.replace('{url}',url));
  delete navigator.clipboard;
  globalThis.document = {createRange:()=>({selectNodeContents:node=>{selected=node;}})};
  globalThis.window = {getSelection:()=>({removeAllRanges(){},addRange(){}})};
  await handlers.prompt();
  assert.equal(selected,'.agent-check');
  await handlers.example();
  assert.equal(selected,'.agent-example');
  assert.equal(status.textContent,copy.manual);
  await handlers.url();
  assert.equal(selected,'.agent-prompt a');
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
  assert.match(render(), /data-decision="approve"/);
  assert.match(render(), /echo &lt;script>/);
  data.state='approved';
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
  assert.doesNotMatch(overview,/data-copy|agent-approval|\/login\?/);
  const use = await render('?guide=agent&tab=use');
  assert.match(use,/data-copy="example"/);
  assert.doesNotMatch(use,/agent-steps|agent-approval/);
  const dest = '/docs?guide=agent&tab=review';
  const review = await render(dest.slice(5));
  assert.match(review,/aria-current="page">審核與連線/);
  assert.doesNotMatch(review,/data-copy|agent-steps/);
  assert.ok(review.includes(encodeURIComponent(dest)));
  assert.equal(loginDestination('?next='+encodeURIComponent(dest)),dest);
  const request = '/docs?guide=agent&request=00000000-0000-0000-0000-000000000001';
  assert.ok((await render(request.slice(5))).includes(encodeURIComponent(request)));
});
