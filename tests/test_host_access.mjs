import {test} from 'node:test';
import assert from 'node:assert/strict';
import {selectAccessHosts,accessDetails} from '../web/assets/host-access.mjs';
test('all, group and explicit checkboxes omit disabled hosts',()=>{
  const hosts=['a','b','c'].map((host_id,i)=>({host_id,enabled:i!==2,groups:i===0?['db']:['web']}));
  const select=mode=>selectAccessHosts(hosts,mode,'web',new Set(['a','c'])).map(h=>h.host_id);
  assert.deepEqual(select('all'),['a','b']);
  assert.deepEqual(select('group'),['b']);
  assert.deepEqual(select('manual'),['a']);
  assert.deepEqual(select('unknown'),[]);
});
test('failed, disabled and skipped steps stay distinct and escaped',()=>{
  const html=accessDetails({host:'<host>',tests:[{test:'su',user:'<x>',status:'failed',reason_code:'missing_su_password'},
    {test:'sudo',user:'svc',status:'skipped',reason_code:'sudo_disabled'},
    {test:'sudo',user:'svc',status:'skipped',reason_code:'su_failed'}]},v=>v.replaceAll('<','&lt;'));
  assert.doesNotMatch(html,/<host>|<x>/);
  for(const word of ['缺少 su 密碼','停用','略過','失敗'])assert.ok(html.includes(word));
});
