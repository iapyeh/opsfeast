import test from 'node:test';
import assert from 'node:assert/strict';
import {mountVersions} from '../web/assets/updates.mjs';
import {readFileSync, existsSync} from 'node:fs';
import {renderData, mountWorkspace, workspaceUrl, renderDiagnosis, renderActivitySummary, mountSidebarToggle} from '../web/assets/workspace.mjs';
const e=value=>String(value).replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const options={e,profile:'fixture&profile'};
class Element {
  innerHTML='';textContent='';value='';events={};nodes={};
  querySelector(selector){
    if(selector==='#workspace-more'&&!this.innerHTML.includes('id="workspace-more"'))return null;
    return this.nodes[selector]??=new Element();
  }
  querySelectorAll(){return [];}
  addEventListener(name,handler){this.events[name]=handler;}
  insertAdjacentHTML(_,html){this.innerHTML+=html;}
}
test('sidebar toggle updates its accessible state and persists across mounts',()=>{
  const labels={expandSidebar:'Expand sidebar',collapseSidebar:'Collapse sidebar'};
  const preference=new Map();
  const storage={getItem:key=>preference.get(key),setItem:(key,value)=>preference.set(key,value)};
  const sidebar={toggleAttribute:(name,enabled)=>{sidebar[name]=enabled;}};
  const control=()=>Object.assign(new Element(),{setAttribute(name,value){this[name]=value;}});
  const first=control();
  mountSidebarToggle(sidebar,first,{storage,labels});
  assert.equal(first['aria-expanded'],'true');
  assert.equal(first['aria-label'],labels.collapseSidebar);
  first.events.click();
  assert.equal(sidebar['data-collapsed'],true);
  assert.equal(first['aria-label'],labels.expandSidebar);
  const next=control();
  mountSidebarToggle(sidebar,next,{storage,labels});
  assert.equal(next['aria-expanded'],'false');
  next.events.click();
  assert.equal(sidebar['data-collapsed'],false);
  assert.equal(preference.get('opsfeast.sidebar.collapsed'),'false');
});
test('sidebar toggle works when browser storage throws',()=>{
  const denied=()=>{throw new Error('storage denied');};
  const sidebar={toggleAttribute:(name,enabled)=>{sidebar[name]=enabled;}};
  const toggle=Object.assign(new Element(),{setAttribute(){}});
  mountSidebarToggle(sidebar,toggle,{storage:{getItem:denied,setItem:denied},labels:{expandSidebar:'Expand',collapseSidebar:'Collapse'}});
  toggle.events.click();
  assert.equal(sidebar['data-collapsed'],true);
});
test('all live lists preserve saved states, escape untrusted content and identify empty data',()=>{
  const recipe={reference:':<fixture>',title:'<script>title</script>',description:'<img src=x>',version:'1',source:'profile',status:'failed'};
  const html=renderData('/recipes',{status:'failed',items:[recipe],sources:[]},options);
  assert.doesNotMatch(html,/<script>|<img src=x>/);
  assert.match(html,/&lt;script&gt;/);assert.match(html,/失敗/);
  assert.match(html,/profile=fixture%26profile/);
  for(const path of ['/recipes','/work','/logs','/retention','/recipes/data']){
    const empty=renderData(path,{status:'success',items:[],sources:[]},options);
    assert.match(empty,/目前沒有資料/);
    assert.doesNotMatch(empty,/demo-|DEMO-|2026-10-31|my-backup-check/);
  }
});
test('overview distinguishes unavailable services from empty lists and reports saved counts',()=>{
  const html=renderData('/workspace',{status:'partial',host_count:7,components:{notifications:{status:'unavailable'},todos:{status:'success',items:[],total:0}}},options);
  assert.match(html,/設定主機數/);assert.match(html,/>7</);
  assert.match(html,/資料讀取失敗/);assert.match(html,/目前沒有資料/);
  assert.doesNotMatch(html,/通知\s*\(0\)/);
});
test('saved log links use read-only history and preserve original source times and outcomes',()=>{
  const html=renderData('/logs',{status:'success',items:[{id:'a',source:'console',time:'2026-11-01T00:00:00Z',title:'<host>',status:{failed:1},url:'/console/a/history',details:{original:'saved'}}]},options);
  assert.match(html,/\/console\/a\/history/);assert.match(html,/失敗 1/);assert.match(html,/data-state-danger/);assert.match(html,/saved/);
  assert.match(html,/&lt;host&gt;/);
});
test('unauthorized and failed reads never become an empty or successful workspace',async()=>{
  for(const status of [401,503]){
    const root=new Element();
    await mountWorkspace(root,{path:'/workspace',e,siteName:'owner',fetchImpl:async()=>({ok:false,status})});
    const html=root.querySelector('#workspace-content').innerHTML;
    assert.match(html,status===401?/請先登入/:/資料讀取失敗/);
    assert.doesNotMatch(html,/目前沒有資料/);
  }
});
test('settings recipe selection and pagination retain exact Profile scope',async()=>{
  assert.equal(workspaceUrl('/recipes','p&x',{recipe:':nested/check'}),'/recipes?recipe=%3Anested%2Fcheck&profile=p%26x');
  const root=new Element(),urls=[];
  await mountWorkspace(root,{path:'/recipes',recipeScope:'user',e,siteName:'owner',search:'?profile=other&recipe=%3Acheck',profiles:{default_profile:'main',profiles:[{name:'main'},{name:'other'}]},fetchImpl:async url=>{
    urls.push(url);return {ok:true,json:async()=>({profile:'other',status:'success',items:[],sources:[],next_offset:null})};
  }});
  assert.match(urls[0],/profile=other/);assert.match(urls[0],/item_id=%3Acheck/);
});
test('document source is inert and only listed documents can be opened',async()=>{
  const root=new Element(),urls=[];
  await mountWorkspace(root,{path:'/docs',e,siteName:'owner',search:'?doc=docs/guide.md',fetchImpl:async url=>{
    urls.push(url);return {ok:true,json:async()=>url.includes('/content?')?{content:'<script>bad()</script>'}:{items:[{path:'docs/guide.md'}]}};
  }});
  assert.match(root.querySelector('#workspace-content').innerHTML,/&lt;script&gt;/);
  assert.doesNotMatch(root.querySelector('#workspace-content').innerHTML,/<script>/);
  assert.equal(urls.length,2);
  const missing=new Element();let calls=0;
  await mountWorkspace(missing,{path:'/docs',e,siteName:'owner',search:'?doc=../private',fetchImpl:async()=>{calls++;return {ok:true,json:async()=>({items:[]})};}});
  assert.equal(calls,1);assert.match(missing.querySelector('#workspace-content').textContent,/找不到/);
});
test('version panel reports actual values and has no simulated upgrade controls',async()=>{
  const root=new Element();
  await mountVersions(root,{e,fetchImpl:async()=>({ok:true,json:async()=>({opsfeast:{version:'0.fixture'},sshscript:{version:null}})})});
  const html=root.querySelector('#version-products').innerHTML;
  assert.match(html,/0.fixture/);assert.match(html,/未安裝/);
  assert.match(html,/data-check-version/);
  assert.doesNotMatch(html,/data-request-update/);
});
test('production no longer imports or serves the synthetic roadmap and playback',()=>{
  const source=readFileSync(new URL('../web/assets/workbench.js',import.meta.url),'utf8');
  assert.doesNotMatch(source,/mountRoadmap|mountDemo|roadmap\.mjs|versionPreview/);
  for(const file of ['roadmap.mjs','host-model.mjs','host-draft.mjs','locales/roadmap-zh-TW.mjs','locales/host-draft-zh-TW.mjs'])assert.equal(existsSync(new URL('../web/assets/'+file,import.meta.url)),false);
});

test('partial diagnosis explains unsupported fields and escapes saved command evidence',()=>{
  const html=renderDiagnosis({host_id:'fixture',status:'partial',issue_count:1,coverage_gap_count:1,coverage_gaps:[{job:'network',properties:['network.ipv6.address'],reason_code:'ipv6_not_collected'}],issues:[{stage:'probe',reason_code:'command_failed',command:'<script>bad</script>',stderr:{text:'permission denied'}}],notes:[]},{e,profile:'qa'});
  assert.match(html,/未採集 IPv6/);assert.match(html,/network.ipv6.address/);
  assert.match(html,/permission denied/);assert.match(html,/&lt;script&gt;/);
  assert.doesNotMatch(html,/<script>/);
});

test('empty diagnosis describes the execution status without implying missing collected data',()=>{
  const data={host_id:'fixture',coverage_gap_count:0,issue_count:0,coverage_gaps:[],issues:[]};
  const success=renderDiagnosis({...data,status:'success'},options);
  assert.match(success,/沒有未完整取得的欄位，也沒有執行或保存問題/);
  assert.doesNotMatch(success,/目前沒有資料/);
  const partial=renderDiagnosis({...data,status:'partial'},options);
  assert.match(partial,/沒有可顯示的診斷細節/);
  assert.doesNotMatch(partial,/沒有執行或保存問題/);
});

test('storage diagnosis keeps device IDs with the reason',()=>{
  const html=renderDiagnosis({host_id:'fixture',status:'success',coverage_gap_count:0,issue_count:0,coverage_gaps:[{
    job:'storage-layout',properties:['storage.block_devices.size'],devices:['eui.fixture'],
    reason_code:'esxi_processor_capacity_not_applicable',
  }]},options);
  assert.match(html,/<td>storage\.block_devices\.size<\/td><td>[^<]+<br>裝置 <code>eui\.fixture<\/code><\/td>/);
});

test('saved result shows collected fields and escapes the collected values',()=>{
  const data={host_id:'fixture',status:'success',coverage_gap_count:0,issue_count:0,
    collected_samples:{total:51,next_offset:50,items:[
      {property:'system.hostname',keys:{},value_text:'<host>',observed_at:'2026-11-01T00:00:00Z'},
    ]}};
  const html=renderDiagnosis(data,options);
  assert.match(html,/本次採集結果（51）/);
  assert.match(html,/system.hostname/);
  assert.match(html,/&lt;host&gt;/);
  assert.doesNotMatch(html,/<host>/);
  assert.match(html,/result-samples-next/);
});

test('library cards search titles as well as paths and keep titles inert',async()=>{
  const root=new Element();
  await mountWorkspace(root,{path:'/docs',e,siteName:'Fixture',fetchImpl:async()=>({ok:true,json:async()=>({items:[{path:'docs/guide.md',title:'Scope <img src=x>'},{path:'docs/other.md',title:'Other'}]})})});
  const content=root.querySelector('#workspace-content'),query=content.querySelector('#library-query'),list=content.querySelector('#library-items');
  query.value='scope';query.events.input();
  assert.match(list.innerHTML,/docs%2Fguide.md/);assert.match(list.innerHTML,/Scope &lt;img src=x&gt;/);
  assert.doesNotMatch(list.innerHTML,/<img|docs%2Fother/);
  query.value='not found';query.events.input();assert.match(list.innerHTML,/目前沒有資料/);
});

test('activity shows picker names and preserves escaped recipe paths as secondary text',()=>{
  const html=renderData('/logs',{status:'success',items:[{id:'saved',source:'recipe',time:'2026-11-01T00:00:00Z',title:'套餐 <one> · Recipe title',recipe_reference:':check/<path>',status:'success',details:{}}]},options);
  assert.match(html,/套餐 &lt;one&gt; · Recipe title/);
  assert.match(html,/<code>:check\/&lt;path&gt;<\/code>/);
  assert.doesNotMatch(html,/<one>|<path>/);
  assert.match(html,/<td><a class="record-time" href="\/logs\?entry=saved&amp;profile=/);
});

test('activity timestamps open the corresponding staged and Console histories',()=>{
 const items=[
  {id:'recipe',source:'recipe',status:'partial',river_url:'/console/staged/history'},
  {id:'terminal',source:'console',status:'completed',url:'/console/terminal/history',details:{}},
 ].map(item=>({...item,time:'2026-11-01T00:00:00Z',title:'Saved'}));
 const html=renderData('/logs',{status:'success',items},options);
 assert.match(html,/<td><a class="record-time" href="\/console\/staged\/history\?profile=fixture%26profile">2026/);
 assert.match(html,/<td><a class="record-time" href="\/console\/terminal\/history\?profile=fixture%26profile">2026/);
});

test('activity partial summary explains stages and keeps JSON behind advanced disclosure',()=>{
  const item={id:'run',source:'recipe',title:'Meal',status:'partial',expanded:true,details:{secret:'raw-only'},summary:{total_hosts:1,completed_hosts:0,incomplete_hosts:1,issues:[{host_id:'<host>',status:'partial',stages:[{stage:'collection',status:'partial',reason_code:'os_package_inventory_incomplete'},{stage:'advisories',status:'failed',reason_code:'vendor_distribution_unsupported_or_unidentified'},{stage:'report',status:'partial',reason_code:'package_security_report_incomplete'}],packages:{collected_count:0,complete:false},gaps:['esxi_xml_unparseable:system version get'],receipts:{retention:'stored',content_update:'success'}}]}};
  const html=renderData('/logs',{status:'success',items:[item]},options);
  assert.match(html,/完成 0 ／ 未完成 1 ／ 共 1 台/);assert.match(html,/套件採集/);assert.match(html,/廠商公告/);assert.match(html,/弱點報告/);
  assert.match(html,/XML 無法解析（system version get）/);assert.match(html,/資料保存：已保存/);assert.match(html,/&lt;host&gt;/);
  assert.match(html,/<details><summary>原始資料（進階）/);assert.match(html,/<details open>/);
  assert.ok(html.indexOf('套件採集')<html.indexOf('raw-only'));
 assert.doesNotMatch(html,/data-state-warning/);
});

test('Web plate activity links to its exact run and keeps only compact closed results',()=>{
 const item={id:'observation',source:'recipe',web_run_id:'web&run',recipe_reference:'system/software/check/package-security',title:'Meal <name>',status:'partial',expanded:true,details:{raw:'DO_NOT_SHOW'},summary:{total_hosts:1,completed_hosts:0,incomplete_hosts:1,issues:[{host_id:'node',reason_code:'DO_NOT_SHOW'}]},result_links:[{host_id:'<node>',status:'partial',result_id:'saved/id',river_url:'/console/saved/history'}]};
 const html=renderData('/logs',{status:'success',items:[item]},options);
 assert.match(html,/\/recipe-plate\?run=web%26run&amp;profile=fixture%26profile/);
 const cells=[...html.matchAll(/<td>(.*?)<\/td>/g)].map(match=>match[1]);
 assert.equal(cells.length,3);
 assert.match(cells[0],/run=web%26run/);
 assert.doesNotMatch(cells[2],/run=web%26run/);
 assert.match(cells[2],/recipe=system%2Fsoftware%2Fcheck%2Fpackage-security/);
 assert.doesNotMatch(html,/<th scope="col">狀態<\/th>|data-state-warning/);
 const success=renderData('/logs',{status:'success',items:[{...item,status:'success',summary:{completed_hosts:2,incomplete_hosts:0,total_hosts:2}}]},options);
 assert.match(success,/完成 2／未完成 0／共 2 台/);
 assert.doesNotMatch(success,/data-state-success/);
 const waiting=renderData('/logs',{status:'success',items:[{...item,status:'waiting',summary:undefined}]},options);
 assert.match(waiting,/data-state-neutral">等待回覆/);
 assert.match(html,/<details data-activity-results="observation"><summary>主機結果（完成 0／未完成 1／共 1 台）/);
 assert.match(cells[2],/target="_blank" rel="noopener"/);
 assert.match(html,/<a target="_blank" rel="noopener" href="\/logs\?result=saved%2Fid/);
 assert.match(html,/<a target="_blank" rel="noopener" href="\/console\/saved\/history\?profile=/);
 assert.match(html,/&lt;node&gt;/);
 assert.doesNotMatch(html,/查看未完成項目|原始資料|DO_NOT_SHOW|<details open|entry=observation/);
 const empty=renderData('/logs',{status:'success',items:[{...item,result_links:[]}]},options);
 assert.match(empty,/尚無已保存的主機結果/);
});

test('activity pagination fetches 25 rows and preserves search across pages',async()=>{
 const root=new Element(),calls=[];
 await mountWorkspace(root,{path:'/logs',e,siteName:'owner',profiles:{default_profile:'main'},search:'?offset=25&q=package',fetchImpl:async path=>{
  calls.push(path);return {ok:true,json:async()=>({status:'success',items:[],total:80,next_offset:50,profile:'main'})};
 }});
 assert.match(calls[0],/offset=25/);assert.match(calls[0],/limit=25/);assert.match(calls[0],/q=package/);
 const html=root.querySelector('#workspace-content').innerHTML;
 assert.match(html,/第 2 頁 · 共 80 筆/);assert.match(html,/上一頁/);assert.match(html,/下一頁/);
 assert.match(html,/offset=50/);assert.match(html,/q=package/);assert.doesNotMatch(html,/id="workspace-more"/);
 assert.doesNotMatch(html,/管理 Profiles|Profile[:：]/);
});
