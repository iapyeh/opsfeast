import test from 'node:test';
import assert from 'node:assert/strict';
import {renderRun,renderTaskBody,sharedProgress,taskIssues,taskResultId,mountRecipeRunHistory,mountRecipeRun} from '../web/assets/recipe-run-view.mjs';
import {commandAccounts,mountCommandRiver,renderCommandRows} from '../web/assets/recipe-command-river.mjs';
const e=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const task=(extra={})=>({host_id:'node',reference:'hardware',state:'success',kind:'operation',progress:'',result:{status:'success',retention:{status:'stored'},content_update:{status:'updated'}},...extra});
const run=tasks=>({id:'run',profile:'main',state:'completed_with_gaps',remote_cleanup:'not_applicable',progress_events:[],tasks});
test('Linux-only skips have a neutral status without an error detail',()=>{
 const html=renderRun(run([task({state:'skipped', reason_code:'linux_required', result:null})]),e);
 assert.match(html,/data-state="skipped">略過 · 此 Recipe 僅支援 Linux</);
 assert.doesNotMatch(html,/linux_required|data-task-index|未完成原因/);
});
test('command river gives separately labelled saved, truncated and uncaptured evidence',()=>{
 const html=renderCommandRows({status:'success',items:[{id:'fixture',source:'saved_result',host:'node',
  reference:':inventory',status:'timeout',exitcode:12,started_at:'2026-11-24T08:00:00Z',command:{text:'<command>'},
  stdout:{text:'out',state:'truncated'},stderr:{text:null,state:'missing'}}]},e,'main');
 for(const text of [':inventory','逾時','退出碼 12','已保存的歷史證據','已截斷','未捕捉','&lt;command&gt;'])
  assert.ok(html.includes(text),text);
 assert.match(html,/<pre>\$ &lt;command&gt;<\/pre>.*<pre>out<\/pre>/);
 assert.match(html,/<time[^>]*class="recipe-transcript-exit-time" title="退出碼 12">/);
 assert.doesNotMatch(html,/>×<\/span>/);
 assert.doesNotMatch(html,/<command>|<details|<summary/);
});
test('command headers show the host and toggle at the timestamp, with recipe titles at transitions',()=>{
 const items=['inventory/one','inventory/one','inventory/two'].map((reference,id)=>({
  id:String(id),host:'node',reference,source:'console',status:'completed',exitcode:0,started_at:'2026-11-24T08:00:00Z',command:{text:'command '+id},
  stdout:{text:'output '+id,state:'captured'}
 }));
 const html=renderCommandRows({items},e,'main',new Map([['inventory/one','One'],['inventory/two','Two']]),new Set(['0']));
 assert.equal((html.match(/data-copy-command/g)||[]).length,3);
 assert.equal((html.match(/data-fold-command/g)||[]).length,3);
 assert.doesNotMatch(html,/recipe-transcript-exit-time/);
 assert.match(html,/<header class="recipe-transcript-header"><div class="recipe-transcript-meta"><span class="recipe-transcript-host">node<\/span><button[^>]+data-fold-command[^>]*><time[^>]*>[^<]+<\/time><\/button><\/div><button[^>]+data-copy-command/);
 assert.doesNotMatch(html,/↓|↑/);
 assert.equal((html.match(/inventory\/one/g)||[]).length,1);
 assert.match(html,/<strong>One<\/strong><code>inventory\/one<\/code>/);
 assert.match(html,/<strong>Two<\/strong><code>inventory\/two<\/code>/);
 assert.equal((html.match(/data-command-output hidden/g)||[]).length,2);
 assert.match(html,/aria-controls="recipe-command-output-0" aria-expanded="true"/);
 assert.match(html,/aria-controls="recipe-command-output-1" aria-expanded="false".*id="recipe-command-output-1" data-command-output hidden/);
});
test('recipe headings show recorded accounts and mark changes in effective user',()=>{
 const stamp=second=>`2026-11-24T08:00:0${second}Z`;
 const routine=(username,start,end)=>({actor:{username},started_at:stamp(start),completed_at:stamp(end),status:'success'});
 const tasks=[
  {host_id:'first',reference:'inventory',result:{routine_evidence:[routine('operator',1,2),routine('root',3,5)]}},
  {host_id:'second',reference:'inventory',result:{routine_evidence:[routine('other',1,5)]}},
  {host_id:'first',reference:'workflow',result:{identity_evidence:[{role:'ssh',username:'login'}]}},
  {host_id:'first',reference:'unverified',identity:{login_user:'configured'},result:{
   execution_identity:{verified:false,actual:{username:'unverified'}}}}
 ];
 const account=commandAccounts(tasks,'first');
 const items=[['inventory',1],['inventory',2],['inventory',3],['workflow',4],['unverified',5]].map(([reference,second],index)=>{
  const row={id:String(index),reference,started_at:stamp(second),source:'console'};
  return {...row,account:account(row)};
 });
 const html=renderCommandRows({items},e,'main');
 assert.equal((html.match(/recipe-transcript-account/g)||[]).length,3);
 assert.match(html,/執行帳號 <code>operator<\/code>.*執行帳號 <code>root<\/code>.*SSH 帳號 <code>login<\/code>/);
 assert.doesNotMatch(html,/<code>other<\/code>|configured|執行帳號 <code>unverified<\/code>/);
 assert.equal(account({reference:'inventory',started_at:stamp(6)}),null);
});

function transcriptPanel(){
 const host={value:'first',addEventListener(name,handler){this[name]=handler;}};
 const rows={innerHTML:'',scrollTop:0,scrollHeight:500,clientHeight:300,querySelectorAll:()=>[],
  addEventListener(name,handler){this[name]=handler;}};
 const status={textContent:''};
 const nodes={'[data-trace-host]':host,'[data-trace-rows]':rows,'[data-trace-status]':status};
 const panel={innerHTML:'',ownerDocument:{defaultView:null},querySelector:key=>nodes[key]};
 return {panel,host,rows};
}

test('command river defaults to all hosts and ignores stale responses while switching filters',async()=>{
 const {panel,host,rows}=transcriptPanel();
 const requests=[];
 const respond=new Map();
 const payload=name=>({status:'success',items:[{id:name,source:'console',host:name,reference:':inventory',
  status:'completed',exitcode:0,command:{text:name},stdout:{text:'sample',state:'captured'},stderr:{text:'',state:'captured'}}]});
 const load=mountCommandRiver(panel,{profile:'main',id:'run',e,hosts:['first','second'],
  isLive:()=>false,alive:()=>true,api:path=>{
   requests.push(path);
   const selected=new URL(path,'http://localhost').searchParams.get('host');
   return requests.length===1?Promise.resolve({status:'success',items:[...payload('first').items,...payload('second').items]}):new Promise(done=>respond.set(selected,done));
  }});
 assert.match(panel.innerHTML,/>主機河道<\/h3><select data-trace-host aria-label="選擇主機"><option value="">全部<\/option><option value="first">first<\/option><option value="second">second<\/option><\/select>/);
 assert.equal(host.value,'');
 assert.doesNotMatch(panel.innerHTML,/data-trace-recipe|<label/);
 await load();
 assert.match(rows.innerHTML,/<pre>\$ first<\/pre>/);
 assert.match(rows.innerHTML,/<pre>\$ second<\/pre>/);
 assert.doesNotMatch(rows.innerHTML,/recipe-transcript-stderr|退出碼 0|完成/);
 const output={hidden:true};
 const block={dataset:{commandId:'first'},querySelector:()=>output};
 const attributes={};
 const timestampButton={closest:()=>block,hasAttribute:name=>name==='data-fold-command',
  setAttribute:(name,value)=>{attributes[name]=value;}};
 const clickTimestamp=()=>rows.click({target:{closest:()=>timestampButton}});
 await clickTimestamp();
 assert.equal(output.hidden,false);
 assert.equal(attributes['aria-expanded'],'true');
 await clickTimestamp();
 assert.equal(output.hidden,true);
 assert.equal(attributes['aria-expanded'],'false');
 host.value='second';host.change();
 assert.match(rows.innerHTML,/正在讀取 second 的河道/);
 assert.doesNotMatch(rows.innerHTML,/<pre>\$ first<\/pre>/);
 host.value='first';host.change();
 assert.match(rows.innerHTML,/正在讀取 first 的河道/);
 respond.get('first')(payload('first'));
 respond.get('second')(payload('second'));
 await new Promise(done=>setImmediate(done));
 assert.match(rows.innerHTML,/<pre>\$ first<\/pre>/);
 assert.doesNotMatch(rows.innerHTML,/正在讀取|<pre>\$ second<\/pre>/);
 host.value='';host.change();
 assert.match(rows.innerHTML,/正在讀取所有主機的河道/);
 respond.get(null)({status:'success',items:[...payload('first').items,...payload('second').items]});
 await new Promise(done=>setImmediate(done));
 assert.match(rows.innerHTML,/<pre>\$ first<\/pre>.*<pre>\$ second<\/pre>/);
 assert.deepEqual(requests.map(path=>new URL(path,'http://localhost').searchParams.get('host')),[null,'second','first',null]);
});
test('scrolling up prepends older commands to the same transcript',async()=>{
 const {panel,rows}=transcriptPanel();
 const requests=[];
 const item=(id)=>({id,source:'console',reference:':inventory',command:{text:id}});
 const load=mountCommandRiver(panel,{profile:'main',id:'run',e,hosts:['first'],
  isLive:()=>false,alive:()=>true,api:async path=>{
   const offset=new URL(path,'http://localhost').searchParams.get('offset');
   requests.push(offset);
   return {status:'success',total:2,items:[item(offset==='0'?'newest':'earliest')]};
  }});
 await load();
 assert.match(rows.innerHTML,/newest/);
 assert.doesNotMatch(rows.innerHTML,/earliest/);
 rows.scrollTop=0;rows.scroll();
 await new Promise(done=>setImmediate(done));
 assert.match(rows.innerHTML,/<pre>\$ earliest<\/pre>.*<pre>\$ newest<\/pre>/);
 rows.scroll();
 assert.deepEqual(requests,['0','1']);
});
test('long Console output is read inline without a separate block link',async()=>{
 const {panel,rows}=transcriptPanel();
 const full='a'.repeat(16384)+'<tail>';
 const reads=[];
 let releaseOutput;
 const delayedOutput=new Promise(resolve=>{releaseOutput=resolve;});
 const load=mountCommandRiver(panel,{profile:'main',id:'run',e,hosts:['first'],
  isLive:()=>false,alive:()=>true,api:async path=>{
   const url=new URL(path,'http://localhost');
   if(url.pathname.endsWith('/commands'))return {status:'success',items:[{
    id:'cmd',session_id:'record',source:'console',reference:':inventory',status:'completed',exitcode:0,
    command:{text:'echo sample',block_id:'command'},stdout:{text:'preview',state:'captured',block_id:'output',preview_truncated:true}
   }]};
   assert.equal(url.pathname,'/api/v1/console-sessions/record/blocks/output/content');
   const offset=Number(url.searchParams.get('offset'));
   if(offset===0)await delayedOutput;
   const text=full.slice(offset,offset+Number(url.searchParams.get('limit')));
   reads.push(offset);
   return {text,total_bytes:full.length,next_offset:offset+text.length};
  }});
 const initial=load();
 await new Promise(done=>setImmediate(done));
 assert.match(rows.innerHTML,/<pre>\$ echo sample<\/pre>/);
 assert.match(rows.innerHTML,/僅顯示預覽/);
 releaseOutput();
 await initial;
 await load();
 assert.match(rows.innerHTML,/<pre>\$ echo sample<\/pre>.*<pre>a+&lt;tail&gt;<\/pre>/);
 assert.doesNotMatch(rows.innerHTML,/<a |僅顯示預覽|preview/);
 assert.deepEqual(reads,[0,16384]);
});
test('task cards start closed, retain a host link in the summary and share one progress river',()=>{
 const html=renderRun({...run([task({state:'running'}),task({host_id:'other'}),task({state:'queued'}),task({state:'failed'})]),state:'running',progress_events:[{received_at:'2026-11-18T01:02:03Z',host_id:'node',references:['hardware'],text:'<unsafe>'}]},e);
 assert.equal((html.match(/id="recipe-shared-progress"/g)||[]).length,1);
 assert.equal((html.match(/class="recipe-progress"/g)||[]).length,1);
 assert.match(html,/href="#recipe-command-river" data-river-host="node"/);
 assert.match(html,/aria-hidden="true">↻<\/span> 執行中/);
 assert.match(html,/aria-hidden="true">○<\/span> 等待/);
 assert.match(html,/aria-hidden="true">×<\/span> 已結束 · 失敗/);
 for(const index of [0,2,3])assert.match(html,new RegExp(`data-task-index="${index}"`));
 assert.doesNotMatch(html,/data-task-index="1"|執行完成<\/span>/);
 assert.doesNotMatch(html,/<details[^>]*\sopen|<unsafe>|查看主機系統全貌|活動與紀錄 →|保存資料 →/);
 assert.match(html,/&lt;unsafe&gt;/);
 assert.match(html,/href="\/logs\?profile=main">← 活動與紀錄/);
 assert.doesNotMatch(html,/href="\/recipe-plate\?profile=main">執行餐盤/);
 assert.doesNotMatch(html,/history=1|← Recipes/);
});
test('unfinished tasks name collection, retention and downstream failures separately',()=>{
 const partial=task({state:'partial',result:{status:'partial',reason_code:'value_not_reported',collection_gaps:[{properties:['hardware.serial'],reason_code:'value_not_reported'}]}});
 const stored=task({host_id:'storage',result:{status:'success',retention:{status:'failed'},content_update:{status:'failed'}}});
 const html=renderRun(run([partial,stored,task()]),e);
 assert.match(html,/aria-hidden="true">!<\/span> 有未能蒐集的資料/);
 assert.doesNotMatch(html,/data-task-index="2"/);
 assert.doesNotMatch(html,/recipe-run-problems|data-open-task|未完成項目 · 2 個任務/);assert.match(html,/有未能蒐集的資料/);assert.match(html,/結果處理有問題/);assert.match(html,/hardware.serial/);assert.match(html,/來源未提供數值/);assert.match(html,/保存：失敗/);assert.match(html,/後續呈現／通知：失敗/);
 assert.equal(taskIssues(task()).length,0);
 assert.equal(taskIssues(task({result:{status:'success',content_update:{status:'skipped'}}})).length,0);
});
test('clean success moves generated reports out of the task cards',()=>{
 const reportId='reports/saved/result.json';
 const html=renderRun(run([
  task({result:{status:'success',reports:[{result_id:reportId}]}}),
  task({result:{status:'success',retention:{status:'unknown'}}}),
  task({result:{status:'success',children:[{status:'partial'}]}})
 ]),e);
 assert.match(html,/<h3>報告成果<\/h3>.*report=reports%2Fsaved%2Fresult.json/);
 assert.doesNotMatch(html,/data-task-index="0"/);
 assert.match(html,/data-task-index="1".*資料保存：未能確認/);
 assert.match(html,/data-task-index="2".*結果處理有問題/);
});

test('shared timeout keeps worker status and separately links a saved collection',()=>{
 const interrupted=task({state:'failed',composition:true,reason_code:'worker_deadline',
  started_at:'2026-11-24T01:34:10Z',completed_at:'2026-11-24T01:44:10Z',local_termination:'confirmed',result:null});
 const page=run([interrupted,{...interrupted,reference:'system'}]);
 const html=renderRun(page,e,{savedResults:{0:{result:{status:'success',retention_status:'stored',
  completed_at:'2026-11-24T01:34:30Z',result_id:'observations/hardware.json',association:'matched'}}}});
 assert.match(html,/共用工作逾時/);
 assert.match(html,/已保存採集結果/);
 assert.match(html,/已保存至 Retention/);
 assert.match(html,/result=observations%2Fhardware.json/);
 assert.doesNotMatch(html,/已結束 · 失敗|沒有可讀取的已保存欄位明細/);
});

test('publication failure is shown separately from complete execution',()=>{
 const page={...run([task()]),state:'completed',publication:{status:'failed'}};
 const html=renderRun(page,e);
 assert.match(html,/本次執行 · 已結束/);
 assert.match(html,/<h3>執行結果<\/h3>.*<p role="status">發布狀態 失敗/);
 assert.doesNotMatch(html,/id="recipe-stop"|data-task-index=/);
 const active=renderRun({...page,state:'running'},e);
 assert.match(active,/id="recipe-stop">停止執行<\/button>/);
});

test('run view polls background publication after the execution has finished',async()=>{
 let html='',timer;
 const root={isConnected:true,querySelector:()=>null,querySelectorAll:()=>[],
  set innerHTML(value){html=value;},get innerHTML(){return html;}};
 const page={...run([task()]),state:'completed'};
 let reads=0;
 await mountRecipeRun(root,{profile:'main',id:'run',e,
  api:async()=>({...page,publication:{status:++reads===1?'publishing':'success'}}),
  setTimer:callback=>{timer=callback;return 1;}});
 assert.match(html,/背景發布中/);
 timer();
 await new Promise(done=>setImmediate(done));
 assert.match(html,/<h3>執行結果<\/h3>/);
 assert.doesNotMatch(html,/發布狀態/);
 assert.equal(reads,2);
});
test('saved diagnosis supplies exact missing fields without changing stored outcomes',()=>{
 const partial=task({state:'partial',result:{status:'partial',result_path:'/private/profile/observations/result.json'}});
 assert.equal(taskResultId(partial),'observations/result.json');
 const html=renderRun(run([partial]),e,{diagnoses:{'observations/result.json':{data:{coverage_gaps:[{properties:['hardware.uuid','hardware.serial'],reason_code:'permission_denied'}],issues:[]}}}});
 assert.match(html,/hardware.uuid、hardware.serial/);assert.match(html,/權限不足/);assert.match(html,/有未能蒐集的資料/);
});
test('successful empty ESXi network queries have their own sources beside any gaps',()=>{
 const partial=task({state:'partial',result:{status:'partial',result_id:'observations/network.json'}});
 const html=renderTaskBody(partial,run([partial]),e,{diagnoses:{'observations/network.json':{data:{
  ipv6_empty:{source_id:'ipv6'},
  network_empty:[{source_id:'routes',stack:'defaultTcpipStack',family:'ipv6'},
   {source_id:'services',stack:'custom',property:'network.listening_endpoints'}],
  coverage_gaps:[{properties:['network.dns_servers'],reason_code:'value_not_reported'}],
 }}}});
 assert.match(html,/<\/table><p>已查詢 defaultTcpipStack 的 IPv6 路由，結果為空。 <button[^>]*data-source-id="routes"/);
 assert.match(html,/<p>已查詢 custom 的 監聽與綁定端點，結果為空。 <button[^>]*data-source-id="services"/);
 assert.match(html,/<p>已查詢 VMkernel IPv6，未回報位址。 <button[^>]*data-source-id="ipv6"/);
});
test('shared progress interleaves hosts in recorded receive order with time on every line',()=>{
 const events=[['node','first\nsecond\n'],['other','middle'],['node','last']].map(([host_id,text],i)=>({host_id,text,sequence:i+1,received_at:'2026-11-18T01:02:03Z',references:['a','b']}));
 events[0].stage='collect';events[2].stage='save:1';
 const progress=sharedProgress({progress_events:events,progress_truncated:true});
 const lines=progress.text.split('\n');
 assert.equal(lines.length,4);
 assert.match(lines[0],/09:02:03.*node · \[採集\] · a、b · first/);
 assert.match(lines[1],/09:02:03.*node · \[採集\] · a、b · second/);
 assert.match(lines[2],/other · a、b · middle/);
 assert.match(lines[3],/node · \[保存\] · a、b · last/);
 assert.equal(progress.truncated,true);
 assert.equal(sharedProgress({progress_events:[]}).text,'');
 assert.match(sharedProgress({tasks:[task({progress:'old'})]}).text,/未保存依接收順序/);
});
test('history uses read-only saved runs with exact profile and stable run links',async()=>{
 const root={innerHTML:''},calls=[];
 await mountRecipeRunHistory(root,{profile:'qa&profile',e,api:async path=>{calls.push(path);return {items:[{id:'saved-id',state:'running',created_at:'2026-11-11T00:00:00Z'}],total:1};}});
 assert.deepEqual(calls,['/api/v1/recipe-runs?profile=qa%26profile']);
 assert.match(root.innerHTML,/run=saved-id/);assert.match(root.innerHTML,/關閉瀏覽器/);assert.match(root.innerHTML,/qa%26profile/);
});
class Element {
 constructor(dataset={}){this.dataset=dataset;this.events={};this.open=false;this.scrollTop=0;this.scrollHeight=100;this.clientHeight=40;this.textContent='';}
 addEventListener(name,fn){this.events[name]=fn;}
 querySelector(selector){if(selector==='.recipe-task-body')return this.body??={innerHTML:''};return null;}
 scrollIntoView(){}
}
test('polling preserves expanded task cards and does not follow progress when scrolled up',async()=>{
 let nodes={},timer,rootRenders=0;
 const overview={set innerHTML(value){nodes['#recipe-shared-progress']=new Element();}};
 const results={set innerHTML(value){nodes['#recipe-task-0']=new Element({taskIndex:'0'});}};
 const root={isConnected:true,querySelector:s=>nodes[s]||null,querySelectorAll:s=>s==='details[data-task-index][open]'?Object.values(nodes).filter(n=>n.dataset?.taskIndex!==undefined&&n.open):s==='details[data-task-index]'?[nodes['#recipe-task-0']]:[],set innerHTML(value){
  rootRenders++;
  nodes={'[data-run-overview]':overview,'[data-run-results]':results};
  overview.innerHTML='';results.innerHTML='';
 }};
 const data={...run([task({state:'running'})]),state:'running'};
 await mountRecipeRun(root,{profile:'main',id:'run',e,api:async()=>data,setTimer:fn=>{timer=fn;return 1;}});
 nodes['#recipe-task-0'].open=true;nodes['#recipe-shared-progress'].scrollTop=10;
 await timer();await new Promise(done=>setImmediate(done));
 assert.equal(nodes['#recipe-task-0'].open,true);assert.equal(nodes['#recipe-shared-progress'].scrollTop,10);
 assert.equal(rootRenders,1);
 root.isConnected=false;
});

test('operation workflows link their generated saved reports without exposing paths or HTML',()=>{
 const result={status:'partial',reports:[{result_id:'reports/11111111111111111111111111111111/result.json',status:'partial'}],retention:{status:'success'}};
 const html=renderRun({profile:'main',state:'completed_with_gaps',tasks:[{host_id:'node',reference:'system/software/check/package-security',state:'partial',result}]},e);
 assert.match(html,/開啟產生的報告/);assert.match(html,/report=reports%2F11111111111111111111111111111111%2Fresult.json/);
 assert.match(html,/target="_blank" rel="noopener"/);
});

test('incomplete summaries load on expansion only and isolate each host',async()=>{
 const partial=task({state:'partial',result:{status:'partial',observation_run_id:'obs',result_id:'result'}});
 const other=task({host_id:'other',state:'partial',result:{status:'partial',observation_run_id:'obs',result_id:'other-result'}});
 const saved={id:'obs',title:'Meal',summary:{total_hosts:2,completed_hosts:0,incomplete_hosts:2,issues:[{host_id:'node',status:'partial',reason_code:'node-only'},{host_id:'other',status:'partial',reason_code:'other-only'}]}};
 let nodes={},html='',calls=[];
 const root={isConnected:true,querySelector:s=>nodes[s]||null,querySelectorAll:s=>s==='details[data-task-index][open]'?Object.values(nodes).filter(n=>n.open):s==='details[data-task-index]'?Object.values(nodes):[],set innerHTML(v){html=v;nodes={'#recipe-task-0':new Element({taskIndex:'0'}),'#recipe-task-1':new Element({taskIndex:'1'})};},get innerHTML(){return html;}};
 await mountRecipeRun(root,{profile:'main',id:'run',e,api:async path=>{
  calls.push(path);
  return path.includes('/workspace/logs?')?{items:[saved]}:path.includes('/results/diagnosis?')?{host_id:'node',coverage_gaps:[],issues:[]}:run([partial,other]);
 }});
 assert.equal(calls.length,1);assert.doesNotMatch(html,/node-only|other-only/);
 const firstNode=nodes['#recipe-task-0'],otherNode=nodes['#recipe-task-1'];
 nodes['#recipe-task-0'].open=true;nodes['#recipe-task-0'].events.toggle();
 await new Promise(done=>setImmediate(done));
 assert.equal(calls.length,3);assert.match(calls.find(p=>p.includes('/workspace/logs?')),/host_id=node/);
 assert.equal(nodes['#recipe-task-0'].open,true);assert.equal(nodes['#recipe-task-1'].open,false);
 assert.equal(nodes['#recipe-task-0'],firstNode);assert.equal(nodes['#recipe-task-1'],otherNode);
 const first=firstNode.body.innerHTML;
 assert.match(first,/node-only/);assert.doesNotMatch(first,/other-only/);
 assert.match(first,/未完成原因/);
});

test('host result explains advisory waiting once and omits redundant totals and raw JSON',()=>{
 const partial=task({host_id:'synthetic-host',state:'partial',result:{status:'partial',observation_run_id:'obs',result_id:'saved',retention:{status:'stored'},content_update:{status:'success'},internal_evidence:'DO_NOT_RENDER_RAW'}});
 const item={summary:{total_hosts:1,completed_hosts:0,incomplete_hosts:1,issues:[{host_id:'synthetic-host',status:'partial',stages:[{stage:'collection',status:'success'},{stage:'advisories',status:'failed',reason_code:'advisory_cache_wait_deadline'},{stage:'report',status:'partial',reason_code:'package_security_report_incomplete'}],packages:{collected_count:42,complete:true},gaps:['advisory_cache_wait_deadline']},{host_id:'other',reason_code:'OTHER_HOST'}]}};
 const html=renderTaskBody(partial,run([partial]),e,{activities:{'["obs","synthetic-host"]':item},diagnoses:{saved:{data:{coverage_gaps:[],issues:[],notes:['No specific failure evidence']}}}});
 assert.equal((html.match(/等待其他工作釋放公告快取逾時/g)||[]).length,1);
 assert.match(html,/公告資料不足，弱點報告未能完成判讀/);
 assert.match(html,/42 筆已安裝套件紀錄/);assert.match(html,/不是弱點數/);assert.match(html,/不代表全部已完成比對/);
 assert.doesNotMatch(html,/操作結果：|保存：已保存|後續呈現／通知：成功/);
 assert.doesNotMatch(html,/主機：完成|本主機未完成項目摘要|詳細回執與來源證據|DO_NOT_RENDER_RAW|OTHER_HOST|No specific failure evidence|advisory_cache_wait_deadline/);
 const unknown=renderTaskBody(partial,run([partial]),e,{activities:{'["obs","synthetic-host"]':{summary:{issues:[{host_id:'synthetic-host',reason_code:'<unknown>'}]}}}});
 assert.match(unknown,/&lt;unknown&gt;/);assert.doesNotMatch(unknown,/<unknown>/);
});

test('host links select the river and cards distinguish action completion from receipt problems',()=>{
 const html=renderRun(run([task({host_id:'synthetic-host',state:'partial'}),task({result:{status:'success',retention:{status:'failed'},content_update:{status:'unknown'}}})]),e);
 assert.match(html,/href="#recipe-command-river" data-river-host="synthetic-host"/);
 assert.match(html,/有未能蒐集的資料/);assert.match(html,/結果處理有問題/);
 assert.match(html,/資料保存：失敗/);assert.match(html,/後續呈現／通知：未能確認/);
 assert.doesNotMatch(html,/完成 · 部分完成|操作結果：|recipe-run-problems|data-open-task/);
});
test('task diagnosis removes a duplicated source probe and retains other probe evidence',()=>{
 const failed=task({state:'failed',result:{result_id:'saved',status:'failed'}});
 const html=renderTaskBody(failed,run([failed]),e,{diagnoses:{saved:{data:{
  coverage_gaps:[{properties:['network.routes'],reason_code:'command_not_found',source_id:'probe-2',has_source_command:true}],
  issues:[
   {stage:'probe',probe_id:'probe-2',reason_code:'command_not_found',command:'duplicate command',exitcode:1},
   {stage:'probe',probe_id:'probe-3',reason_code:'command_not_found',command:'ip -j route show table all',
    exitcode:127,stderr:{text:'/bin/sh: <ip>: command not found',clipped:true}},
  ]
 }}}});
 assert.match(html,/network.routes.*找不到指令.*退出碼 127.*ip -j route show table all/);
 assert.match(html,/data-result-id="saved" data-source-id="probe-2">查看來源命令<\/button>.*<tr id="recipe-source-[^"]+" hidden>/);
 assert.match(html,/&lt;ip&gt;: command not found\n（已截斷）/);
 assert.doesNotMatch(html,/<ip>|duplicate command/);
});

test('task diagnosis hides sample notes repeated by the coverage table',()=>{
 const failed=task({state:'failed',result:{result_id:'saved',status:'failed'}});
 const html=renderTaskBody(failed,run([failed]),e,{diagnoses:{saved:{data:{
  coverage_gaps:[{properties:['network.interfaces.state'],reason_code:'value_not_reported'}],
  issues:[
   {stage:'samples',properties:['network.interfaces.state'],reason_code:'value_not_reported'},
   {stage:'samples',properties:['network.routes'],reason_code:'permission_denied'},
  ],
 }}}});
 assert.match(html,/network.interfaces.state.*來源未提供數值/);
 assert.doesNotMatch(html,/samples：來源未提供數值/);
 assert.match(html,/samples：權限不足/);
});

test('source command expands in the task and reopens from the saved response',async()=>{
 const saved=task({state:'partial',result:{status:'partial',result_id:'observations/known.json'}});
 const card=new Element({taskIndex:'0'});
 card.body={innerHTML:'',querySelectorAll:()=>[]};
 const calls=[];
 let click,reply;
 const root={isConnected:true,innerHTML:'',
  addEventListener(name,handler){if(name==='click')click=handler;},
  querySelector:s=>s==='#recipe-task-0'?card:null,
  querySelectorAll:s=>s==='details[data-task-index]'?[card]:[],
 };
 await mountRecipeRun(root,{profile:'main',id:'run',e,api:async path=>{
  calls.push(path);
  if(path.includes('/results/diagnosis?'))return {coverage_gaps:[
   {properties:['network.routes'],reason_code:'value_not_reported',source_id:'probe-42',has_source_command:true}
  ]};
  if(path.includes('/source-command?'))return new Promise(resolve=>{reply=resolve;});
  return run([saved]);
 }});
 assert.equal(calls.length,1);
 card.open=true;
 card.events.toggle();
 await new Promise(done=>setImmediate(done));
 const panelId=card.body.innerHTML.match(/aria-controls="([^"]+)"/)[1];
 const button={dataset:{sourceHost:'node',resultId:'observations/known.json',sourceId:'probe-42'},
  closest:()=>card,getAttribute:()=>panelId};
 const toggle=()=>click({target:{closest:selector=>selector==='button[data-source-host]'?button:null}});
 const pending=toggle();
 assert.match(card.body.innerHTML,/aria-expanded="true".*正在讀取來源命令/);
 reply({command:{text:'exact command'},stdout:{text:'output <fixture>'},stderr:{text:'detail'},exitcode:1,status:'failed'});
 await pending;
 assert.match(card.body.innerHTML,/<tr id="recipe-source-[^"]+"><td colspan="2">.*exact command.*output &lt;fixture&gt;.*detail.*退出碼 1/);
 await toggle();
 assert.match(card.body.innerHTML,/aria-expanded="false".*<tr id="recipe-source-[^"]+" hidden>/);
 assert.doesNotMatch(card.body.innerHTML,/exact command/);
 await toggle();
 assert.match(card.body.innerHTML,/exact command/);
 assert.deepEqual(calls.filter(path=>path.includes('/source-command?')),
  ['/api/v1/recipe-runs/run/source-command?profile=main&host=node&result_id=observations%2Fknown.json&source_id=probe-42']);
 assert.ok(calls.every(path=>!path.includes('/commands?')));
});
test('completed task slots stay ahead of unfinished slots across updates',()=>{
 const completed=new Set();
 const states=[task({state:'running'}),task({state:'failed',completed_at:'2026-11-24T00:01:00Z'}),task({state:'queued'})];
 const order=()=>[...renderRun({...run(states),state:'running'},e,{completed}).matchAll(/data-task-index="(\d+)"/g)].map(match=>Number(match[1]));
 assert.deepEqual(order(),[1,0,2]);
 states[2]=task({state:'partial',completed_at:'2026-11-24T00:00:00Z'});
 assert.deepEqual(order(),[1,2,0]);
});

test('ended run distinguishes execution duration from publication and sorts by host, recipe, and start',()=>{
 const stamp=minute=>`2026-11-25T02:${minute}:00Z`;
 const card=(host_id,reference,started_at)=>task({host_id,reference,started_at,state:'partial'});
 const page={...run([card('b','a',stamp('33')),card('a','b',stamp('33')),
  card('a','a',stamp('35')),card('a','a',stamp('34')),card('a','a',null)]),
  created_at:stamp('32'),completed_at:'2026-11-25T03:06:42Z',selected_meals:['bundle:fixture'],
  publication:{status:'success',completed_at:'2026-11-25T03:07:09Z'}};
 const html=renderRun(page,e,{completed:new Set([0,1,2])});
 assert.match(html,/<div data-run-overview><nav[^>]*>.*活動與紀錄.*<\/nav>.*本次執行 · 已結束/);
 assert.match(html,/<h3>執行結果<\/h3><p>2 台主機 · 1 份套餐 · 2 道 Recipe · 5 項工作/);
 assert.match(html,/本次執行 · 已結束.*執行結果.*共用執行進度.*id="recipe-command-river"/);
 assert.equal((html.match(/<h3>執行結果<\/h3>/g)||[]).length,1);
 assert.match(html,/執行開始 2026\/11\/25 10:32:00 · 執行結束 2026\/11\/25 11:06:42 · 總耗時 34 分鐘 42 秒/);
 assert.match(html,/執行紀錄狀態<\/strong> 完成 0 · 錯誤 0 · 有未蒐集的資料 5 · 忽略 0/);
 assert.doesNotMatch(html,/發布狀態|11:07:09/);
 assert.deepEqual([...html.matchAll(/data-task-index="(\d+)"/g)].map(match=>Number(match[1])),[3,2,4,1,0]);
 assert.doesNotMatch(renderRun({...page,state:'running'},e),/總耗時/);
});

test('ended run explains omitted successes and shows cleanup only when relevant',()=>{
 const page=run([task(),task({state:'partial',result:{status:'partial'}})]);
 const ordinary=renderRun(page,e);
 assert.match(ordinary,/值得注意的紀錄.*有 1 項工作已正常完成，已從此清單省略/);
 assert.match(ordinary,/有未能蒐集的資料/);
 assert.doesNotMatch(ordinary,/遠端清理|id="recipe-task-0"/);
 assert.match(renderRun({...page,remote_cleanup:'unknown'},e),
  /遠端清理尚未確認.*無法確認遠端命令是否已停止/);
});

test('ESXi fields without equivalent data do not count as collection gaps',()=>{
 const ignored={properties:['metrics.memory_available_bytes','metrics.memory_pressure'],
                reason_code:'esxi_memory_semantics_differ'};
 const gap={properties:['metrics.cpu_utilization_percent'],reason_code:'output_limit'};
 const entry=task({state:'partial',result:{status:'partial',result_id:'saved'}});
 const only={data:{coverage_gaps:[ignored],issue_count:0}};
 const mixed={data:{coverage_gaps:[gap,ignored],issue_count:0}};
 const classified={...entry,only_ignored_fields:true};
 const collapsed=renderRun(run([classified]),e);
 const completed=renderRun(run([classified]),e,{diagnoses:{saved:only}});
 assert.match(collapsed,/完成 · 有忽略欄位/);
 assert.match(collapsed,/完成 1 · 錯誤 0 · 有未蒐集的資料 0/);
 assert.match(completed,/完成 1 · 錯誤 0 · 有未蒐集的資料 0/);
 assert.match(completed,/完成 · 有忽略欄位/);
 assert.match(completed,/<h4>忽略的欄位<\/h4>/);
 assert.doesNotMatch(completed,/<th>未完成欄位<\/th>/);
 const partial=renderRun(run([entry]),e,{diagnoses:{saved:mixed}});
 assert.match(partial,/有未蒐集的資料 1/);
 assert.match(partial,/<th>未完成欄位<\/th>[\s\S]*metrics.cpu_utilization_percent[\s\S]*<h4>忽略的欄位<\/h4>[\s\S]*metrics.memory_available_bytes/);
 const unclassified=renderRun(run([entry]),e,{diagnoses:{saved:only}});
 assert.match(unclassified,/有未蒐集的資料 1/);
});

test('ESXi native load ratios render as collected values with a shared source disclosure',()=>{
 const platformFields={properties:['metrics.load_1m','metrics.load_5m'],reason_code:'esxi_linux_load_not_applicable'};
 const entry=task({state:'success',only_ignored_fields:true,result:{status:'success',result_id:'saved',collection_gaps:[platformFields]}});
 const data={coverage_gaps:[platformFields],issue_count:0,esxi_load_samples:[1,5].map(window=>({
  property:'metrics.esxi.cpu_load_ratio_'+window+'m',value_text:'0.01',
  observed_at:'2026-11-25T08:48:36Z',source_id:'esxtop',has_source_command:true
 }))};
 const page=renderRun(run([entry]),e,{diagnoses:{saved:{data}}});
 assert.match(page,/<h4>已採集資料<\/h4>.*metrics\.esxi\.cpu_load_ratio_1m.*0\.01.*metrics\.esxi\.cpu_load_ratio_5m/);
 assert.equal((page.match(/data-source-id="esxtop"/g)||[]).length,1);
 assert.doesNotMatch(page,/<th>未完成欄位<\/th>/);
});

test('bare-metal ESXi is shown as N/A while an unconfirmed environment remains visible',()=>{
 const base={properties:['system.virtualization'],source_id:'probe',has_source_command:true};
 const entry=task({state:'success',result:{status:'success',result_id:'saved',
  collection_gaps:[{...base,reason_code:'esxi_virtualization_bare_metal'}]}});
 const bare=renderRun(run([entry]),e);
 assert.match(bare,/完成 · 有忽略欄位/);
 assert.match(bare,/忽略（N\/A）· ESXi 裸機/);
 assert.match(bare,/查看來源命令/);
 const unknown=renderRun(run([{...entry,state:'partial',result:{...entry.result,status:'partial',
  collection_gaps:[{...base,reason_code:'esxi_virtualization_unconfirmed'}]}}]),e);
 assert.match(unknown,/未確認 · ESXi 的執行環境證據不足/);
 assert.match(unknown,/有未蒐集的資料 1/);
});

test('ignored storage capacity shows the device ID in the reason column',()=>{
 const entry=task({state:'success',result:{status:'success',result_id:'saved',collection_gaps:[{
  properties:['storage.block_devices.size'],devices:['eui.fixture'],reason_code:'esxi_processor_capacity_not_applicable',
 }]}});
 const html=renderRun(run([entry]),e);
 assert.match(html,/<td>storage\.block_devices\.size<\/td><td>[^<]+<br>裝置 <code>eui\.fixture<\/code><\/td>/);
});

test('partial storage coverage shows how many devices actually returned a value',()=>{
 const entry=task({state:'partial',result:{status:'partial',result_id:'saved',collection_gaps:[{
  properties:['storage.block_devices.mountpoint'],devices:['disk0','disk1'],reason_code:'value_not_reported',
  device_coverage:{collected:10,missing:2},
 }]}});
 const html=renderRun(run([entry]),e);
 assert.match(html,/部分裝置缺值（10 個已取得，2 個缺值）<br>來源未提供數值<br>裝置 <code>disk0、disk1<\/code>/);
});

test('a stop request is pending until the plate reaches the terminal stopped state',()=>{
 const page=run([task()]);
 const pending=renderRun({...page,state:'stopping'},e);
 assert.match(pending,/本次執行 · 已送出停止請求/);
 assert.doesNotMatch(pending,/id="recipe-stop"|<h3>執行結果<\/h3>/);
 const stopped=renderRun({...page,state:'stopped',completed_at:'2026-11-25T03:06:42Z'},e);
 assert.match(stopped,/本次執行 · 已停止.*<h3>執行結果<\/h3>/);
 assert.match(stopped,/執行紀錄狀態<\/strong> 完成 1/);
 assert.doesNotMatch(stopped,/id="recipe-stop"|本次執行 · 已結束/);
});
