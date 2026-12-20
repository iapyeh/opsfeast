import test from 'node:test';
import assert from 'node:assert/strict';
import {mountVersions} from '../web/assets/updates.mjs';
import {readFileSync, existsSync} from 'node:fs';
import {renderData, mountWorkspace, workspaceUrl, renderDiagnosis, renderActivitySummary, mountSidebarToggle, createActivityResultsGrid} from '../web/assets/workspace.mjs';
const e=value=>String(value).replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const options={e,profile:'fixture&profile'};
class Element {
  innerHTML='';textContent='';value='';events={};nodes={};
  querySelector(selector){
    if(selector==='#workspace-more'&&!this.innerHTML.includes('id="workspace-more"'))return null;
    if(selector==='[data-activity-delete-message]'){
      const message=this.innerHTML.match(/<p [^>]*data-activity-delete-message>.*?<\/p>/)?.[0];
      return message?{remove:()=>{this.innerHTML=this.innerHTML.replace(message,'');}}:null;
    }
    if(selector==='[data-activity-delete-form]'){
      if(this.nodes[selector])return this.nodes[selector];
      const form=new Element();
      form.elements=Object.assign([],{namedItem:()=>null});
      return this.nodes[selector]=form;
    }
    return this.nodes[selector]??=new Element();
  }
  querySelectorAll(){return [];}
  addEventListener(name,handler){this.events[name]=handler;}
  insertAdjacentHTML(_,html){this.innerHTML+=html;}
}
const submitActivityDelete=content=>content.querySelector('[data-activity-delete-form]').events.submit({preventDefault(){}});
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
  const root=new Element(),urls=[],hints=[];
  root.querySelector('#workspace-content').insertAdjacentHTML=(_,html)=>hints.push(html);
  await mountWorkspace(root,{path:'/recipes',recipeScope:'user',e,siteName:'owner',search:'?profile=other&recipe=%3Acheck',profiles:{default_profile:'main',profiles:[{name:'main'},{name:'other'}]},fetchImpl:async url=>{
    urls.push(url);return {ok:true,json:async()=>({profile:'other',status:'success',items:[],sources:[],next_offset:null})};
  }});
  assert.match(urls[0],/profile=other/);assert.match(urls[0],/item_id=%3Acheck/);
  assert.ok(!hints.join('').includes('/settings/profiles'));
  assert.ok(hints.join('').includes('/settings/parameters?profile=other'));
});
test('user Recipes without a Profile show one setup action',async()=>{
  const root=new Element(),hints=[];
  const content=root.querySelector('#workspace-content');
  content.insertAdjacentHTML=(_,html)=>hints.push(html);
  await mountWorkspace(root,{path:'/recipes',recipeScope:'user',e,profiles:{default_profile:null}});
  assert.deepEqual(hints,[]);
  assert.ok(content.innerHTML.includes('href="/settings/profiles"'));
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
  assert.match(html,/<table class="version-table"/);
  assert.equal((html.match(/scope="row"/g)||[]).length,2);
  for(const id of ['opsfeast','sshscript']){
    assert.ok(html.includes('aria-controls="version-'+id+'"'));
    assert.ok(html.includes('id="version-'+id+'"'));
  }
  assert.match(html,/data-check-version/);
  assert.doesNotMatch(html,/data-request-update/);
});
test('production no longer imports or serves the synthetic roadmap and playback',()=>{
  const source=readFileSync(new URL('../web/assets/workbench.js',import.meta.url),'utf8');
  assert.doesNotMatch(source,/mountRoadmap|mountDemo|roadmap\.mjs|versionPreview/);
  for(const file of ['roadmap.mjs','host-model.mjs','host-draft.mjs','locales/roadmap-zh-TW.mjs','locales/host-draft-zh-TW.mjs'])assert.equal(existsSync(new URL('../web/assets/'+file,import.meta.url)),false);
});

test('partial diagnosis explains unsupported fields and escapes saved command evidence',()=>{
  const html=renderDiagnosis({host_id:'fixture',status:'partial',issue_count:1,coverage_gap_count:1,coverage_gaps:[{job:'network',properties:['network.ipv6.address'],reason_code:'ipv6_not_collected'}],issues:[{stage:'probe',reason_code:'command_failed',command:'<script>bad</script>',stderr:{text:'permission denied'},stdout:{text:' '}}],notes:[]},{e,profile:'qa'});
  assert.match(html,/未採集 IPv6/);assert.match(html,/network.ipv6.address/);
  assert.match(html,/permission denied/);assert.match(html,/&lt;script&gt;/);
  assert.match(html,/<figcaption><code>stderr<\/code><\/figcaption><pre class="log-content">permission denied<\/pre>/);
  assert.match(html,/<figcaption><code>stdout<\/code>（空白）<\/figcaption><pre class="log-content"> <\/pre>/);
  assert.doesNotMatch(html,/<script>/);
});

test('empty diagnosis describes the execution status without implying missing collected data',()=>{
  const data={host_id:'fixture',coverage_gap_count:0,issue_count:0,coverage_gaps:[],issues:[]};
  const success=renderDiagnosis({...data,status:'success'},options);
  assert.match(success,/<h2>結果診斷 · <a class="diagnosis-host-link" href="\/hosts\?host=fixture&amp;view=profiling">fixture<\/a><\/h2>/);
  assert.doesNotMatch(success,/回到清單/);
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

test('diagnosis omits duplicate sample cards and describes sample issues with distinct evidence',()=>{
  const reason_code='value_not_reported';
  const coverage={job:'storage-layout',source_id:'storage-probe',reason_code,properties:['storage.fixture']};
  const issue={stage:'samples',probe_id:coverage.source_id,reason_code,properties:coverage.properties};
  const payload={host_id:'fixture',status:'partial',coverage_gap_count:1,coverage_gaps:[coverage],issue_count:1};
  const duplicate=renderDiagnosis({...payload,issues:[issue]},options);
  assert.match(duplicate,/執行／保存問題: 0/);
  assert.equal((duplicate.match(/來源未回報所需值/g)||[]).length,1);
  assert.doesNotMatch(duplicate,/samples ·|未取得樣本的欄位/);
  const distinct=renderDiagnosis({...payload,issues:[{...issue,properties:['other<field>']}]},options);
  assert.match(distinct,/執行／保存問題: 1/);
  assert.match(distinct,/未取得樣本的欄位：<code>other&lt;field&gt;<\/code>/);
  const blank=renderDiagnosis({...payload,issues:[{...issue,properties:[]}]},options);
  assert.match(blank,/無可顯示的樣本明細/);
  const withSource=renderDiagnosis({...payload,issues:[{
    ...issue,command:'lsblk -J',exitcode:0,stdout:{text:'{"value":null}',clipped:false},
  }]},options);
  assert.match(withSource,/執行／保存問題: 1/);
  assert.match(withSource,/命令（結束碼 0）.*lsblk -J/);
  assert.match(withSource,/<code>stdout<\/code>.*\{&quot;value&quot;:null\}/);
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
  assert.match(html,/<td><a class="record-time" target="_blank" rel="noopener" href="\/logs\?entry=saved&amp;profile=/);
});

test('activity timestamps, saved results and host diagnoses open in new tabs',()=>{
 const items=[
  {id:'recipe',source:'recipe',status:'partial',river_url:'/console/staged/history',
   result_links:[{host_id:'node',status:'partial',result_id:'observations/staged.json'}]},
  {id:'batch',source:'recipe',status:'partial',expanded:true,details:{},
   result_links:[{host_id:'node',status:'partial',result_id:'observations/standalone.json'}]},
  {id:'terminal',source:'console',status:'completed',url:'/console/terminal/history',details:{}},
 ].map(item=>({...item,time:'2026-11-01T00:00:00Z',title:'Saved'}));
 const html=renderData('/logs',{status:'success',items},options);
 assert.match(html,/<td><a class="record-time" target="_blank" rel="noopener" href="\/console\/staged\/history\?profile=fixture%26profile">2026/);
 assert.match(html,/<td><a class="record-time" target="_blank" rel="noopener" href="\/console\/terminal\/history\?profile=fixture%26profile">2026/);
 assert.match(html,/<a target="_blank" rel="noopener" href="\/logs\?entry=recipe&amp;profile=fixture%26profile">查看保存結果<\/a>/);
 assert.match(html,/<a target="_blank" rel="noopener" href="\/logs\?result=observations%2Fstaged.json&amp;profile=fixture%26profile">[^<]*結果診斷<\/a>/);
 assert.match(html,/<a target="_blank" rel="noopener" href="\/logs\?result=observations%2Fstandalone.json&amp;profile=fixture%26profile">[^<]*結果診斷<\/a>/);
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

test('Web plate activity reserves a hidden full-width row for its result grid',()=>{
 const item={id:'observation',source:'recipe',activity_kind:'plate',web_run_id:'web&run',
   recipe_reference:'system/software/check/package-security',title:'Meal <name>',status:'failed',
   summary:{total_hosts:3,completed_hosts:1,incomplete_hosts:1,waiting_hosts:1}};
 const data={status:'success',items:[item]};
 const html=renderData('/logs',data,{...options,activitySelection:true});
 assert.match(html,/<td><a class="record-time" target="_blank" rel="noopener".*run=web%26run/);
 assert.match(html,/recipe=system%2Fsoftware%2Fcheck%2Fpackage-security/);
 assert.match(html,/aria-expanded="false" aria-controls="activity-results-observation">主機結果（完成 1／未完成 1／等待 1／共 3 台）/);
 assert.match(html,/<\/tr><tr id="activity-results-observation" class="activity-results-row" hidden><td colspan="4"><div class="activity-results-grid"><\/div>/);
 assert.match(renderData('/logs',data,options),/<td colspan="3">/);
 assert.doesNotMatch(html,/<select|結果診斷|data-state-danger/);
});

test('plate results W2Grid groups by host, sorts Recipe paths and opens only a child result',()=>{
 const opened=[],box={};
 class Grid {
   constructor(config){this.config=config;this.records=config.records;this.sortData=[];this.selection=[];this.enabled=false;
     this.toolbar={enable:()=>{this.enabled=true;},disable:()=>{this.enabled=false;}};}
   getSelection(){return this.selection;}
   get(id){return this.records.flatMap(row=>[row,...(row.w2ui?.children||[])]).find(row=>row.recid===id);}
   selectNone(){this.selection=[];}
   clear(){this.records=[];}
   add(records){this.records=[...records];}
   toggle(id){this.toggled=id;}
   render(target){assert.equal(target,box);}
 }
 const entry={result_links:[
   {host_id:'<node>',recipe_reference:'fixture/hardware',status:'partial',result_id:'first.json'},
   {host_id:'node',recipe_reference:'fixture/storage',recipe_title:'Storage & layout',status:'success',result_id:'second.json'},
   {host_id:'node',recipe_id:'recipe-meal',recipe_reference:'fixture/storage',status:'partial',result_id:'meal.json'},
   {host_id:'node',recipe_reference:'fixture/hardware',status:'partial',result_id:'hardware.json'},
 ]};
 const grid=createActivityResultsGrid(Grid,box,entry,'main',e,url=>opened.push(url));
 const {columns,records,onClick,onDblClick,onSelect,onUnselect,onToolbar}=grid.config;
 assert.equal(grid.config.fixedBody,false);
 assert.equal(grid.config.show.emptyRecords,false);
 assert.equal(grid.config.show.lineNumbers,true);
 assert.deepEqual(columns.map(column=>column.text),['主機','Recipe 路徑','Recipe 標題','蒐集狀態']);
 assert.ok(columns.every(column=>column.sortable));
 assert.deepEqual(records.map(row=>row.host),['<node>','node']);
 const children=records[1].w2ui.children;
 assert.deepEqual(children.map(row=>row.recipe),['fixture/hardware','fixture/storage','']);
 assert.deepEqual(children.map(row=>row.collection),['部分','全部','部分']);
 assert.equal(children[2].title,'餐盤彙總');
 assert.equal(columns[0].render(records[0]),'&lt;node&gt;');
 assert.equal(columns[2].render(children[1]),'Storage &amp; layout');
 assert.equal(columns[3].render(children[0]),'部分');
 assert.equal(grid.enabled,false);
 onToolbar({target:'open-result'});
 assert.deepEqual(opened,[]);
 grid.selection=[children[1].recid];onSelect({done:cb=>cb()});
 assert.equal(grid.enabled,true);
 onToolbar({target:'open-result'});
 assert.deepEqual(opened,['/logs?result=second.json&profile=main']);
 let afterSelection;
 onDblClick({detail:{recid:children[0].recid},done:cb=>{afterSelection=cb;}});
 assert.equal(opened.length,1);
 grid.selection=[children[0].recid];
 afterSelection();
 assert.equal(opened.at(-1),'/logs?result=hardware.json&profile=main');
 onClick({detail:{recid:records[1].recid},preventDefault(){}});
 assert.equal(grid.toggled,records[1].recid);
 let prevented=false;
 onDblClick({detail:{recid:records[1].recid},preventDefault(){prevented=true;}});
 assert.equal(prevented,true);
 assert.equal(opened.length,2);
 onUnselect({done:cb=>cb()});
 assert.equal(grid.enabled,false);

 const modes=grid.config.toolbar.items.filter(item=>item.type==='radio');
 assert.deepEqual(modes.map(item=>item.id),['tree','flat']);
 assert.equal(modes[0].checked,true);
 grid.sortData=[{field:'host',direction:'desc'}];
 onToolbar({target:'flat'});
 assert.deepEqual(grid.records.map(row=>[row.host,row.recipe]),[
   ['<node>','fixture/hardware'],['node','fixture/hardware'],['node','fixture/storage'],['node',''],
 ]);
 assert.ok(grid.records.every(row=>row.w2ui===undefined));
 assert.deepEqual(grid.sortData,[{field:'recipe',direction:'asc'}]);
 onDblClick({detail:{recid:children[0].recid},done:cb=>{
   grid.selection=[children[0].recid];cb();
 }});
 assert.equal(opened.at(-1),'/logs?result=hardware.json&profile=main');
 onToolbar({target:'tree'});
 assert.deepEqual(grid.records,records);
 assert.deepEqual(grid.sortData,[{field:'host',direction:'desc'}]);
 assert.deepEqual(grid.selection,[]);
});

test('activity pagination fetches 25 rows and preserves search across pages',async()=>{
 const root=new Element(),calls=[];
 await mountWorkspace(root,{path:'/logs',e,siteName:'owner',profiles:{default_profile:'main'},search:'?offset=25&q=package',fetchImpl:async path=>{
  if(path.endsWith('/status'))return {ok:true,json:async()=>({busy:false})};
  calls.push(path);return {ok:true,json:async()=>({status:'success',items:[],total:80,next_offset:50,profile:'main'})};
 }});
 assert.match(calls[0],/offset=25/);assert.match(calls[0],/limit=25/);assert.match(calls[0],/q=package/);
 const html=root.querySelector('#workspace-content').innerHTML;
 assert.match(html,/第 2 頁 · 共 80 筆/);assert.match(html,/上一頁/);assert.match(html,/下一頁/);
 assert.match(html,/offset=50/);assert.match(html,/q=package/);assert.doesNotMatch(html,/id="workspace-more"/);
 assert.doesNotMatch(html,/管理 Profiles|Profile[:：]/);
});

test('activity selection is page-scoped and rejects an unconfirmed delete',async()=>{
  const data={status:'success',items:[{id:'one',activity_kind:'console',source:'console',title:'First',
    time:'2026-11-30T02:03:04Z',url:'/console/one/history',details:{}}]};
  const html=renderData('/logs',data,{...options,activitySelection:true});
  assert.match(html,/<th scope="col"><label class="activity-select-all"><input type="checkbox" data-activity-all> 全選/);
  assert.match(html,/全選僅適用目前頁面/);
  assert.match(html,/data-activity-kind="console" value="one"/);
  const {mountActivityDelete}=await import('../web/assets/workspace.mjs');
  const content=new Element();
  const first=Object.assign(new Element(),{value:'one',dataset:{activityKind:'console'}});
  const second=Object.assign(new Element(),{value:'two',dataset:{activityKind:'plate'}});
  content.querySelectorAll=()=>[first,second];
  const calls=[],feedback=[];
  let confirmed=false;
  mountActivityDelete(content,{profile:'main',confirmDelete:text=>{
    assert.match(text,/main.*2 筆活動/);assert.match(text,/永久刪除/);return confirmed;
  },fetchImpl:async(url,opts)=>{
    calls.push([url,opts]);return {ok:true,json:async()=>({status:'partial',raw_results:[],records:['retained'],console_sessions:[]})};
  },onResult:(...args)=>feedback.push(args)});
  const all=content.querySelector('[data-activity-all]'),button=content.querySelector('[data-activity-delete]');
  assert.equal(button.disabled,true);
  first.checked=true;first.events.change();
  assert.equal(all.indeterminate,true);
  assert.equal(button.disabled,false);
  all.checked=true;all.events.change();
  assert.equal(second.checked,true);
  assert.equal(all.indeterminate,false);
  await submitActivityDelete(content);
  assert.equal(calls.length,0);
  confirmed=true;
  await submitActivityDelete(content);
  assert.equal(calls[0][0],'/api/v1/workspace/logs/delete?profile=main');
  assert.deepEqual(JSON.parse(calls[0][1].body),{confirmed:true,items:[{kind:'console',id:'one'},{kind:'plate',id:'two'}]});
  assert.match(feedback[0][0],/刪除未全部完成/);
  assert.equal(feedback[0][1],true);
});

test('activity deletion falls back from an emptied last page and preserves the search',async()=>{
  const root=new Element(),calls=[],replaced=[];
  const content=root.querySelector('#workspace-content');
  const row={id:'selected',activity_kind:'console',source:'console',title:'Package',
    time:'2026-11-30T02:03:04Z',url:'/console/selected/history',details:{}};
  const box=Object.assign(new Element(),{value:row.id,dataset:{activityKind:row.activity_kind}});
  content.querySelectorAll=selector=>selector==='[data-activity-kind]'&&content.innerHTML.includes('value="selected"')?[box]:[];
  const priorWindow=globalThis.window;
  globalThis.window={confirm:()=>true,location:{href:'http://127.0.0.1/logs?offset=25&q=package'},
    history:{replaceState:(_,__,url)=>replaced.push(String(url))}};
  let deleted=false;
  const remove=Promise.withResolvers(), reload=Promise.withResolvers(), reloadStarted=Promise.withResolvers();
  try{
    await mountWorkspace(root,{path:'/logs',e,siteName:'owner',profiles:{default_profile:'main'},
      search:'?offset=25&q=package',fetchImpl:async(url,opts)=>{
        if(url.endsWith('/status'))return {ok:true,json:async()=>({busy:false})};
        calls.push(url);
        if(opts?.method==='POST'){
          await remove.promise;
          deleted=true;
          return {ok:true,json:async()=>({status:'deleted',raw_results:[],records:[],console_sessions:[row.id]})};
        }
        const offset=new URL(url,'http://127.0.0.1').searchParams.get('offset');
        if(deleted&&offset==='25'){
          reloadStarted.resolve();
          await reload.promise;
        }
        const items=deleted?(offset==='0'?[{...row,id:'remaining'}]:[]):[row];
        return {ok:true,json:async()=>({status:'success',profile:'main',total:deleted?25:26,next_offset:null,items})};
      }});
    content.insertAdjacentHTML('afterbegin','<p data-activity-delete-message>上次刪除結果</p>');
    box.checked=true;box.events.change();
    const operation=submitActivityDelete(content);
    assert.doesNotMatch(content.innerHTML,/上次刪除結果/);
    assert.match(content.innerHTML,/recipe-task-spinner.*正在刪除紀錄/);
    assert.equal(box.disabled,true);
    remove.resolve();
    await reloadStarted.promise;
    assert.match(content.innerHTML,/recipe-task-spinner.*正在更新活動紀錄/);
    reload.resolve();
    await operation;
    assert.match(calls[2],/offset=25.*q=package/);
    assert.match(calls[3],/offset=0.*q=package/);
    assert.deepEqual(replaced,['http://127.0.0.1/logs?q=package']);
    assert.match(content.innerHTML,/第 1 頁 · 共 25 筆/);
    assert.match(content.innerHTML,/已刪除選取的活動紀錄/);
    assert.doesNotMatch(content.innerHTML,/value="selected"|type="checkbox"[^>]+ checked|recipe-task-spinner/);
  }finally{globalThis.window=priorWindow;}
});

test('activity date delete shows a cross-page review and submits only after confirmation',async()=>{
  const html=renderData('/logs',{status:'success',items:[],activity_date_delete:true,activity_interrupt:true},{...options,activitySelection:true});
  assert.match(html,/刪除截止日期（含當天）/);
  assert.match(html,/type="date"/);
  assert.match(html,/台北時間/);
  assert.match(html,/<\/select><\/label>\s*<label[^>]+><input type="checkbox" name="include_interrupted">含已中斷<\/label>\s*<\/div>\s*<button type="submit" class="button" data-activity-delete disabled>刪除<\/button>/);
  assert.equal((html.match(/<button type="submit"/g)||[]).length,1);
  assert.doesNotMatch(html,/data-activity-interrupt>|預覽標記中斷/);
  assert.doesNotMatch(html,/>預覽刪除<|name="include_interrupted" checked|name="through_date" required/);
  const {mountActivityDelete}=await import('../web/assets/workspace.mjs');
  const content=new Element();
  const form=content.querySelector('[data-activity-delete-form]');
  const input={value:''};
  const kind={value:'all'};
  const interrupted={checked:false};
  const box=Object.assign(new Element(),{value:'checked-row',dataset:{activityKind:'observation'}});
  content.querySelectorAll=()=>[box];
  const byName={kind,through_date:input,include_interrupted:interrupted};
  form.elements=Object.assign([input,kind,interrupted],{namedItem:name=>byName[name]});
  const calls=[],feedback=[],progress=[];
  let confirmed=false,count=259;
  mountActivityDelete(content,{profile:'main',confirmDelete:text=>{
    assert.match(text,/2026-11-24（含）.*259 筆/);
    assert.match(text,/所有頁次與搜尋結果之外/);
    assert.match(text,/「全部」.*餐盤 250 筆、Recipe 6 筆、Console 1 筆、舊蒐集資料 2 筆/);
    assert.match(text,/舊蒐集資料按蒐集日期計入，其原始結果與 Retention 也會永久刪除/);
    assert.match(text,/仍有工作進行中或缺少結束證據 2 筆/);
    return confirmed;
  },fetchImpl:async(url,opts)=>{
    calls.push([url,opts]);
    return {ok:true,json:async()=>opts
      ?{status:'deleted',raw_results:[],records:[],console_sessions:[],plates:['example']}
      :{count,counts:{plate:250,recipe:6,console:1,legacy:2},skipped:{in_progress:2,shared:0,outside_scope:0},selection_digest:'review'}};
  },onProgress:message=>progress.push(message),onResult:(...args)=>feedback.push(args)});
  const button=content.querySelector('[data-activity-delete]');
  assert.equal(button.disabled,true);
  input.value='2026-11-24';
  form.events.input();
  assert.equal(button.disabled,false);
  box.checked=true;
  box.events.change();
  const submit=()=>submitActivityDelete(content);
  await submit();
  assert.deepEqual(progress,['正在預覽刪除範圍…',undefined]);
  assert.deepEqual(calls,[['/api/v1/workspace/logs/delete/preview?profile=main&through_date=2026-11-24&kind=all',undefined]]);
  confirmed=true;
  await submit();
  assert.deepEqual(progress.slice(2),['正在預覽刪除範圍…',undefined,'正在刪除紀錄…']);
  assert.equal(calls[2][0],'/api/v1/workspace/logs/delete?profile=main');
  assert.deepEqual(JSON.parse(calls[2][1].body),{confirmed:true,through_date:'2026-11-24',kind:'all',selection_digest:'review'});
  assert.match(feedback[0][0],/已刪除 259 筆紀錄.*舊蒐集資料 2 筆/);
  assert.equal(feedback[0][1],true);
  count=0;
  interrupted.checked=true;
  await submit();
  assert.equal(calls.length,4);
  assert.match(calls[3][0],/include_interrupted=true/);
  assert.match(feedback[1][0],/「全部（含已中斷）」沒有可選取的活動紀錄/);
  assert.equal(feedback[1][1],false);
  input.value='';
  form.events.input();
  assert.equal(button.disabled,false);
  box.checked=false;
  box.events.change();
  assert.equal(button.disabled,true);
  await submit();
  assert.equal(calls.length,4);
});

test('activity date preview offers all types by default and labels the rows',()=>{
  const types=['plate','observation','staged','console'];
  const items=types.map(kind=>({id:kind,activity_kind:kind,source:kind==='console'?'console':'recipe',
    title:kind,time:'2026-11-24T06:32:30Z',status:'success',details:{}}));
  const html=renderData('/logs',{status:'success',activity_date_delete:true,items},{...options,activitySelection:true});
  assert.match(html,/<th scope="col">類型<\/th>/);
  for(const label of ['餐盤','Recipe','Console'])assert.ok(html.includes('<td>'+label+'</td>'));
  assert.equal(html.match(/<td>Recipe<\/td>/g).length,2);
  assert.doesNotMatch(html,/分階段執行/);
  assert.match(html,/<select name="kind"><option value="all">全部<\/option><option value="plate">餐盤<\/option><option value="recipe">Recipe<\/option><option value="console">Console<\/option>/);
});

test('Recipe activity shows the saved optional summary as text alongside status',()=>{
  const item={id:'staged',activity_kind:'staged',source:'recipe',title:'Synthetic recipe',
    time:'2026-11-24T06:32:30Z',status:'partial',recipe_reference:':test/recipe',river_url:'/console/staged/history',
    recipe_summaries:[{host_id:'node',recipe_reference:':test/recipe',text:'部分資料可用 <原文>'}]};
  const render=row=>renderData('/logs',{status:'success',items:[row]},options);
  assert.match(render(item),/>部分完成<\/span>/);
  assert.match(render(item),/部分資料可用 &lt;原文&gt;/);
  assert.doesNotMatch(render(item),/<原文>/);
  assert.match(render({...item,recipe_summaries:[]}),/>部分完成<\/span>/);
  assert.doesNotMatch(render({...item,recipe_summaries:[]}),/部分資料可用/);
});

test('activity deletion distinguishes a rejected selection from an overlapping request',async()=>{
  const {mountActivityDelete}=await import('../web/assets/workspace.mjs');
  const content=new Element(), feedback=[], progress=[];
  const box=Object.assign(new Element(),{value:'one',dataset:{activityKind:'plate'},checked:true});
  content.querySelectorAll=()=>[box];
  const status=Promise.withResolvers(), statusStarted=Promise.withResolvers();
  let conflict='activity_execution_in_progress', submissions=0;
  mountActivityDelete(content,{profile:'main',confirmDelete:()=>true,
    fetchImpl:async(url)=>{
      if(url.endsWith('/status')){
        statusStarted.resolve();
        await status.promise;
        return {ok:true,json:async()=>({busy:false})};
      }
      submissions++;
      return {ok:false,status:409,json:async()=>({detail:conflict})};
    },onProgress:message=>progress.push(message),onResult:(...args)=>feedback.push(args)});
  const button=content.querySelector('[data-activity-delete]');
  await submitActivityDelete(content);
  assert.match(feedback[0][0],/這次刪除已被拒絕，未刪除任何資料/);
  assert.equal(button.disabled,false);
  conflict='activity_delete_busy';
  const operation=submitActivityDelete(content);
  await statusStarted.promise;
  assert.match(progress.at(-1),/另一項活動紀錄操作仍在處理/);
  assert.equal(button.disabled,true);
  await submitActivityDelete(content);
  assert.equal(submissions,2);
  status.resolve();
  await operation;
  assert.equal(feedback[1][1],true);
  assert.match(feedback[1][0],/另一項活動紀錄操作已結束。這次請求未執行/);
});

test('staged history remains selectable after its raw results were cleared',()=>{
  const html=renderData('/logs',{status:'success',activity_date_delete:true,items:[{
    id:'staged', activity_kind:'staged', title:'Synthetic', time:'2026-11-24T06:32:30Z',
    river_url:'/console/staged/history', status:'partial', raw_results_cleared:true,
  }]},{...options,activitySelection:true});
  assert.match(html,/原始結果已清除/);
  assert.match(html,/<input type="checkbox" data-activity-kind="staged" value="staged"/);
  assert.doesNotMatch(html,/查看保存結果/);
});

test('activity deletion displays the specific blocker and links to its record',async()=>{
  const root=new Element();
  const content=root.querySelector('#workspace-content');
  const box=Object.assign(new Element(),{value:'selected',dataset:{activityKind:'plate'},checked:true});
  content.querySelectorAll=selector=>selector==='[data-activity-kind]'?[box]:[];
  const priorWindow=globalThis.window;
  globalThis.window={confirm:()=>true};
  try{
    await mountWorkspace(root,{path:'/logs',e,siteName:'owner',profiles:{default_profile:'main'},
      fetchImpl:async(url,opts)=>opts?.method==='POST'
        ?{ok:false,status:409,json:async()=>({detail:'activity_execution_in_progress',blocker_count:1,
          blockers:[{reason:'observation_completion_missing',kind:'observation',id:'batch',
            label:'<fixture>',plate_id:'selected',time:'2026-11-24T06:32:30Z'}]})}
        :{ok:true,json:async()=>url.endsWith('/status')?{busy:false}:
          {status:'success',profile:'main',next_offset:null,total:1,items:[]}}});
    await submitActivityDelete(content);
    assert.match(content.innerHTML,/role="alert"/);
    assert.match(content.innerHTML,/Recipe 執行仍標記為進行中，缺少完成紀錄/);
    assert.match(content.innerHTML,/entry=batch/);
    assert.match(content.innerHTML,/run=selected/);
    assert.match(content.innerHTML,/&lt;fixture&gt;/);
    assert.doesNotMatch(content.innerHTML,/<fixture>|recipe-task-spinner/);
  }finally{globalThis.window=priorWindow;}
});

test('entering the activity page waits for a deletion already in progress before showing controls',async()=>{
  const root=new Element(), calls=[], seenBusy=Promise.withResolvers();
  const content=root.querySelector('#workspace-content');
  const row={id:'remaining',activity_kind:'console',source:'console',title:'Fixture',
    time:'2026-11-30T02:03:04Z',url:'/console/remaining/history',details:{}};
  let statuses=0;
  const page=mountWorkspace(root,{path:'/logs',e,siteName:'owner',profiles:{default_profile:'main'},
    fetchImpl:async(url,opts)=>{
      assert.equal(opts?.method,undefined);
      calls.push(url);
      if(url.endsWith('/status')){
        const busy=++statuses===1;
        return {ok:true,json:async()=>({get busy(){if(busy)seenBusy.resolve();return busy;}})};
      }
      assert.match(content.innerHTML,/recipe-task-spinner.*正在更新活動紀錄/);
      return {ok:true,json:async()=>({status:'success',profile:'main',total:1,next_offset:null,
        items:[row],activity_date_delete:true})};
    }});
  await seenBusy.promise;
  assert.match(content.innerHTML,/recipe-task-spinner.*正在刪除活動紀錄/);
  assert.doesNotMatch(content.innerHTML,/data-activity-delete disabled|data-activity-delete-form/);
  assert.deepEqual(calls,['/api/v1/workspace/logs/delete/status']);
  await page;
  assert.equal(statuses,2);
  assert.match(calls[2],/workspace\/logs\?/);
  assert.match(content.innerHTML,/刪除作業已結束，活動紀錄已重新載入/);
  assert.match(content.innerHTML,/data-activity-delete-form/);
  assert.doesNotMatch(content.innerHTML,/recipe-task-spinner/);
});

test('interrupted standalone Recipes show their status once in the activity type cell',()=>{
  const item={id:'batch',activity_kind:'observation',source:'recipe',title:'Fixture',
    time:'2026-11-24T06:32:30Z',status:'interrupted',details:{interrupted_at:'2026-11-30T06:00:00Z'}};
  const html=renderData('/logs',{status:'success',items:[item],activity_date_delete:true,activity_interrupt:true},
    {...options,activitySelection:true});
  assert.match(html,/<td>Recipe <span class="data-state data-state-neutral">已中斷<\/span><\/td>/);
  assert.equal((html.match(/>已中斷</g)||[]).length,1);
  assert.match(html,/標記時間/);
  assert.doesNotMatch(html,/Recipe（觀測批次）|預覽標記中斷/);
});

test('workspace header keeps account controls and leaves the public home separate',()=>{
  const source=readFileSync(new URL('../web/assets/workbench.js',import.meta.url),'utf8');
  const header=source.match(/<div class="topbar-right">(.*?)<\/header>/)[1];
  assert.doesNotMatch(header,/href="\/"|guestLink/);
  assert.match(header,/languageControl.*admin\.authenticated.*id="logout"/);
  assert.match(source,/publicPage \? publicView\(\) : workspaceView\(\)/);
});

test('overview keeps each work queue with its own filter and groups shortcuts by destination',()=>{
  const empty={status:'success',items:[],total:0};
  const html=renderData('/workspace',{status:'success',host_count:2,components:{notifications:empty,todos:empty}},options);
  assert.match(html,/通知 \(0\)[^]*kind=notification&amp;profile=fixture%26profile">查看全部通知/);
  assert.match(html,/待辦工作 \(0\)[^]*kind=todo&amp;profile=fixture%26profile">查看全部待辦工作/);
  assert.match(html,/<h2>常用功能<\/h2><ul class="setting-rows">/);
  const rows=html.match(/<li>.*?<\/li>/g);
  assert.equal(rows.length,5);
  for(const row of rows)assert.match(row,/href="[^"]+\?profile=fixture%26profile".*<strong>.+<\/strong><span class="setting-description">.+<\/span>/);
});

test('compact menu opens and closes independently of the desktop preference',async()=>{
  const {mountMobileMenu}=await import('../web/assets/workspace.mjs');
  const menu=Object.assign(new Element(),{'aria-expanded':'false',getAttribute(key){return this[key]},setAttribute(key,value){this[key]=value}});
  mountMobileMenu(menu);
  menu.events.click();
  assert.equal(menu['aria-expanded'],'true');
  menu.events.click();
  assert.equal(menu['aria-expanded'],'false');
});

test('settings keep each recipe and its evidence in one record',()=>{
  const items=['one','two'].map(reference=>({reference,title:reference+' title',description:reference+' description',status:'success'}));
  const html=renderData('/recipes',{status:'success',items,sources:[]},{...options,recipeScope:'bundle',profile:null});
  const rows=html.split('<tbody>')[1].split('</tbody>')[0].match(/<tr>.*?<\/tr>/gs);
  assert.equal(rows.length,2);
  items.forEach(({reference,title,description},index)=>{
    assert.ok(rows[index].includes('/settings/bundle-recipes?recipe='+reference));
    assert.ok(rows[index].includes(title));
    assert.ok(rows[index].includes(description));
    assert.doesNotMatch(rows[index],/profile=/);
  });
});
