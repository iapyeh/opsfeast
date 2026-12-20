import {uiIcon} from './ui-icons.mjs';
import c, {deviceCoverageText,emptyNetworkScope} from './locales/workspace-zh-TW.mjs';
import {formatDateTime} from './i18n.mjs';
import {mountRecipeMenu} from './recipe-menu.mjs';
import {mountRecipeCatalog} from './recipe-catalog.mjs';
export const workspaceCopy = c;
export const workspacePaths = Object.keys(c.titles);
import {workspaceUrl} from './workspace-url.mjs';
export {workspaceUrl} from './workspace-url.mjs';
import {renderActivitySummary} from './activity-summary.mjs';
export {renderActivitySummary} from './activity-summary.mjs';
export function renderShellWarnings({profileLinkReset,siteLoadFailed,m,e}) {
  const s=m.shell;
  const warnings=[];
  if(profileLinkReset)warnings.push(s.profileReset);
  if(siteLoadFailed)warnings.push(m.site.loadError);
  return warnings.map(message=>`<div class="notice" role="alert"><span class="notice-mark" aria-hidden="true">i</span><span>${e(message)}</span><span class="notice-label">${e(s.previewNumber)}</span></div>`).join('');
}
export function mountMobileMenu(menu) {
  menu.addEventListener('click', () => {
    menu.setAttribute('aria-expanded', String(menu.getAttribute('aria-expanded') !== 'true'));
  });
}

export function mountSidebarToggle(sidebar, toggle, {storage, labels}) {
  const preference = "opsfeast.sidebar.collapsed";
  let collapsed = false;
  try { collapsed = storage?.getItem(preference) === "true"; } catch { /* Continue without persistence. */ }

  function render() {
    const label = collapsed ? labels.expandSidebar : labels.collapseSidebar;
    sidebar.toggleAttribute("data-collapsed", collapsed);
    toggle.setAttribute("aria-expanded", String(!collapsed));
    toggle.setAttribute("aria-label", label);
    toggle.title = label;
    toggle.innerHTML = uiIcon(collapsed ? "sidebarExpand" : "sidebarCollapse");
  }

  toggle.addEventListener("click", () => {
    collapsed = !collapsed;
    render();
    try { storage?.setItem(preference, String(collapsed)); } catch { /* Keep the current layout. */ }
  });
  render();
}

const state=value=>{
  if(typeof value==='string')return c.states[value]||value;
  if(value&&typeof value==='object'&&!Array.isArray(value)&&Object.values(value).every(count=>Number.isInteger(count)&&count>=0))
    return Object.entries(value).map(([name,count])=>(c.states[name]||name)+' '+count).join(' · ')||c.unknown;
  return JSON.stringify(value??c.unknown);
};
const time=value=>{try{return value?formatDateTime(value):c.unknown;}catch{return String(value??c.unknown);}};
const json=value=>JSON.stringify(value,null,2);
const statusBadge=(value,e)=>{
  const tone=(value&&typeof value==='object'&&value.failed>0)||['failed','error','critical'].includes(value)?'danger':['partial','warning','blocked'].includes(value)?'warning':['success','done','resolved'].includes(value)?'success':'neutral';
  return `<span class="data-state data-state-${tone}">${e(state(value))}</span>`;
};
export function table(headers, rows, e, {selection=false,afterRow}={}) {
  return rows.length?`<div class="table-scroll"><table class="roadmap-table"><thead><tr>${selection?'<th scope="col"><label class="activity-select-all"><input type="checkbox" data-activity-all> 全選</label></th>':''}${headers.map(value=>`<th scope="col">${e(value)}</th>`).join('')}</tr></thead><tbody>${rows.map((row,index)=>`<tr>${row.map(value=>`<td>${value}</td>`).join('')}</tr>${afterRow?.(index)||''}`).join('')}</tbody></table></div>`:`<p role="status">${e(c.empty)}</p>`;
}
function objects(items,e) {
  return items.length?items.map(item=>`<article class="attention-row"><span class="priority">${e(state(item.severity||item.priority||'unknown'))}</span><div><h3>${e(item.title)}</h3><p>${statusBadge(item.status,e)} · ${e(item.source?.host_id||c.unknown)}</p><p>${e(item.body||'')}</p><small>${e(time(item.updated_at))}</small></div></article>`).join(''):`<p role="status">${e(c.empty)}</p>`;
}
function activityStatus(item,e) {
  if(item.status==='interrupted')return '';
  if((item.activity_kind==='plate'||item.web_run_id)
      &&['completed','completed_with_gaps','success','partial','failed'].includes(item.status))return '';
  const hasHostCounts=item.source==='recipe'&&item.activity_kind!=='observation'&&item.summary?.total_hosts>0;
  return hasHostCounts&&['success','partial'].includes(item.status)?'':statusBadge(item.status,e);
}
function recipeSummaries(item,e) {
  const rows=item.recipe_summaries||[];
  if(!rows.length)return '';
  if(rows.length===1&&rows[0].recipe_reference===item.recipe_reference)return `<p>${e(rows[0].text)}</p>`;
  return `<ul>${rows.map(row=>`<li><strong>${e(row.host_id)} · ${e(row.recipe_reference)}</strong> ${e(row.text)}</li>`).join('')}</ul>`;
}
function workspaceLinks(profile,e) {
  return (target,label,extra={},newTab=false)=>`<a ${newTab?'target="_blank" rel="noopener" ':''}href="${e(workspaceUrl(target,profile,extra))}">${e(label)}</a>`;
}
function activityResultLinks(rows,link,e) {
  if (!rows?.length) return '<p>尚無已保存的主機結果。</p>';
  return `<ul>${rows.map(row=>`<li>${link('/logs',row.host_id+' · '+state(row.status)+' · '+c.diagnosis,{result:row.result_id},true)}${row.recipe_reference?` <code>${e(row.recipe_reference)}</code>`:''}${row.river_url?' · '+link(row.river_url,'河道',{},true):''}</li>`).join('')}</ul>`;
}
let activityGridSequence=0;
export function createActivityResultsGrid(w2grid,box,entry,profile,e,open=url=>window.open(url,'_blank','noopener')){
  const byHost=new Map();
  const links=entry.result_links||[];
  links.forEach(row=>{
    const host=row.host_id||c.unknown, summary=row.recipe_id==='recipe-meal';
    if(!byHost.has(host))byHost.set(host,[]);
    byHost.get(host).push({
      recipe:summary?'':row.recipe_reference||row.recipe_id||entry.recipe_reference||c.unknown,
      title:summary?'餐盤彙總':row.recipe_title||'',
      collection:row.status==='success'?'全部':'部分',result:row.result_id,
    });
  });
  // W2Grid uses the record ID to break ties. Keep the default host and Recipe order for tied rows.
  const idWidth=String(links.length).length;
  const recordId=(kind,index)=>kind+'-'+String(index).padStart(idWidth,'0');
  let resultIndex=0;
  const records=[...byHost].sort(([a],[b])=>a.localeCompare(b)).map(([host,children],index)=>{
    children.sort((a,b)=>Number(!a.recipe)-Number(!b.recipe)||a.recipe.localeCompare(b.recipe));
    children.forEach(row=>{row.recid=recordId('result',resultIndex++);});
    return {recid:recordId('host',index),host,w2ui:{children}};
  });
  const views={
    tree:{records,sortData:[]},
    flat:{
      records:records.flatMap(({host,w2ui})=>w2ui.children.map(row=>({...row,host}))),
      sortData:[{field:'recipe',direction:'asc'}],
    },
  };
  let view='tree';
  const grid=new w2grid({
    name:'activityResults'+ ++activityGridSequence,
    msgNoRecords:'尚無已保存的主機結果。',
    fixedBody:false,
    multiSelect:false,
    show:{toolbar:true,toolbarSearch:false,toolbarReload:false,emptyRecords:false,lineNumbers:true},
    toolbar:{items:[
      {id:'open-result',type:'button',text:'開啟結果',disabled:true},
      {type:'break'},
      {id:'tree',type:'radio',group:'view',text:'樹狀',checked:true},
      {id:'flat',type:'radio',group:'view',text:'平面'},
    ]},
    columns:[
      {field:'host',text:'主機',size:'20%',sortable:true,render:row=>e(row.host||'')},
      {field:'recipe',text:'Recipe 路徑',size:'39%',sortable:true,render:row=>e(row.recipe||'')},
      {field:'title',text:'Recipe 標題',size:'26%',sortable:true,sortMode:'i18n',render:row=>e(row.title||'')},
      {field:'collection',text:'蒐集狀態',size:'15%',sortable:true,render:row=>e(row.collection||'')},
    ],
    records,
    onClick(event){
      const row=grid.get(event.detail.recid);
      if(!row?.w2ui?.children?.length)return;
      event.preventDefault();
      grid.selectNone();
      grid.toggle(row.recid);
      syncToolbar();
    },
    onDblClick(event){
      const row=grid.get(event.detail.recid);
      if(row?.w2ui?.children?.length){event.preventDefault();return;}
      if(row?.result)event.done(openSelectedResult);
    },
    onCollapse(event){event.done(syncToolbar);},
    onSelect(event){event.done(syncToolbar);},
    onUnselect(event){event.done(syncToolbar);},
    onToolbar(event){
      if(event.target==='open-result')openSelectedResult();
      else if(event.target==='tree'||event.target==='flat')switchView(event.target);
    },
  });
  const selectedResult=()=>{
    const [selected]=grid.getSelection();
    return selected===undefined?null:grid.get(selected);
  };
  function openSelectedResult(){
    const row=selectedResult();
    if(row?.result)open(workspaceUrl('/logs',profile,{result:row.result}));
  }
  function syncToolbar(){
    if(selectedResult()?.result)grid.toolbar.enable('open-result');
    else grid.toolbar.disable('open-result');
  }
  function switchView(next){
    if(view===next)return;
    views[view]={records:grid.records,sortData:grid.sortData};
    view=next;
    grid.selectNone();
    grid.clear(true);
    grid.sortData=views[view].sortData;
    grid.add(views[view].records);
    syncToolbar();
  }
  grid.render(box);
  return grid;
}
function activityResultsToggle(item,e){
  const {completed_hosts,incomplete_hosts,waiting_hosts,total_hosts}=item.summary||{};
  const waiting=waiting_hosts?`／等待 ${e(waiting_hosts)}`:'';
  const counts=total_hosts?`（完成 ${e(completed_hosts)}／未完成 ${e(incomplete_hosts)}${waiting}／共 ${e(total_hosts)} 台）`:'';
  return `<button type="button" class="activity-results-toggle" data-activity-results="${e(item.id)}"
    aria-expanded="false" aria-controls="activity-results-${e(item.id)}">主機結果${counts}</button>`;
}
function activityTimeLink(item,profile,e) {
  const river=item.river_url||(item.source==='console'?item.url:null);
  const href=item.web_run_id?workspaceUrl('/recipe-plate',profile,{run:item.web_run_id})
    :river?workspaceUrl(river,profile):workspaceUrl('/logs',profile,{entry:item.id});
  return `<a class="record-time" target="_blank" rel="noopener" href="${e(href)}">${e(time(item.time))}</a>`;
}
const {activityDateKinds}=c;
function activityType(item) {
  return ['observation','staged'].includes(item.activity_kind)
    ?activityDateKinds.recipe:activityDateKinds[item.activity_kind]||state(item.source);
}
function destinationList(items,e) {
  return `<ul class="setting-rows">${items.map(([url,label,description])=>
    `<li><a class="setting-row" href="${e(url)}"><span><strong>${e(label)}</strong>${description?`<span class="setting-description">${e(description)}</span>`:''}</span><span class="setting-action" aria-hidden="true">→</span></a></li>`
  ).join('')}</ul>`;
}
export function renderData(path,data,{e,profile,recipeScope='all',activitySelection=false}) {
  const link=workspaceLinks(profile,e);
  let html=data.status!=='success'?`<p class="detail-note" role="status">${e(c.partial)}</p>`:'';
  if(path==='/workspace') {
    html+=`<section class="panel workspace-summary-panel"><div><h2>${e(c.hostCount)}</h2><strong class="workspace-host-count">${e(data.host_count)}</strong></div><p class="field-hint">${e(c.summaryNote)}</p></section><div class="roadmap-columns">`;
    for(const [name,kind] of [['notifications','notification'],['todos','todo']]) {
      const component=data.components[name];
      html+=`<section class="panel"><div class="panel-heading"><h2>${e(c[name])}${component.status==='success'?` (${e(component.total)})`:''}</h2>${link('/work',c.all+c[name],{kind})}</div>${component.status==='success'?objects(component.items,e):`<p role="status">${e(c.failed)}</p>`}</section>`;
    }
    const destinations=['hosts','recipes','recipe-plate','retention','logs'].map(key=>[
      workspaceUrl('/'+key,profile),c.links[key],key==='hosts'?c.hostGuide:c.intros['/'+key]
    ]);
    return html+`</div><section><h2>${e(c.shortcuts)}</h2>${destinationList(destinations,e)}</section>`;
  }
  if(path==='/recipes') {
    html+=`<p class="field-hint">${e(c.catalogNote)}</p><details><summary>${e(c.sources)}</summary><pre class="log-content">${e(json(data.sources))}</pre></details>`;
    const target=recipeScope==='bundle'?'/settings/bundle-recipes':recipeScope==='user'?'/settings/recipes':'/recipes';
    return html+table(c.recipeColumns,data.items.map(item=>{
      const title=item.title||item.id;
      const details=`<details class="recipe-evidence"><summary>${e(c.recipeDetails)}</summary><p>${e(item.description||'')}</p><pre class="log-content">${e(json(item))}</pre></details>`;
      const name=link(target,item.reference,{recipe:item.reference});
      return [name+(title&&title!==item.reference?`<small class="field-hint">${e(title)}</small>`:'')+details,
        e(item.version??c.unknown),e(state(item.source)),statusBadge(item.status,e)];
    }),e);
  }
  if(path==='/work')return html+`<p class="field-hint">${e(c.serviceNote)}</p>`+table(c.workColumns,data.items.map(item=>[e(state(item.kind)),`<details><summary>${e(item.title)}</summary><p>${e(item.body||'')}</p><pre class="log-content">${e(json(item))}</pre></details>`,statusBadge(item.status,e),e(item.source?.host_id||c.unknown),e(time(item.updated_at))]),e);
  if(path==='/logs') {
    const canSelect=item=>item.activity_kind;
    const selection=activitySelection&&data.items.some(canSelect);
    const dateDelete=activitySelection&&data.activity_date_delete;
    return html+`<p class="field-hint">${e(c.logsNote)}</p>`
      +(selection||dateDelete?`<form class="filter-bar" data-activity-delete-form aria-label="刪除紀錄">
          <strong class="activity-delete-title">刪除紀錄</strong>
          ${dateDelete?`<label>刪除截止日期（含當天）<input type="date" name="through_date"></label>
          <div class="activity-date-type">
            <label>類型<select name="kind">${Object.entries(activityDateKinds).map(([kind,label])=>`<option value="${kind}">${e(label)}</option>`).join('')}</select></label>
            ${data.activity_interrupt?'<label class="activity-interrupted-filter"><input type="checkbox" name="include_interrupted">含已中斷</label>':''}
          </div>`:''}
          <button type="submit" class="button" data-activity-delete disabled>刪除</button>
          <span class="field-hint">${dateDelete?'日期留空時刪除勾選的紀錄。填寫日期時，依類型及台北時間跨頁預覽。選「全部」或「Recipe」也會檢查沒有對應執行紀錄的舊蒐集資料。 ':''}${selection?'全選僅適用目前頁面。':''}</span>
        </form>`:'')
      +table(c.logColumns,data.items.map(item=>[
    ...(selection?[canSelect(item)?`<input type="checkbox" data-activity-kind="${e(item.activity_kind)}" value="${e(item.id)}" aria-label="${e('選取 '+item.title+' '+time(item.time))}">`:'']:[]),
    activityTimeLink(item,profile,e),e(activityType(item))+(item.status==='interrupted'?' '+statusBadge(item.status,e):''),
    (item.river_url&&!item.web_run_id
      ? `${link(item.river_url,item.title)} ${activityStatus(item,e)}
         ${item.stage?.awaiting_human?'<p>等待人工確認</p>':''}
         ${item.result_links?.length?activityResultLinks(item.result_links,link,e):''}
         ${item.raw_results_cleared?'<span class="data-state data-state-neutral">原始結果已清除</span>':item.results_loaded?'':link('/logs','查看保存結果',{entry:item.id},true)}`
      : item.web_run_id
      ? `${item.recipe_reference?link('/recipes',item.title,{recipe:item.recipe_reference},true):e(item.title)}${item.recipe_reference?`<p class="field-hint"><code>${e(item.recipe_reference)}</code></p>`:''}${activityStatus(item,e)}${activityResultsToggle(item,e)}`
      : `${item.source==='console'?link(item.url,c.history):link('/logs',item.title,{entry:item.id})}${item.recipe_reference?`<p class="field-hint"><code>${e(item.recipe_reference)}</code></p>`:''}${item.activity_kind==='observation'?activityStatus(item,e):''}<details ${item.expanded?'open':''}><summary>${e(item.source==='console'?item.title:item.summary?.incomplete_hosts?'查看未完成項目':'查看摘要')}</summary>${item.activity_kind==='observation'?'':activityStatus(item,e)}${item.details?.interrupted_at?`<p class="field-hint">標記時間 ${e(time(item.details.interrupted_at))}</p>`:''}${renderActivitySummary(item,{e,profile})}${(item.result_links||[]).length?`<details><summary>${e(c.resultCauses)}</summary>${activityResultLinks(item.result_links,link,e)}</details>`:''}<details><summary>原始資料（進階）</summary><pre class="log-content">${e(json(item.details))}</pre></details></details>`
    )+recipeSummaries(item,e)
  ]),e,{selection,afterRow:index=>{
    const item=data.items[index];
    if(!item.web_run_id)return '';
    return `<tr id="activity-results-${e(item.id)}" class="activity-results-row" hidden><td colspan="${c.logColumns.length+Number(!!selection)}"><div class="activity-results-grid"></div></td></tr>`;
  }});
  }

  return html+`<p class="field-hint">${e(c.retentionNote)}</p>`+table(c.retentionColumns,data.items.map(item=>[e(time(item.observed_at)),e(item.host_id),e(item.recipe_reference),e(item.kind),statusBadge(item.status,e)]),e);
}

const activityDeleteErrors={
  activity_execution_in_progress:'這次刪除已被拒絕，未刪除任何資料。選取的紀錄尚未結束，或相關資料仍在寫入或發布。',
  activity_outside_profile:'選取範圍包含其他 Profile 的紀錄或河道參與者。未刪除任何資料。',
  activity_evidence_shared:'其他執行仍持有選取範圍的資料。未刪除任何資料。',
  activity_evidence_invalid:'無法驗證選取範圍的保存紀錄。未刪除任何資料。',
  activity_selection_changed:'選取的紀錄已變更或不在這個 Profile。未刪除任何資料。',
  activity_date_selection_changed:'符合日期的餐盤紀錄已變更，請重新預覽。未刪除任何資料。',
  activity_delete_invalid_date:'請選擇有效日期。',
  activity_delete_invalid_kind:'請選擇有效的活動類型。',
  default_profile_changed_reload:'目前的 Profile 已變更，請重新載入頁面。',
};
const activityDeleteEndpoint='/api/v1/workspace/logs/delete';

async function waitForActivityDelete(fetchImpl,onBusy) {
  let waited=false;
  while(true){
    const response=await fetchImpl(activityDeleteEndpoint+'/status');
    if(!response.ok)throw new Error('status unavailable');
    const {busy,operation}=await response.json();
    if(busy===false)return waited;
    if(busy!==true)throw new Error('invalid status');
    if(!waited)onBusy(operation);
    waited=true;
    await new Promise(resolve=>setTimeout(resolve,1000));
  }
}

const activityBlockerReasons={
  observation_completion_missing:'這次 Recipe 執行仍標記為進行中，缺少完成紀錄。',
  stage_completion_missing:'Recipe 階段缺少完成紀錄。',
  stage_waiting_for_human:'Recipe 階段正在等待人工確認。',
  plate_active:'餐盤正在執行或停止中。',
  plate_completion_missing:'餐盤缺少可驗證的完成紀錄。',
  plate_publication_queued:'餐盤的結果正在等待發布。',
  plate_publishing:'餐盤的結果正在發布。',
  inventory_dispatch_active:'此 Profile 的排程盤點仍在執行。',
  observation_publication_active:'此 Profile 的觀測結果仍在寫入或發布。',
  console_worker_active:'Console 工作行程仍在運行。',
  console_activity_active:'Console 仍有進行中的 Agent 活動。',
  console_form_waiting:'Console 表單仍在等待回覆。',
  console_output_open:'Console 輸出尚未關閉。',
  console_private_input_pending:'Console 仍在等待私密輸入。',
};
function activityBlockerList(result,profile,e) {
  if(!result?.blockers?.length)return '';
  const link=workspaceLinks(profile,e);
  const rows=result.blockers.map(({reason,kind,id,time:stamp,label,stage,plate_id})=>{
    const name=label||({plate:'餐盤',observation:'Recipe 執行',staged:'Recipe 河道',console:'Console 河道'})[kind];
    const target=kind==='observation'?link('/logs',name,{entry:id})
      :kind==='plate'?link('/recipe-plate',name,{run:id})
      :id?link('/console/'+encodeURIComponent(id)+'/history',name):'';
    const fields=[stamp?e(time(stamp)):'',target,stage?e(stage):'',e(activityBlockerReasons[reason]||'此紀錄有未解除的刪除限制。')];
    if(plate_id)fields.push(link('/recipe-plate','所屬餐盤',{run:plate_id}));
    return '<li>'+fields.filter(Boolean).join(' · ')+'</li>';
  });
  const omitted=result.blocker_count-rows.length;
  return '<ul>'+rows.join('')+'</ul>'+(omitted>0?`<p>另有 ${e(omitted)} 項限制。</p>`:'');
}
export function mountActivityDelete(content,{profile,fetchImpl,onResult,onProgress=()=>{},confirmDelete=message=>window.confirm(message)}) {
  const button=content.querySelector('[data-activity-delete]');
  const form=content.querySelector('[data-activity-delete-form]');
  if(!form||!button)return;
  const all=content.querySelector('[data-activity-all]');
  const boxes=[...content.querySelectorAll('[data-activity-kind]')];
  const dateInput=form.elements.namedItem('through_date');
  const typeInput=form.elements.namedItem('kind');
  const interruptedFilter=form.elements.namedItem('include_interrupted');
  const supportsInterrupted=()=>['all','recipe'].includes(typeInput?.value);
  const checked=()=>boxes.filter(box=>box.checked);
  let busy=false;
  const sync=()=>{
    const count=checked().length;
    if(all){
      all.checked=count===boxes.length;
      all.indeterminate=count>0&&count<boxes.length;
      all.disabled=busy;
    }
    for(const control of form.elements)control.disabled=busy;
    button.disabled=busy||(!dateInput?.value&&count===0);
    if(interruptedFilter)interruptedFilter.disabled=busy||!supportsInterrupted();
    for(const box of boxes)box.disabled=busy;
  };
  all?.addEventListener('change',()=>{for(const box of boxes)box.checked=all.checked;sync();});
  for(const box of boxes)box.addEventListener('change',sync);
  form.addEventListener('input',sync);
  form.addEventListener('change',sync);
  const endpoint=activityDeleteEndpoint;
  const profileQuery=new URLSearchParams({profile});
  const cascade='同一次執行的所有主機結果、原始資料、Retention、操作日誌與相關河道也會永久刪除。';
  const waitForOtherDelete=async()=>{
    onProgress('另一項活動紀錄操作仍在處理，這次請求未執行。');
    try{
      await waitForActivityDelete(fetchImpl,()=>{});
      await onResult('另一項活動紀錄操作已結束。這次請求未執行，請重新確認範圍。',true);
    }catch{
      await onResult('這次請求未執行。無法取得另一項操作的狀態，請重新載入頁面確認。',false);
    }
  };
  const remove=async(scope,successMessage)=>{
    onProgress('正在刪除紀錄…');
    let message;
    let refresh=false;
    let blocked;
    try{
      const response=await fetchImpl(endpoint+'?'+profileQuery,{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({confirmed:true,...scope}),
      });
      const result=await response.json();
      if(response.status===409&&result.detail==='activity_delete_busy'){
        await waitForOtherDelete();
        return;
      }
      if(!response.ok){
        message=activityDeleteErrors[result.detail]||'無法確認刪除結果，請重新載入頁面查看紀錄。';
        if(result.blockers?.length){
          message='這次刪除已被拒絕，未刪除任何資料。';
          blocked=result;
        }
      }else{
        refresh=true;
        message=result.status==='deleted'?successMessage(result):'刪除未全部完成。請查看更新後的紀錄。';
        message+=`已移除 ${result.raw_results.length} 份原始結果、${result.records.length} 筆 Retention 及 ${result.console_sessions.length} 條河道。`;
        if(result.projection_repair_needed)message+=' Retention 檢視需要重建。';
        if(result.content_update_failed)message+=' 產生的內容未能全部更新。';
      }
    }catch{message='無法確認刪除結果，請重新載入頁面查看紀錄。';}
    await onResult(message,refresh,blocked);
  };
  form.addEventListener('submit',async event=>{
    event.preventDefault();
    const through_date=dateInput?.value;
    const items=checked().map(box=>({kind:box.dataset.activityKind,id:box.value}));
    if(busy||(!through_date&&!items.length))return;
    busy=true;sync();
    try{
      if(!through_date){
        if(confirmDelete(`確定刪除 Profile「${profile}」選取的 ${items.length} 筆活動？${cascade}`)){
          await remove({items},()=> '已刪除選取的活動紀錄。');
        }
        return;
      }
      const kind=typeInput.value;
      const include_interrupted=interruptedFilter?.checked===true&&supportsInterrupted();
      onProgress('正在預覽刪除範圍…');
      let preview;
      try{
        const args=new URLSearchParams({profile,through_date,kind});
        if(include_interrupted)args.set('include_interrupted','true');
        const response=await fetchImpl(endpoint+'/preview?'+args);
        preview=await response.json();
        if(response.status===409&&preview.detail==='activity_delete_busy'){
          await waitForOtherDelete();
          return;
        }
        if(!response.ok){
          await onResult(activityDeleteErrors[preview.detail]||'無法預覽刪除範圍。',false);
          return;
        }
      }catch{
        await onResult('無法預覽刪除範圍。',false);
        return;
      }
      const skippedReasons=[
        [preview.skipped.in_progress,'仍有工作進行中或缺少結束證據'],
        [preview.skipped.shared,'有其他執行共用或引用的資料'],
        [preview.skipped.outside_scope,'關聯資料超出日期或 Profile 範圍'],
        [preview.skipped.interrupted,'已中斷'],
      ].filter(([count])=>count).map(([count,reason])=>`${reason} ${count} 筆`);
      const skipped=skippedReasons.length?`將保留 ${skippedReasons.join('、')}。`:'';
      const label=activityDateKinds[kind]+(include_interrupted?'（含已中斷）':'');
      if(!preview.count){
        await onResult(`截至 ${through_date}（含當天），「${label}」沒有可選取的活動紀錄。${skipped}`,false);
        return;
      }
      const breakdown=Object.entries(preview.counts).filter(([,count])=>count)
        .map(([type,count])=>`${type==='legacy'?'舊蒐集資料':activityDateKinds[type]} ${count} 筆`).join('、');
      const legacy=preview.counts.legacy?'舊蒐集資料按蒐集日期計入，其原始結果與 Retention 也會永久刪除。':'';
      onProgress();
      if(!confirmDelete(`確定刪除 Profile「${profile}」中，台北時間 ${through_date}（含）以前的 ${preview.count} 筆「${label}」紀錄（${breakdown}）？範圍包含所有頁次與搜尋結果之外的紀錄。${skipped}${legacy}${cascade}`))return;
      await remove({through_date,kind,selection_digest:preview.selection_digest,...(include_interrupted?{include_interrupted}: {})},
        ()=>`已刪除 ${preview.count} 筆紀錄（${breakdown}）。${skipped}`);
    }finally{busy=false;sync();}
  });
  sync();
}

export async function mountWorkspace(root,{path,e,siteName,search='',profiles=null,recipeScope='all',fetchImpl=fetch}) {
  if(path==='/recipes'&&recipeScope==='all')return mountRecipeCatalog(root,{e,profiles,search,fetchImpl});
  if(path==='/recipe-plate')return mountRecipeMenu(root,{e,profiles,search,fetchImpl});
  const query=new URLSearchParams(search);
  let profile=recipeScope==='user'?(query.get('profile')||profiles?.default_profile):profiles?.default_profile;
  const title=recipeScope==='bundle'?c.bundleRecipes:recipeScope==='user'?c.userRecipes:c.titles[path];
  root.innerHTML=`<div class="page-heading"><div><h1>${e(title)}</h1><p class="intro">${e(recipeScope==='bundle'?c.bundleNote:recipeScope==='user'?c.userNote:c.intros[path])}</p></div></div><div id="workspace-content" class="workspace-results roadmap-section" role="status">${e(c.loading)}</div>`;
  const content=root.querySelector('#workspace-content');
  if(path==='/workspace')content.className='workspace-overview roadmap-section';
  const read=async url=>{
    const response=await fetchImpl(url);
    if(!response.ok)throw new Error(response.status===401?'unauthorized':'failed');
    return response.json();
  };
  try {
    if(recipeScope==='bundle'||(recipeScope==='user'&&profile)){
      const owner=recipeScope==='user'?profile:profiles?.default_profile;
      const target=owner?workspaceUrl('/settings/parameters',owner):'/settings/profiles';
      content.insertAdjacentHTML('beforebegin',`<p class="detail-note">${e(c.parametersLocation)} <a class="button" href="${e(target)}">${e(owner?c.parametersAction:c.profiles)}${owner&&owner!==profiles?.default_profile?' ('+e(owner)+')':''} →</a></p>`);
    }
    if(['/docs','/learn','/skills'].includes(path)) {
      const kind=path.slice(1), data=await read('/api/v1/library?kind='+kind);
      const doc=query.get('doc');
      if(doc){
        const selected=data.items.find(item=>item.path===doc);
        if(!selected){content.textContent=c.notFound;return;}
        const source=await read('/api/v1/library/content?'+new URLSearchParams({path:doc}));
        content.innerHTML=`<a href="${path}">← ${e(c.back)}</a><h2>${e(doc)}</h2><p>${e(c.libraryNote)}</p><pre class="document-source">${e(source.content)}</pre>`;
      }else{
        content.innerHTML=`<p>${e(c.libraryNote)}</p><label class="library-search">${e(c.search)}<input type="search" id="library-query"></label><div id="library-items" class="library-index"></div>`;
        const render=()=>{const needle=content.querySelector('#library-query').value.toLowerCase();content.querySelector('#library-items').innerHTML=data.items.filter(item=>[item.path,item.title||''].some(value=>value.toLowerCase().includes(needle))).map(item=>`<a class="library-entry" href="${e(workspaceUrl(path,null,{doc:item.path}))}"><strong>${e(item.title||item.path)}</strong>${item.title&&item.title!==item.path?`<span>${e(item.path)}</span>`:""}</a>`).join('')||`<p>${e(c.empty)}</p>`;};
        content.querySelector('#library-query').addEventListener('input',render);render();
      }
      return;
    }
    if(['/operations','/apps'].includes(path)) {
      const guides=path==='/operations'?[['/hosts',c.links.hosts],['/logs',c.links.logs],['/docs?doc=docs/console-agent.md',c.links.console]]:[['/docs?doc=docs/host-vault.md',c.links.vault],['/docs?doc=docs/retention.md',c.links.appGuide]];
      content.innerHTML=`<p>${e(path==='/operations'?c.operationsNote:c.appsNote)}</p>`+destinationList(guides,e);return;
    }
    if(recipeScope!=='bundle'&&!profiles){const response=await read('/api/v1/profiles');profiles=response;profile=recipeScope==='user'?(query.get('profile')||profiles.default_profile):profiles.default_profile;}
    if(recipeScope!=='bundle'&&!profile){content.innerHTML=`<p>${e(c.noProfile)}</p><a href="/settings/profiles">${e(c.profiles)}</a>`;return;}
    if(path==='/logs'&&query.get('result')) {
      let limit=5, sampleOffset=0;
      const loadDiagnosis=async()=>{
        const data=await read('/api/v1/results/diagnosis?'+new URLSearchParams({profile,result_id:query.get('result'),limit,sample_offset:sampleOffset}));
        content.innerHTML=renderDiagnosis(data,{e,sampleOffset});
        const refresh=()=>loadDiagnosis().catch(()=>content.insertAdjacentHTML('beforeend',`<p role="alert">${e(c.failed)}</p>`));
        content.querySelector('#diagnosis-more')?.addEventListener('click',()=>{limit=50;return refresh();});
        content.querySelector('#result-samples-prev')?.addEventListener('click',()=>{sampleOffset=Math.max(0,sampleOffset-50);return refresh();});
        content.querySelector('#result-samples-next')?.addEventListener('click',()=>{sampleOffset=data.collected_samples.next_offset;return refresh();});
      };
      await loadDiagnosis();return;
    }
    const section={'/workspace':'summary','/recipes':'recipes','/work':'work','/logs':'logs','/retention':'retention','/recipes/data':'retention'}[path];
    if(section!=='summary') {
      content.insertAdjacentHTML('beforebegin',`<form id="workspace-filter" class="filter-bar"><label>${e(c.search)}<input name="q" type="search" maxlength="1000" value="${e(query.get('q')||'')}"></label>${section==='work'?`<label>${e(c.type)}<select name="kind"><option value="">${e(c.everything)}</option>${['todo','notification'].map(kind=>`<option value="${kind}" ${query.get('kind')===kind?'selected':''}>${e(c.states[kind])}</option>`).join('')}</select></label>`:''}<button type="submit" class="button">${e(c.apply)}</button></form>`);
      root.querySelector('#workspace-filter').addEventListener('submit',event=>{event.preventDefault();const values=Object.fromEntries([...new FormData(event.target)].filter(([,value])=>value));location.href=workspaceUrl(recipeScope==='bundle'?'/settings/bundle-recipes':recipeScope==='user'?'/settings/recipes':path,recipeScope==='bundle'?null:profile,values);});
    }
    const item=query.get(path==='/recipes'?'recipe':'entry');
    let accumulated=[], next=null;
    let activityDeleteAvailable=true;
    const activityGrids=[];
    const showDeleteMessage=(message,loading=false,blocked)=>{
      content.querySelector('[data-activity-delete-message]')?.remove();
      if(blocked){
        content.insertAdjacentHTML('afterbegin',`<div class="detail-note" role="alert" data-activity-delete-message><p>${e(message)}</p>${activityBlockerList(blocked,profile,e)}</div>`);
        return;
      }
      if(message)content.insertAdjacentHTML('afterbegin',`<p class="detail-note" role="status" data-activity-delete-message>${loading?'<span class="recipe-task-spinner" aria-hidden="true"></span> ':''}${e(message)}</p>`);
    };
    const logOffset=path==='/logs'?Math.max(0,Number.parseInt(query.get('offset')||'0',10)||0):0;
    const load=async(offset=0,{afterDelete=false}={})=>{
      const args={offset:String(offset),...(path==='/logs'?{limit:'25'}:{})};
      if(recipeScope==='bundle')args.scope='bundle';
      else {args.profile=profile;if(recipeScope==='user')args.scope='user';}
      for(const name of ['q','kind'])if(query.get(name))args[name]=query.get(name);
      if(item)args.item_id=item;
      const data=await read('/api/v1/workspace/'+section+'?'+new URLSearchParams(args));
      if(afterDelete&&offset>=data.total&&offset>0){
        const fallback=Math.max(0,Math.floor((data.total-1)/25)*25);
        await load(fallback);
        const url=new URL(window.location.href);
        if(fallback)url.searchParams.set('offset',String(fallback));else url.searchParams.delete('offset');
        window.history.replaceState(null,'',url);
        return;
      }
      if(path==='/logs')accumulated=data.items||[];else accumulated.push(...(data.items||[]));next=data.next_offset;
      for(const grid of activityGrids.splice(0))grid.destroy();
      content.innerHTML=renderData(path,{...data,items:accumulated},{e,profile:recipeScope==='bundle'?null:profile,recipeScope,activitySelection:!item&&activityDeleteAvailable})+`<p class="field-hint">${path!=='/logs'&&data.profile&&data.profile!==profile?e(c.profile)+': '+e(data.profile)+' · ':''}${e(c.readAt)}: ${e(time(data.read_at))} · ${e(c.timezone)}</p>`+(path==='/logs'?`<nav aria-label="活動紀錄分頁"><p>第 ${e(Math.floor(offset/25)+1)} 頁 · 共 ${e(data.total)} 筆</p>${offset>0?`<a class="button" href="${e(workspaceUrl(path,profile,{...Object.fromEntries(query),offset:String(Math.max(0,offset-25))}))}">上一頁</a>`:''} ${next!=null?`<a class="button" href="${e(workspaceUrl(path,profile,{...Object.fromEntries(query),offset:String(next)}))}">下一頁</a>`:''}</nav>`:(next!=null?`<button type="button" id="workspace-more" class="button">${e(c.more)}</button>`:''));
      if(path==='/logs'){
        mountActivityDelete(content,{profile:data.profile,fetchImpl,
          onProgress:message=>showDeleteMessage(message,true),
          onResult:async(message,refresh,blocked)=>{
            if(refresh){
              showDeleteMessage('正在更新活動紀錄…',true);
              try{await load(offset,{afterDelete:true});}
              catch{message+=' 無法重新載入列表。';}
            }
            showDeleteMessage(message,false,blocked);
          },
        });
      }
      content.querySelectorAll('button[data-activity-results]').forEach(button=>{
        const row=button.closest('tr').nextElementSibling;
        const box=row.querySelector('.activity-results-grid');
        let entry=accumulated.find(item=>item.id===button.dataset.activityResults);
        let loading=false,grid;
        button.addEventListener('click',async()=>{
          row.hidden=!row.hidden;
          button.setAttribute('aria-expanded',String(!row.hidden));
          if(row.hidden)return;
          if(grid){grid.resize();return;}
          if(loading)return;
          loading=true;
          box.textContent=c.loading;
          try{
            if(entry?.results_loaded===false){
              const detail=await read('/api/v1/workspace/logs?'+new URLSearchParams({
                profile,item_id:button.dataset.activityResults,limit:'1',
              }));
              const saved=detail.items?.find(item=>item.id===button.dataset.activityResults);
              if(!saved)throw new Error('missing');
              entry=saved;
            }
            if(!entry)throw new Error('missing');
            const {loadWidgets}=await import('./profiling.mjs');
            const {w2grid}=await loadWidgets(box.ownerDocument);
            if(!button.isConnected||row.hidden)return;
            box.textContent='';
            grid=createActivityResultsGrid(w2grid,box,entry,profile,e);
            activityGrids.push(grid);
          }catch{
            box.textContent=c.failed;
          }finally{loading=false;}
        });
      });
      content.querySelector('#workspace-more')?.addEventListener('click',async event=>{event.target.disabled=true;try{await load(next);}catch{event.target.disabled=false;content.insertAdjacentHTML('beforeend',`<p role="alert">${e(c.failed)}</p>`);}});
    };
    let waited=false, waitingOperation;
    if(path==='/logs'&&!item){
      try{
        waited=await waitForActivityDelete(fetchImpl,operation=>{
          waitingOperation=operation;
          content.innerHTML='';
          showDeleteMessage(operation==='interrupt'?'正在更新 Recipe 的中斷狀態，請稍候…':'正在刪除活動紀錄，請稍候…',true);
        });
      }catch{activityDeleteAvailable=false;}
    }
    if(waited)showDeleteMessage('正在更新活動紀錄…',true);
    await load(logOffset,{afterDelete:waited});
    if(waited)showDeleteMessage((waitingOperation==='interrupt'?'標記中斷':'刪除')+'作業已結束，活動紀錄已重新載入。');
    if(!activityDeleteAvailable)showDeleteMessage('無法確認目前的刪除狀態，請重新載入頁面。');
  }catch(error){content.innerHTML=`<p role="alert">${e(error.message==='unauthorized'?c.unauthorized:c.failed)}</p>${error.message==='unauthorized'?`<a href="/login">${e(c.login)}</a>`:''}`;}
}


export function renderDiagnosis(data,{e,sampleOffset=0}) {
  const reason=value=>c.reasons[value]||value||c.unknown;
  const rows=data.coverage_gaps||[], reportedIssues=data.issues||[];
  const issues=reportedIssues.filter(issue=>{
    if(issue.stage!=='samples'||!issue.probe_id||!issue.properties?.length
        ||issue.error_type||issue.command||issue.stdout||issue.stderr
        ||issue.stdout_truncated||issue.stderr_truncated)return true;
    const covered=new Set(rows.filter(row=>row.source_id===issue.probe_id&&row.reason_code===issue.reason_code)
      .flatMap(row=>row.properties));
    return !issue.properties.every(name=>covered.has(name));
  });
  const issueCount=(data.issue_count??reportedIssues.length)-(reportedIssues.length-issues.length);
  const isIgnored=row=>['esxi_virtualization_bare_metal','esxi_processor_capacity_not_applicable','esxi_linux_load_not_applicable','esxi_load_normalized','esxi_memory_semantics_differ','esxi_swap_pool_not_collected'].includes(row.reason_code);
  const ignored=rows.filter(isIgnored);
  const gaps=rows.filter(row=>!isIgnored(row));
  const diagnosisRow=row=>{
    const scope=deviceCoverageText(row);
    const devices=row.devices?.length?`<br>裝置 <code>${e(row.devices.join('、'))}</code>${row.omitted_devices?`（另有 ${e(row.omitted_devices)} 個）`:''}`:'';
    return [e(row.job),e(row.properties.join(', ')),
      (scope?e(scope)+'<br>':'')+e(reason(row.reason_code))+devices,e(time(row.observed_at))];
  };
  const commandOutput=(name,output,truncated)=>{
    if(!output&&!truncated)return '';
    const text=output?.text||'';
    const state=truncated?'（保存時已截斷）':output?.clipped?'（節錄）':text.trim()?'':'（空白）';
    return `<figure class="diagnosis-output"><figcaption><code>${name}</code>${state}</figcaption><pre class="log-content">${e(text)}</pre></figure>`;
  };
  const hasMore=data.omitted_count||data.omitted_coverage_groups;
  const noIssues=data.status==='success'&&data.coverage_gap_count===0&&issueCount===0;
  const issueDetails=issue=>issue.stage==='samples'
    ?((issue.properties?.length
      ?`<p>未取得樣本的欄位：${issue.properties.map(name=>`<code>${e(name)}</code>`).join('、')}</p>`
      :'<p>無可顯示的樣本明細。</p>')+(issue.error_type?`<p>${e(issue.error_type)}</p>`:''))
    :`<p>${e(issue.stage)}${issue.error_type?' · '+e(issue.error_type):''}</p>`;
  const samples=data.collected_samples;
  const values=samples?.total?`<section><h3>${e(c.collectedValues)}（${e(samples.total)}）</h3>
    ${table(c.collectedColumns,samples.items.map(row=>[
      `<code>${e(row.property)}</code>${Object.keys(row.keys).length?` <small>${e(JSON.stringify(row.keys))}</small>`:''}`,
      `<code class="result-sample-value">${e(row.value_text)}${row.value_truncated?'…':''}</code>${row.unit==='ratio'?' 比值':''}`,
      e(time(row.observed_at)),
    ]),e)}
    ${sampleOffset>0?`<button type="button" class="button" id="result-samples-prev">${e(c.previousResults)}</button>`:''}
    ${samples.next_offset!=null?`<button type="button" class="button" id="result-samples-next">${e(c.nextResults)}</button>`:''}</section>`:'';
  const hostUrl=workspaceUrl('/hosts',null,{host:data.host_id,view:'profiling'});
  return `<h2>${e(c.diagnosis)} · <a class="diagnosis-host-link" href="${e(hostUrl)}">${e(data.host_id)}</a></h2><p>${e(c.status)}: ${e(state(data.status))} · ${e(data.reason_code||'')}</p>${values}${(data.network_empty||[]).map(scope=>`<p>${e(emptyNetworkScope(scope))}</p>`).join('')}${data.ipv6_empty?`<p>${e(c.ipv6Empty)}</p>`:''}<p>${e(c.missingFields)}: ${e(data.coverage_gap_count||0)} · ${e(c.commandIssues)}: ${e(issueCount)}</p>`+
    (gaps.length?table(c.gapColumns,gaps.map(diagnosisRow),e):'')+
    (ignored.length?table([c.gapColumns[0],'忽略欄位',...c.gapColumns.slice(2)],ignored.map(diagnosisRow),e):'')+
    issues.map(issue=>`<section class="panel roadmap-section"><h3>${e(reason(issue.reason_code))}</h3>${issueDetails(issue)}${issue.command?`<figure class="diagnosis-output"><figcaption>命令${Number.isInteger(issue.exitcode)?'（結束碼 '+e(issue.exitcode)+'）':''}</figcaption><pre class="log-content">${e(issue.command)}</pre></figure>`:''}${commandOutput('stderr',issue.stderr,issue.stderr_truncated)}${commandOutput('stdout',issue.stdout,issue.stdout_truncated)}</section>`).join('')+
    (hasMore?`<p>${e(c.boundedDiagnosis)}</p><button class="button" type="button" id="diagnosis-more">${e(c.more)}</button>`:'')+
    (!rows.length&&!issues.length&&!hasMore?`<p>${e(noIssues?c.diagnosisClear:c.diagnosisNoDetails)}</p>`:'')+
    (data.notes||[]).map(note=>`<p class="field-hint">${e(note)}</p>`).join('');
}
