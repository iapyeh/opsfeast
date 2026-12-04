import {renderTaskActivity} from './activity-summary.mjs';
import {mountCommandRiver,renderSourceCommand} from './recipe-command-river.mjs';
import {linuxOnlySkip,states} from './locales/recipe-menu-zh-TW.mjs';
import {deviceCoverageText,emptyNetworkScope} from './locales/workspace-zh-TW.mjs';
const url=(path,profile,extra={})=>path+'?'+new URLSearchParams({profile,...extra});
import {formatDateTime} from './i18n.mjs';
export const isActiveRun=run=>['running','stopping'].includes(run.state);
const time=value=>value?formatDateTime(value):'—';
const label=value=>states[value]||value||'未回報';
const stopRunStatus={stopping:'已送出停止請求',stopped:'已停止'};
const publicationLabels={queued:'等待執行結束或背景派送',publishing:'背景發布中',
 failed:'失敗',skipped:'略過',unknown:'結果未知'};
const publicationActive=run=>['queued','publishing'].includes(run.publication?.status);
function executionDuration(start,end){
 const elapsed=Date.parse(end)-Date.parse(start);
 if(!Number.isFinite(elapsed)||elapsed<0)return '—';
 const seconds=Math.floor(elapsed/1000);
 const hours=Math.floor(seconds/3600),minutes=Math.floor(seconds/60)%60;
 return [hours&&`${hours} 小時`,minutes&&`${minutes} 分鐘`,`${seconds%60} 秒`].filter(Boolean).join(' ');
}
function renderPublication(run,e){
 const publication=run.publication;
 if(!publication||publication.status==='success')return '';
 const note=publication.status==='failed'?'請查看此 Profile 的 consumer 派送紀錄。'
  :publication.status==='unknown'?'服務中斷，請查看 consumer 派送紀錄以確認已發生的效果。':'';
 return `<p role="status">發布狀態 ${e(publicationLabels[publication.status]||'未回報')}${publication.completed_at?' · '+e(time(publication.completed_at)):''}</p>${note?`<p class="field-hint">${note}</p>`:''}`;
}
function renderExecutionResult(run,tasks,counts,publication,e){
 const statuses=new Map();
 for(const task of tasks){
  const state=onlyIgnoredFields(task)?'success':task.state;
  statuses.set(state,(statuses.get(state)||0)+1);
 }
 const primary=[['success','完成'],['failed','錯誤'],['partial','有未蒐集的資料'],['skipped','忽略']];
 const summary=[
  ...primary.map(([state,title])=>`${title} ${statuses.get(state)||0}`),
  ...[...statuses].filter(([state])=>!primary.some(([known])=>state===known))
   .map(([state,count])=>`${label(state)} ${count}`),
 ].join(' · ');
 const startedAt=run.started_at||run.created_at;
 return `<section class="panel" data-result-key="execution-result"><h3>執行結果</h3><p>${e(counts)}</p><p>執行開始 ${e(time(startedAt))} · 執行結束 ${e(time(run.completed_at))} · 總耗時 ${e(executionDuration(startedAt,run.completed_at))}</p><p><strong>執行紀錄狀態</strong> ${e(summary)}</p>${publication}</section>`;
}
function renderRemoteCleanup(run,e){
 const status=run.remote_cleanup;
 const messages=[];
 if(status==='unknown')messages.push('遠端清理尚未確認，本機 worker 的終止狀態無法確認遠端命令是否已停止。');
 else if(status&&status!=='not_applicable')messages.push('遠端清理狀態 '+status+'。');
 if(run.recovery)messages.push('服務重啟後沒有重試此工作。');
 return messages.length?`<p class="field-hint" data-result-key="cleanup">${e(messages.join(''))}</p>`:'';
}
const reasons={esxi_processor_capacity_not_applicable:'忽略（N/A）· Processor 裝置不適用容量欄位',esxi_virtualization_bare_metal:'忽略（N/A）· ESXi 裸機',esxi_virtualization_unconfirmed:'未確認 · ESXi 的執行環境證據不足',network_not_collected:'本次未採集',esxi_linux_load_not_applicable:'忽略（N/A）· ESXi 採用 metrics.esxi.cpu_load_ratio_* 欄位',esxi_load_normalized:'已查詢 ESXi 負載比值，單位與工作數不同',macos_metric_no_equivalent_source:'目前的 macOS 探測未提供可對應的指標',esxi_memory_semantics_differ:'ESXi 未提供同義的可用記憶體或 PSI 指標',esxi_inodes_not_collected:'本次未執行 ESXi inode 查詢',esxi_swap_pool_not_collected:'ESXi swap 容量缺少已確認的同義來源',storage_scope_incomplete:'部分儲存來源未能採集',budget_exhausted:'採集時間用盡，未執行查詢',probe_or_parse_failed:'查詢或解析失敗',ipv6_not_collected:'本次未採集 IPv6',value_not_reported:'來源未提供數值',platform_unsupported:'平台不支援',not_supported:'不支援',not_attempted:'未採集',command_failed:'採集命令失敗',permission_denied:'權限不足',root_unavailable:'無法取得所需權限',worker_deadline:'執行逾時',stop_requested:'已停止',worker_output_limit:'結果超過大小限制',invalid_worker_output:'結果格式無法讀取',routine_meal_with_gaps:'部分採集未完成'};
const reason=value=>value==='command_not_found'?'找不到指令':reasons[value]||value||'未提供原因';
const ignoredReasons=new Set(['esxi_processor_capacity_not_applicable','esxi_virtualization_bare_metal','esxi_memory_semantics_differ','esxi_swap_pool_not_collected','esxi_load_normalized','esxi_linux_load_not_applicable']);
const isIgnoredField=row=>ignoredReasons.has(row.reason_code);
const fieldRows=(task,diagnosis)=>diagnosis?.data?.coverage_gaps||task.result?.collection_gaps||[];
function onlyIgnoredFields(task){
 const result=task.result,rows=result?.collection_gaps||[];
 if(!['partial','success'].includes(task.state)||(result?.status&&result.status!==task.state))return false;
 const ignored=task.only_ignored_fields??(rows.length>0&&rows.every(isIgnoredField));
 return ignored&&!task.reason_code&&!task.local_termination&&
  !result?.execution_errors?.length&&!result?.connection_evidence?.execution_errors?.length&&
  !result?.children?.some(child=>endedProblems.has(child.status))&&
  !['retention','content_update'].some(key=>Object.hasOwn(receiptIssues,result?.[key]?.status));
}
const endedProblems=new Set(['partial','failed','unsupported','skipped','stopped','interrupted']);
const receiptIssues={failed:'失敗',partial:'未完整',error:'失敗',unknown:'未能確認'};
const taskStatusSymbols=new Map([
 ['failed','×'],['stopped','■'],['interrupted','■'],['skipped','–'],['unsupported','–'],
 ['running','↻'],['queued','○'],
]);
export function taskIssues(task) {
 const issues=[];
 if(endedProblems.has(task.state))issues.push(label(task.state));
 if(task.result?.status&&endedProblems.has(task.result.status)&&task.result.status!==task.state)issues.push('採集：'+label(task.result.status));
 for(const [field,title] of [['retention','保存'],['content_update','後續呈現／通知']]){
  if(Object.hasOwn(receiptIssues,task.result?.[field]?.status))issues.push(title+'：'+label(task.result[field].status));
 }
 if(task.result?.children?.some(child=>endedProblems.has(child.status)))issues.push('部分 Recipe 未完成');
 if(Array.isArray(task.result?.collection_gaps)&&task.result.collection_gaps.length&&!issues.length)issues.push('採集欄位未齊全');
 if(issues.length&&(task.reason_code||task.result?.reason_code))issues.push(reason(task.reason_code||task.result.reason_code));
 return issues;
}
export function taskResultId(task) {
 if(task.kind==='report')return null;
 if(typeof task.result?.result_id==='string')return task.result.result_id;
 return typeof task.result?.result_path==='string'?task.result.result_path.split('/').slice(-2).join('/'):null;
}
function interruptedSharedWorker(task,run) {
 return task.composition&&['worker_deadline','worker_stage_deadline','stop_requested'].includes(task.reason_code)&&
  run.tasks.some(other=>other.composition&&other.reference!==task.reference&&
   other.host_id===task.host_id&&other.started_at===task.started_at);
}
function sharedWorkerOutcome(task){
 if(task.reason_code==='stop_requested')return '共用工作已停止';
 return task.reason_code==='worker_stage_deadline'?'共用工作階段逾時':'共用工作逾時';
}
function savedCollection(run,e,evidence){
 if(!evidence)return '<p>展開後查找此次工作已保存的採集結果。</p>';
 if(evidence.loading)return '<p role="status">正在查找已保存的採集結果…</p>';
 if(evidence.error)return '<p role="alert">無法查找已保存的採集結果。</p>';
 const result=evidence.result;
 if(!result)return '<p>找不到可核對為此次工作的已保存採集結果。</p>';
 return `<section><h4>已保存採集結果 · ${e(label(result.status))}</h4><p>結果完成於 ${e(time(result.completed_at))}${['stored','already_stored'].includes(result.retention_status)?' · 已保存至 Retention':''}</p>${result.association==='matched'?'<p class="field-hint">依這次的主機、共用批次成員及執行時間核對。</p>':''}<a class="record-time" href="${e(url('/logs',run.profile,{result:result.result_id}))}">查看已採集欄位與結果診斷 →</a></section>`;
}
export function sharedProgress(run) {
 if(!Array.isArray(run.progress_events))return {text:'此紀錄未保存依接收順序排列的進度。',truncated:false};
 const phases={prepare:'準備',collect:'採集',rebuild:'重建 Retention',close:'批次結案',
  receipt:'記錄執行結果',publish:'發布'};
 const text=run.progress_events.flatMap(event=>{
  const phase=event.stage?.startsWith('save:')?'保存':phases[event.stage];
  return event.text.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
   .map(line=>`[${time(event.received_at)}] ${event.host_id||'本機報告'} · ${phase?`[${phase}] · `:''}${event.references.join('、')} · ${line}`);
 }).join('\n');
 return {text,truncated:!!run.progress_truncated};
}

function gaps(task,diagnosis,e,{hasActivity=false,sourceCommands}={}) {
 const rows=fieldRows(task,diagnosis);
 const resultId=taskResultId(task);
 const canShowSource=row=>row.has_source_command&&row.source_id&&task.host_id&&resultId;
 const sourceDisclosure=(row,index)=>{
  if(!canShowSource(row))return {};
  const id='recipe-source-'+encodeURIComponent(JSON.stringify([resultId,row.source_id,index]));
  const state=sourceCommands?.get(id);
  const open=!!state?.open;
  const content=!open?'':state.entry?renderSourceCommand(state.entry,e):state.error
   ?'<p role="alert">無法讀取來源命令。收合後可再試一次。</p>'
   :'<p role="status">正在讀取來源命令…</p>';
  return {id,open,content,button:`<button type="button" class="recipe-source-toggle" aria-expanded="${open}" aria-controls="${e(id)}" data-source-host="${e(task.host_id)}" data-result-id="${e(resultId)}" data-source-id="${e(row.source_id)}">${open?'收合來源命令':'查看來源命令'}</button>`};
 };
 const renderTable=(entries,title)=>entries.length?`<table><thead><tr><th>${title}</th><th>原因</th></tr></thead><tbody>${entries.map(([row,index])=>{
  const fields=e((row.properties||[]).join('、')||row.property||'未列出欄位');
  const why=e(reason(row.reason_code));
  const scope=deviceCoverageText(row);
  const {id,open,content,button}=sourceDisclosure(row,index);
  const devices=row.devices?.length?`<br>裝置 <code>${e(row.devices.join('、'))}</code>${row.omitted_devices?`（另有 ${e(row.omitted_devices)} 個）`:''}`:'';
  return `<tr><td>${fields}</td><td>${scope?e(scope)+'<br>':''}${why}${button?' '+button:''}${devices}</td></tr>${id?`<tr id="${e(id)}"${open?'':' hidden'}><td colspan="2">${content}</td></tr>`:''}`;
 }).join('')}</tbody></table>`:'';
 const indexed=rows.map((row,index)=>[row,index]);
 const table=renderTable(indexed.filter(([row])=>!isIgnoredField(row)),'未完成欄位');
 const ignored=renderTable(indexed.filter(([row])=>isIgnoredField(row)),'忽略欄位');
 const load=diagnosis?.data?.esxi_load_samples||[];
 const loadSources=[...new Map(load.filter(canShowSource).map(row=>[row.source_id,row])).values()];
 const collected=load.length?'<h4>已採集資料</h4><table><thead><tr><th>欄位</th><th>比值</th><th>採樣時間</th></tr></thead><tbody>'+
  load.map(row=>`<tr><td><code>${e(row.property)}</code></td><td>${e(row.value_text)}</td><td>${e(time(row.observed_at))}</td></tr>`).join('')+
  '</tbody></table>'+loadSources.map((row,index)=>{
   const source=sourceDisclosure(row,'esxi-load-'+index);
   return `<p>${source.button}</p><div id="${e(source.id)}"${source.open?'':' hidden'}>${source.content}</div>`;
  }).join(''):'';
 const empty=diagnosis?.data?.ipv6_empty;
 const emptyQueries=(diagnosis?.data?.network_empty||[]).map(scope=>({...scope,message:emptyNetworkScope(scope)}));
 if(empty)emptyQueries.push({...empty,message:'已查詢 VMkernel IPv6，未回報位址。'});
 const emptyNotices=emptyQueries.map((scope,index)=>{
  const source=sourceDisclosure({...scope,has_source_command:true},'empty-'+index);
  return `<p>${e(scope.message)}${source.button?' '+source.button:''}</p>${source.id?`<div id="${e(source.id)}"${source.open?'':' hidden'}>${source.content}</div>`:''}`;
 }).join('');
 const issues=(diagnosis?.data?.issues||[]).filter(issue=>{
  if(issue.stage==='probe'&&rows.some(row=>canShowSource(row)&&
   row.source_id===issue.probe_id&&row.reason_code===issue.reason_code))return false;
  if(issue.stage!=='samples'||!issue.properties?.length)return true;
  return !issue.properties.every(property=>rows.some(row=>
   row.reason_code===issue.reason_code&&(row.properties||[row.property]).includes(property)));
 }).map(issue=>{
  const command=Array.isArray(issue.command)?issue.command.join(' '):issue.command;
  const stderr=issue.stderr;
  return `<li>${e(issue.stage==='probe'?'探測':issue.stage||'採集')}：${e(reason(issue.reason_code))}${issue.error_type?' · '+e(issue.error_type):''}${Number.isInteger(issue.exitcode)?` · 退出碼 ${e(issue.exitcode)}`:''}${command?`<pre class="log-content">${e(command)}</pre>`:''}${stderr?.text?`<pre class="log-content">${e(stderr.text)}${stderr.clipped||issue.stderr_truncated?'\n（已截斷）':''}</pre>`:''}</li>`;
 }).join('');
 if(hasActivity&&!table&&!ignored&&!collected&&!issues&&!emptyNotices&&!diagnosis?.loading&&!diagnosis?.error)return '';
 return `<section class="recipe-task-gaps">${collected}${table||issues||(!ignored&&!collected)?'<h4>未完成欄位與原因</h4>':''}${table}${ignored?'<h4>忽略的欄位</h4>'+ignored:''}${emptyNotices}${issues?`<ul>${issues}</ul>`:''}${diagnosis?.loading?'<p role="status">正在讀取已保存的欄位明細…</p>':diagnosis?.error?'<p role="alert">無法讀取已保存的明細，請重新整理後再試。</p>':!table&&!ignored&&!collected&&!issues?`<p>${diagnosis?.data?'原結果沒有記錄可辨識的未完成欄位；請參閱回執與原因。':taskResultId(task)?'展開此任務後讀取已保存的未完成明細。':'此任務沒有可讀取的已保存欄位明細。'}</p>`:''}${(diagnosis?.data?.notes||[]).map(note=>`<p class="field-hint">${e(note)}</p>`).join('')}${diagnosis?.data?.omitted_coverage_groups||diagnosis?.data?.omitted_count?'<p>明細超過顯示範圍，完整資料仍保留在原結果中。</p>':''}</section>`;
}
export function taskReceiptProblems(task,e) {
 const receipts=task.result||{};
 const problems=[['retention','資料保存'],['content_update','後續呈現／通知']]
  .filter(([key])=>Object.hasOwn(receiptIssues,receipts[key]?.status))
  .map(([key,title])=>title+'：'+receiptIssues[receipts[key].status]);
 return problems.length?`<p class="recipe-receipt-problems" role="status">${e(problems.join(' · '))}</p>`:'';
}
function taskReports(task,run,e){
 const result=task.result;
 if(!result)return '';
 const link=(id,text)=>`<a class="button" target="_blank" rel="noopener" href="${e(url('/recipe-plate',run.profile,{report:id}))}">${text} →</a>`;
 const reportId=result.result_id||result.result_path?.split('/').slice(-3).join('/');
 return (result.artifacts?.length&&reportId?link(reportId,'開啟報告成果'):'')+
  (result.reports||[]).map(report=>link(report.result_id,'開啟產生的報告')).join('');
}
export function renderTaskBody(task,run,e,{diagnoses={},activities={},savedResult,sourceCommands}={}) {
 const issues=taskIssues(task),id=taskResultId(task),result=task.result,activity=activities[JSON.stringify([result?.observation_run_id,task.host_id])];
 if(!result&&interruptedSharedWorker(task,run)){
  return `<p>${e(time(task.started_at))} → ${e(time(task.completed_at))}</p><p>${sharedWorkerOutcome(task)}，餐盤未收到共用批次的完整執行回執。</p>${task.worker_stage_label?`<p>最後階段：${e(task.worker_stage_label)}</p>`:''}${task.local_termination==='confirmed'?'<p>本機 worker 已終止。餐盤未確認遠端清理。</p>':''}${savedCollection(run,e,savedResult)}`;
 }
 return `<p>${e(time(task.started_at))} → ${e(time(task.completed_at))}</p>${task.reason_code&&(!activity||activity.loading||activity.error)?`<p>${e(reason(task.reason_code))}</p>`:''}${task.local_termination?`<p>本機 worker 終止：${e(task.local_termination)}；遠端清理未知。</p>`:''}${activity?`<section class="recipe-task-activity"><h4>未完成原因</h4>${activity.loading?'<p role="status">正在讀取本主機摘要…</p>':activity.error?'<p role="alert">無法讀取未完成項目摘要，請重新整理後再試。</p>':renderTaskActivity(activity,task.host_id,{e})}</section>`:''}${issues.length?gaps(task,diagnoses[id],e,{hasActivity:!!activity&&!activity.loading&&!activity.error,sourceCommands}):''}${result?`${taskReceiptProblems(task,e)}${taskReports(task,run,e)}${result.children?.length?`<ul>${result.children.map(c=>`<li>${e(c.recipe?.reference||'未知 recipe')} · ${e(label(c.status))}</li>`).join('')}</ul>`:''}`:''}`;
}
function taskOrder(tasks,completed,active) {
 if(!active){
  const start=task=>{
   const timestamp=Date.parse(task.started_at);
   return Number.isFinite(timestamp)?timestamp:Infinity;
  };
  return [...tasks.keys()].sort((a,b)=>{
   const left=tasks[a],right=tasks[b];
   return (left.host_id||'').localeCompare(right.host_id||'','en')||
    (left.reference||'').localeCompare(right.reference||'','en')||start(left)-start(right)||a-b;
  });
 }
 const ready=tasks.flatMap((task,index)=>!completed.has(index)&&
  !['queued','running','stopping','skipped'].includes(task.state)?[index]:[]);
 ready.sort((a,b)=>String(tasks[a].completed_at||'').localeCompare(String(tasks[b].completed_at||''))||a-b);
 for(const index of ready)completed.add(index);
 return [...completed,...[...tasks.keys()].filter(index=>!completed.has(index))];
}

function renderRunSections(run,e,{diagnoses={},activities={},savedResults={},sourceCommands,completed=new Set()}={}) {
 const tasks=run.tasks||[];
 const active=isActiveRun(run),progress=sharedProgress(run);
 const order=taskOrder(tasks,completed,active);
 const hostLink=task=>task.host_id?`<a href="#recipe-command-river" data-river-host="${e(task.host_id)}">${e(task.host_id)}</a>`:'本機報告';
 const showTask=task=>task.state!=='success'||taskIssues(task).length>0||!!task.local_termination;
 const visible=order.filter(index=>showTask(tasks[index]));
 const successful=tasks.length-visible.length;
 const recordsHeading=tasks.length?`<div data-result-key="task-heading"><h3>${active?'工作進度與注意事項':'值得注意的紀錄'}</h3><p class="field-hint">${visible.length?(active?'下方列出等待中、執行中及有狀況的工作。':'下方列出有資料未能蒐集、執行失敗或略過等需要留意的工作。'):'這次執行沒有需要留意的工作。'}${successful?`有 ${successful} 項工作已正常完成，已從此清單省略。`:''}</p></div>`:'';
 const reports=(active?tasks:order.map(index=>tasks[index])).flatMap(task=>{
  if(showTask(task))return [];
  const links=taskReports(task,run,e);
  return links?[`<li>${e(task.host_id?task.host_id+' · ':'')}${e(task.title||task.reference)} ${links}</li>`]:[];
 }).join('');
 const running=tasks.filter(t=>t.state==='running').length,queued=tasks.filter(t=>t.state==='queued').length;
 const hosts=new Set(tasks.map(task=>task.host_id).filter(Boolean)).size;
 const recipes=new Set(tasks.map(task=>task.reference).filter(Boolean)).size;
 const meals=new Set(run.selected_meals||[]).size;
 const counts=[`${hosts} 台主機`,meals&&`${meals} 份套餐`,`${recipes} 道 Recipe`,`${tasks.length} 項工作`,
  run.threads&&`${run.threads} threads`].filter(Boolean).join(' · ');
 const navigation=`<nav class="recipe-actions" aria-label="餐盤導覽"><a class="button" href="${e(url('/logs',run.profile))}">← 活動與紀錄</a></nav>`;
 const publication=renderPublication(run,e);
 const runStatus=stopRunStatus[run.state]||(active?'進行中':'已結束');
 const overview=`${navigation}<div class="page-heading"><div><h2>本次執行 · ${runStatus}</h2>${active?`<p>${e(time(run.created_at))} · ${e(counts)}</p>`:''}</div>${run.state==='running'?'<button class="button danger-button" id="recipe-stop">停止執行</button>':''}</div>${active?'<p class="field-hint">Web 服務持續運作時，關閉瀏覽器不會停止執行；可從活動與紀錄的時間連結回到本頁。</p>':renderExecutionResult(run,tasks,counts,publication,e)}<section class="panel recipe-shared-river"><h3>共用執行進度 <small>${running} 項執行中 · ${queued} 項等待</small></h3><pre class="recipe-progress" id="recipe-shared-progress" tabindex="0">${e(progress.text||'尚無 runner 進度輸出。')}</pre><p class="field-hint">依接收順序顯示時間、主機與任務${progress.truncated?'；僅顯示保留範圍內的最近輸出':''}。${active?'主機進入保存或重建階段後，該主機的命令河道會等到有新的採集命令時才更新。':''}</p></section>`;
 const results=`${active&&publication?`<section class="panel" data-result-key="publication"><h3>結果發布</h3>${publication}</section>`:''}${reports?`<section class="panel" data-result-key="reports"><h3>報告成果</h3><ul>${reports}</ul></section>`:''}${renderRemoteCleanup(run,e)}${recordsHeading}${visible.map(index=>{
  const task=tasks[index];
  if(task.state==='skipped'&&task.reason_code==='linux_required'){
   return `<div class="panel recipe-task recipe-task-skipped" id="recipe-task-${index}"><span>${hostLink(task)} · ${e(task.reference)}</span><span class="recipe-task-status" data-state="skipped">${linuxOnlySkip}</span></div>`;
  }
  const ignoredOnly=onlyIgnoredFields(task);
  const state=ignoredOnly?'完成 · 有忽略欄位':interruptedSharedWorker(task,run)?sharedWorkerOutcome(task):task.state==='running'?'執行中':task.state==='success'?'結果處理有問題':task.state==='partial'?'有未能蒐集的資料':task.state==='queued'?'等待':`已結束 · ${label(task.state)}`;
  const symbol=ignoredOnly?'–':taskStatusSymbols.get(task.state)||'!';
  return `<details class="panel recipe-task" data-task-index="${index}" id="recipe-task-${index}"><summary><span>${hostLink(task)} · ${e(task.reference)}</span><span class="recipe-task-status" data-state="${e(ignoredOnly?'success':task.state)}"><span class="recipe-task-status-symbol" aria-hidden="true">${symbol}</span> ${e(state)}</span></summary><div class="recipe-task-body">${renderTaskBody(task,run,e,{diagnoses,activities,savedResult:savedResults[index],sourceCommands})}</div></details>`;
 }).join('')}`;
 const commands=tasks.some(task=>task.host_id)?'<section class="panel recipe-command-river" id="recipe-command-river"></section>':'';
 return {overview,commands,results};
}

function runMarkup({overview,commands,results}){
 return `<div data-run-overview>${overview}</div>${commands}<div data-run-results>${results}</div>`;
}

export function renderRun(run,e,options){
 return runMarkup(renderRunSections(run,e,options));
}

function updateRunResults(container,markup){
 const template=container.ownerDocument?.createElement('template');
 if(!template){container.innerHTML=markup;return;}
 template.innerHTML=markup;
 const key=node=>node.id||node.dataset.resultKey;
 const previous=new Map([...container.children].map(node=>[key(node),node]));
 let cursor=container.firstElementChild;
 for(const desired of [...template.content.children]){
  let node=previous.get(key(desired));
  if(!node||node.tagName!==desired.tagName)node=desired;
  else if(node.innerHTML!==desired.innerHTML)node.innerHTML=desired.innerHTML;
  if(node!==cursor)container.insertBefore(node,cursor);
  cursor=node.nextElementSibling;
 }
 while(cursor){
  const node=cursor;
  cursor=node.nextElementSibling;
  node.remove();
 }
}

export async function mountRecipeRun(root,{profile,id,e,api,setTimer=setTimeout}) {
 let run,diagnoses={},activities={},savedResults={};const key=Symbol('run');root.recipeRunView=key;
 let commandPanel,refreshCommands,commandsWereActive,lastResults;
 const completed=new Set();
 const observedTasks=new WeakSet();
 const sourceCommands=new Map();
 const alive=()=>root.recipeRunView===key&&root.isConnected!==false;
 root.addEventListener?.('click',async event=>{
  if(!alive())return;
  const toggle=event.target.closest('button[data-source-host]');
  if(toggle){
   const index=Number(toggle.closest('details[data-task-index]').dataset.taskIndex);
   const panelId=toggle.getAttribute('aria-controls');
   const state=sourceCommands.get(panelId)||{};
   const {sourceHost,resultId,sourceId}=toggle.dataset;
   state.open=!state.open;
   sourceCommands.set(panelId,state);
   const load=state.open&&!state.entry&&!state.loading;
   if(load){state.loading=true;state.error=false;}
   updateTask(index,panelId);
   if(load){
    const query=new URLSearchParams({profile,host:sourceHost,result_id:resultId,source_id:sourceId});
    try{state.entry=await api('/api/v1/recipe-runs/'+id+'/source-command?'+query);}
    catch{state.error=true;}
    finally{
     state.loading=false;
     if(alive()&&state.open)updateTask(index);
    }
   }
   return;
  }
  const link=event.target.closest('a[data-river-host]');
  if(!link||!refreshCommands)return;
  event.preventDefault();
  refreshCommands.selectHost(link.dataset.riverHost);
 });
 const updateTask=(index,focusId)=>{
  const body=root.querySelector('#recipe-task-'+index)?.querySelector('.recipe-task-body');
  if(!body)return;
  const focused=body.ownerDocument?.activeElement;
  if(!focusId&&focused?.matches('button[data-source-host]')&&body.contains(focused))focusId=focused.getAttribute('aria-controls');
  body.innerHTML=renderTaskBody(run.tasks[index],run,e,{diagnoses,activities,savedResult:savedResults[index],sourceCommands});
  if(focusId)[...body.querySelectorAll('button[data-source-host]')].find(button=>button.getAttribute('aria-controls')===focusId)?.focus({preventScroll:true});
 };
 const render=()=>{
  const opened=[...root.querySelectorAll('details[data-task-index][open]')];
  const open=new Set(opened.map(node=>node.dataset.taskIndex));
  const view=root.ownerDocument?.defaultView;
  const anchor=opened.find(node=>{
   const bounds=node.getBoundingClientRect?.();
   return bounds&&bounds.bottom>0&&bounds.top<view?.innerHeight;
  });
  const anchorTop=anchor?.getBoundingClientRect().top;
  const previous=root.querySelector('#recipe-shared-progress'),scroll=previous?.scrollTop||0,atEnd=!previous||previous.scrollHeight-previous.clientHeight-scroll<32;
  const sections=renderRunSections(run,e,{diagnoses,activities,savedResults,sourceCommands,completed});
  const overview=root.querySelector('[data-run-overview]'),results=root.querySelector('[data-run-results]');
  // Leave the host selector mounted while the browser's native menu is open.
  if(overview&&results){
   overview.innerHTML=sections.overview;
   if(lastResults!==sections.results)updateRunResults(results,sections.results);
  }else root.innerHTML=runMarkup(sections);
  lastResults=sections.results;
  const commandSlot=root.querySelector('#recipe-command-river');
  if(commandSlot){
   if(!commandPanel){
    commandPanel=commandSlot;
    const hosts=[...new Set(run.tasks.map(task=>task.host_id).filter(Boolean))].sort();
    const titles=new Map(run.tasks.filter(task=>task.title).map(task=>[task.reference,task.title]));
    refreshCommands=mountCommandRiver(commandPanel,{profile,id,e,api,alive,hosts,titles,tasks:()=>run.tasks,isLive:()=>isActiveRun(run)});
   }
   refreshCommands(commandsWereActive&&!isActiveRun(run));
   commandsWereActive=isActiveRun(run);
  }
  const river=root.querySelector('#recipe-shared-progress');if(river)river.scrollTop=atEnd?river.scrollHeight:scroll;
  root.querySelector('#recipe-stop')?.addEventListener('click',async()=>{await api('/api/v1/recipe-runs/'+id+'/stop',{profile});await load();});
  root.querySelectorAll('details[data-task-index]').forEach(node=>{
   if(open.has(node.dataset.taskIndex))node.open=true;
   if(observedTasks.has(node))return;
   observedTasks.add(node);
   node.addEventListener('toggle',()=>{
    if(!node.open||node.isConnected===false)return;
    const index=Number(node.dataset.taskIndex),task=run.tasks[index],resultId=taskResultId(task);
    if(!task.result&&interruptedSharedWorker(task,run)&&!Object.hasOwn(savedResults,index)){
     savedResults[index]={loading:true};updateTask(index);
     api('/api/v1/recipe-runs/'+id+'/tasks/'+index+'/saved-result?'+new URLSearchParams({profile}))
      .then(data=>{savedResults[index]={result:data.saved_result};})
      .catch(()=>{savedResults[index]={error:true};})
      .finally(()=>{if(alive())updateTask(index);});
     return;
    }
    if(!taskIssues(task).length)return;
    const observation=task.result?.observation_run_id,activityKey=JSON.stringify([observation,task.host_id]);
    const reads=[];
    if(observation&&!Object.hasOwn(activities,activityKey)){
     activities[activityKey]={loading:true};
     reads.push(api('/api/v1/workspace/logs?'+new URLSearchParams({profile,item_id:observation,host_id:task.host_id,limit:'1'}))
      .then(data=>{activities[activityKey]=data.items?.find(item=>item.id===observation)||{error:true};})
      .catch(()=>{activities[activityKey]={error:true};}));
    }
    if(resultId&&!Object.hasOwn(diagnoses,resultId)){
     diagnoses[resultId]={loading:true};
     reads.push(api('/api/v1/results/diagnosis?'+new URLSearchParams({profile,result_id:resultId,limit:'50'}))
      .then(data=>{diagnoses[resultId]={data};}).catch(()=>{diagnoses[resultId]={error:true};}));
    }
    if(!reads.length)return;
    updateTask(node.dataset.taskIndex);
    Promise.all(reads).then(()=>{
     if(!alive())return;
     updateTask(node.dataset.taskIndex);
    });
   });
  });
  if(anchor){
   const next=root.querySelector('#recipe-task-'+anchor.dataset.taskIndex);
   if(next)view.scrollBy(0,next.getBoundingClientRect().top-anchorTop);
  }

 };
 let timer=null;
 const load=async()=>{
  const current=await api('/api/v1/recipe-runs/'+id+'?'+new URLSearchParams({profile}));
  if(!alive())return;run=current;render();
  if((isActiveRun(run)||publicationActive(run))&&timer===null)timer=setTimer(()=>{timer=null;if(alive())load().catch(error=>{root.querySelector('#recipe-shared-progress').textContent=error.message;});},1500);
 };
 await load();
}
export async function mountRecipeRunHistory(root,{profile,e,api}) {
 const data=await api('/api/v1/recipe-runs?'+new URLSearchParams({profile}));
 root.innerHTML=`<h2>執行紀錄</h2><p><a href="${e(url('/recipe-plate',profile))}">← 執行餐盤</a></p><p class="field-hint">關閉瀏覽器後可由此重新開啟執行中或已結束的餐盤；查看紀錄不會重新執行。</p>${data.items.length?`<ul class="recipe-run-history">${data.items.map(row=>`<li><a href="${e(url('/recipe-plate',profile,{run:row.id}))}">${e(time(row.created_at))} · ${e(stopRunStatus[row.state]||label(row.state))} →</a></li>`).join('')}</ul>`:'<p>尚無執行紀錄。</p>'}${data.total>data.items.length?'<p>目前顯示最近 100 筆執行紀錄。</p>':''}`;
}
