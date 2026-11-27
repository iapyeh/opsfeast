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
export function table(headers, rows, e) {
  return rows.length?`<div class="table-scroll"><table class="roadmap-table"><thead><tr>${headers.map(value=>`<th scope="col">${e(value)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(value=>`<td>${value}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:`<p role="status">${e(c.empty)}</p>`;
}
function objects(items,e) {
  return items.length?items.map(item=>`<article class="attention-row"><span class="priority">${e(state(item.severity||item.priority||'unknown'))}</span><div><h3>${e(item.title)}</h3><p>${statusBadge(item.status,e)} · ${e(item.source?.host_id||c.unknown)}</p><p>${e(item.body||'')}</p><small>${e(time(item.updated_at))}</small></div></article>`).join(''):`<p role="status">${e(c.empty)}</p>`;
}
function activityStatus(item,e) {
  const hasHostCounts=item.source==='recipe'&&item.summary?.total_hosts>0;
  return hasHostCounts&&['success','partial'].includes(item.status)?'':statusBadge(item.status,e);
}
function workspaceLinks(profile,e) {
  return (target,label,extra={},newTab=false)=>`<a ${newTab?'target="_blank" rel="noopener" ':''}href="${e(workspaceUrl(target,profile,extra))}">${e(label)}</a>`;
}
function activityResultLinks(rows,link,e) {
  if (!rows?.length) return '<p>尚無已保存的主機結果。</p>';
  return `<ul>${rows.map(row=>`<li>${link('/logs',row.host_id+' · '+state(row.status)+' · '+c.diagnosis,{result:row.result_id},true)}${row.recipe_reference?` <code>${e(row.recipe_reference)}</code>`:''}${row.river_url?' · '+link(row.river_url,'河道',{},true):''}</li>`).join('')}</ul>`;
}
function activityTimeLink(item,profile,e) {
  const river=item.river_url||(item.source==='console'?item.url:null);
  const href=item.web_run_id?workspaceUrl('/recipe-plate',profile,{run:item.web_run_id})
    :river?workspaceUrl(river,profile):workspaceUrl('/logs',profile,{entry:item.id});
  return `<a class="record-time" href="${e(href)}">${e(time(item.time))}</a>`;
}
export function renderData(path,data,{e,profile,recipeScope='all'}) {
  const link=workspaceLinks(profile,e);
  let html=data.status!=='success'?`<p class="detail-note" role="status">${e(c.partial)}</p>`:'';
  if(path==='/workspace') {
    html+=`<section class="panel workspace-summary-panel"><div><h2>${e(c.hostCount)}</h2><strong class="workspace-host-count">${e(data.host_count)}</strong></div><p class="field-hint">${e(c.summaryNote)}</p></section><div class="roadmap-columns">`;
    for(const name of ['notifications','todos']) {
      const component=data.components[name];
      html+=`<section class="panel"><div class="panel-heading"><h2>${e(c[name])}${component.status==='success'?` (${e(component.total)})`:''}</h2>${link('/work',c.all)}</div>${component.status==='success'?objects(component.items,e):`<p role="status">${e(c.failed)}</p>`}</section>`;
    }
    return html+'</div><section class="entry-grid roadmap-section">'+['hosts','recipes','recipe-plate','retention','logs'].map(key=>`<article class="entry-card">${link('/'+key,c.links[key])}</article>`).join('')+'</section>';
  }
  if(path==='/recipes') {
    html+=`<p class="field-hint">${e(c.catalogNote)}</p><details><summary>${e(c.sources)}</summary><pre class="log-content">${e(json(data.sources))}</pre></details>`;
    return html+table(c.recipeColumns,data.items.map(item=>[link(recipeScope==='bundle'?'/settings/bundle-recipes':recipeScope==='user'?'/settings/recipes':'/recipes',item.reference,{recipe:item.reference}),e(item.version??c.unknown),e(state(item.source)),statusBadge(item.status,e)]),e)+data.items.map(item=>`<details class="panel roadmap-section"><summary>${e(item.reference)} · ${e(item.title||item.id||'')}</summary><p>${e(item.description||'')}</p><h3>${e(c.recipeDetails)}</h3><pre class="log-content">${e(json(item))}</pre></details>`).join('');
  }
  if(path==='/work')return html+`<p class="field-hint">${e(c.serviceNote)}</p>`+table(c.workColumns,data.items.map(item=>[e(state(item.kind)),`<details><summary>${e(item.title)}</summary><p>${e(item.body||'')}</p><pre class="log-content">${e(json(item))}</pre></details>`,statusBadge(item.status,e),e(item.source?.host_id||c.unknown),e(time(item.updated_at))]),e);
  if(path==='/logs')return html+`<p class="field-hint">${e(c.logsNote)}</p>`+table(c.logColumns,data.items.map(item=>[
    activityTimeLink(item,profile,e),e(state(item.source)),
    item.river_url&&!item.web_run_id
      ? `${link(item.river_url,item.title)} ${statusBadge(item.status,e)}
         ${item.stage?.awaiting_human?'<p>等待人工確認</p>':item.stage?`<p>${e(item.stage.id)}</p>`:''}
         ${item.result_links?.length?`<ul>${item.result_links.map(row=>`<li>${link('/logs',row.host_id+' · '+state(row.status)+' · '+c.diagnosis,{result:row.result_id})}</li>`).join('')}</ul>`:''}
         ${item.results_loaded?'':link('/logs','查看保存結果',{entry:item.id})}`
      : item.web_run_id
      ? `${item.recipe_reference?link('/recipes',item.title,{recipe:item.recipe_reference},true):e(item.title)}${item.recipe_reference?`<p class="field-hint"><code>${e(item.recipe_reference)}</code></p>`:''}${activityStatus(item,e)}<details data-activity-results="${e(item.id)}"><summary>主機結果${item.summary?.total_hosts?`（完成 ${e(item.summary.completed_hosts)}／未完成 ${e(item.summary.incomplete_hosts)}／共 ${e(item.summary.total_hosts)} 台）`:''}</summary><div data-activity-results-content>${item.results_loaded===false?'<p>展開後讀取主機結果。</p>':activityResultLinks(item.result_links,link,e)}</div></details>`
      : `${item.source==='console'?link(item.url,c.history):link('/logs',item.title,{entry:item.id})}${item.recipe_reference?`<p class="field-hint"><code>${e(item.recipe_reference)}</code></p>`:''}<details ${item.expanded?'open':''}><summary>${e(item.source==='console'?item.title:item.summary?.incomplete_hosts?'查看未完成項目':'查看摘要')}</summary>${activityStatus(item,e)}${renderActivitySummary(item,{e,profile})}${(item.result_links||[]).length?`<details><summary>${e(c.resultCauses)}</summary><ul>${item.result_links.map(row=>`<li>${link('/logs',row.host_id+' · '+state(row.status)+' · '+c.diagnosis,{result:row.result_id})}</li>`).join('')}</ul></details>`:''}<details><summary>原始資料（進階）</summary><pre class="log-content">${e(json(item.details))}</pre></details></details>`
  ]),e);

  return html+`<p class="field-hint">${e(c.retentionNote)}</p>`+table(c.retentionColumns,data.items.map(item=>[e(time(item.observed_at)),e(item.host_id),e(item.recipe_reference),e(item.kind),statusBadge(item.status,e)]),e);
}

export async function mountWorkspace(root,{path,e,siteName,search='',profiles=null,recipeScope='all',fetchImpl=fetch}) {
  if(path==='/recipes'&&recipeScope==='all')return mountRecipeCatalog(root,{e,profiles,search,fetchImpl});
  if(path==='/recipe-plate')return mountRecipeMenu(root,{e,profiles,search,fetchImpl});
  const query=new URLSearchParams(search);
  let profile=recipeScope==='user'?(query.get('profile')||profiles?.default_profile):profiles?.default_profile;
  const title=recipeScope==='bundle'?c.bundleRecipes:recipeScope==='user'?c.userRecipes:c.titles[path];
  root.innerHTML=`<div class="page-heading"><div><p class="eyebrow">${e(siteName)}</p><h1>${e(title)}</h1><p class="intro">${e(recipeScope==='bundle'?c.bundleNote:recipeScope==='user'?c.userNote:c.intros[path])}</p></div></div><div id="workspace-content" class="panel roadmap-section" role="status">${e(c.loading)}</div>`;
  const content=root.querySelector('#workspace-content');
  if(path==='/workspace')content.className='workspace-overview roadmap-section';
  const read=async url=>{
    const response=await fetchImpl(url);
    if(!response.ok)throw new Error(response.status===401?'unauthorized':'failed');
    return response.json();
  };
  try {
    if(recipeScope==='bundle'||recipeScope==='user'){
      const owner=recipeScope==='user'?profile:profiles?.default_profile;
      const target=owner?workspaceUrl('/settings/parameters',owner):'/settings/profiles';
      content.insertAdjacentHTML('beforebegin',`<p class="detail-note">${e(c.parametersLocation)} <a class="button" href="${e(target)}">${e(c.parametersAction)}${owner?' ('+e(owner)+')':''} →</a></p>`);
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
        const render=()=>{const needle=content.querySelector('#library-query').value.toLowerCase();content.querySelector('#library-items').innerHTML=data.items.filter(item=>[item.path,item.title||''].some(value=>value.toLowerCase().includes(needle))).map(item=>`<a class="library-entry" href="${e(workspaceUrl(path,null,{doc:item.path}))}"><strong>${e(item.title||item.path)}</strong><span>${e(item.path)}</span></a>`).join('')||`<p>${e(c.empty)}</p>`;};
        content.querySelector('#library-query').addEventListener('input',render);render();
      }
      return;
    }
    if(['/operations','/apps'].includes(path)) {
      const guides=path==='/operations'?[['/hosts',c.links.hosts],['/logs',c.links.logs],['/docs?doc=docs/console-agent.md',c.links.console]]:[['/docs?doc=docs/host-vault.md',c.links.vault],['/docs?doc=docs/retention.md',c.links.appGuide]];
      content.innerHTML=`<p>${e(path==='/operations'?c.operationsNote:c.appsNote)}</p>`+guides.map(([url,label])=>`<p><a href="${e(url)}">${e(label)} →</a></p>`).join('');return;
    }
    if(recipeScope!=='bundle'&&!profiles){const response=await read('/api/v1/profiles');profiles=response;profile=recipeScope==='user'?(query.get('profile')||profiles.default_profile):profiles.default_profile;}
    if(recipeScope!=='bundle'&&!profile){content.innerHTML=`<p>${e(c.noProfile)}</p><a href="/settings/profiles">${e(c.profiles)}</a>`;return;}
    if(path!=='/logs'&&recipeScope!=='bundle')content.insertAdjacentHTML('beforebegin',`<p class="field-hint">${e(c.profile)}：${e(profile)} · <a href="/settings/profiles">${e(c.profiles)}</a></p>`);
    if(path==='/logs'&&query.get('result')) {
      let limit=5, sampleOffset=0;
      const loadDiagnosis=async()=>{
        const data=await read('/api/v1/results/diagnosis?'+new URLSearchParams({profile,result_id:query.get('result'),limit,sample_offset:sampleOffset}));
        content.innerHTML=renderDiagnosis(data,{e,profile,sampleOffset});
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
    const logOffset=path==='/logs'?Math.max(0,Number.parseInt(query.get('offset')||'0',10)||0):0;
    const load=async(offset=0)=>{
      const args={offset:String(offset),...(path==='/logs'?{limit:'25'}:{})};
      if(recipeScope==='bundle')args.scope='bundle';
      else {args.profile=profile;if(recipeScope==='user')args.scope='user';}
      for(const name of ['q','kind'])if(query.get(name))args[name]=query.get(name);
      if(item)args.item_id=item;
      const data=await read('/api/v1/workspace/'+section+'?'+new URLSearchParams(args));
      if(path==='/logs')accumulated=data.items||[];else accumulated.push(...(data.items||[]));next=data.next_offset;
      content.innerHTML=renderData(path,{...data,items:accumulated},{e,profile:recipeScope==='bundle'?null:profile,recipeScope})+`<p class="field-hint">${path!=='/logs'&&data.profile?e(c.profile)+': '+e(data.profile)+' · ':''}${e(c.readAt)}: ${e(time(data.read_at))} · ${e(c.timezone)}</p>`+(path==='/logs'?`<nav aria-label="活動紀錄分頁"><p>第 ${e(Math.floor(offset/25)+1)} 頁 · 共 ${e(data.total)} 筆</p>${offset>0?`<a class="button" href="${e(workspaceUrl(path,profile,{...Object.fromEntries(query),offset:String(Math.max(0,offset-25))}))}">上一頁</a>`:''} ${next!=null?`<a class="button" href="${e(workspaceUrl(path,profile,{...Object.fromEntries(query),offset:String(next)}))}">下一頁</a>`:''}</nav>`:(next!=null?`<button type="button" id="workspace-more" class="button">${e(c.more)}</button>`:''));
      content.querySelectorAll('details[data-activity-results]').forEach(node=>{
        let loaded=false;
        node.addEventListener('toggle',async()=>{
          if(!node.open||loaded)return;loaded=true;
          const target=node.querySelector('[data-activity-results-content]');target.textContent=c.loading;
          try{
            const saved=await read('/api/v1/workspace/logs?'+new URLSearchParams({profile,item_id:node.dataset.activityResults,limit:'1'}));
            const entry=saved.items?.find(item=>item.id===node.dataset.activityResults);
            if(!entry)throw new Error('missing');
            target.innerHTML=activityResultLinks(entry.result_links,workspaceLinks(profile,e),e);
          }catch{loaded=false;target.textContent=c.failed;}
        });
      });
      content.querySelector('#workspace-more')?.addEventListener('click',async event=>{event.target.disabled=true;try{await load(next);}catch{event.target.disabled=false;content.insertAdjacentHTML('beforeend',`<p role="alert">${e(c.failed)}</p>`);}});
    };
    await load(logOffset);
  }catch(error){content.innerHTML=`<p role="alert">${e(error.message==='unauthorized'?c.unauthorized:c.failed)}</p>${error.message==='unauthorized'?`<a href="/login">${e(c.login)}</a>`:''}`;}
}


export function renderDiagnosis(data,{e,profile,sampleOffset=0}) {
  const reason=value=>c.reasons[value]||value||c.unknown;
  const rows=data.coverage_gaps||[], issues=data.issues||[];
  const isIgnored=row=>['esxi_virtualization_bare_metal','esxi_processor_capacity_not_applicable','esxi_linux_load_not_applicable','esxi_load_normalized','esxi_memory_semantics_differ','esxi_swap_pool_not_collected'].includes(row.reason_code);
  const ignored=rows.filter(isIgnored);
  const gaps=rows.filter(row=>!isIgnored(row));
  const diagnosisRow=row=>{
    const scope=deviceCoverageText(row);
    const devices=row.devices?.length?`<br>裝置 <code>${e(row.devices.join('、'))}</code>${row.omitted_devices?`（另有 ${e(row.omitted_devices)} 個）`:''}`:'';
    return [e(row.job),e(row.properties.join(', ')),
      (scope?e(scope)+'<br>':'')+e(reason(row.reason_code))+devices,e(time(row.observed_at))];
  };
  const hasMore=data.omitted_count||data.omitted_coverage_groups;
  const noIssues=data.status==='success'&&data.coverage_gap_count===0&&data.issue_count===0;
  const samples=data.collected_samples;
  const values=samples?.total?`<section><h3>${e(c.collectedValues)}（${e(samples.total)}）</h3>
    ${table(c.collectedColumns,samples.items.map(row=>[
      `<code>${e(row.property)}</code>${Object.keys(row.keys).length?` <small>${e(JSON.stringify(row.keys))}</small>`:''}`,
      `<code class="result-sample-value">${e(row.value_text)}${row.value_truncated?'…':''}</code>${row.unit==='ratio'?' 比值':''}`,
      e(time(row.observed_at)),
    ]),e)}
    ${sampleOffset>0?`<button type="button" class="button" id="result-samples-prev">${e(c.previousResults)}</button>`:''}
    ${samples.next_offset!=null?`<button type="button" class="button" id="result-samples-next">${e(c.nextResults)}</button>`:''}</section>`:'';
  return `<a href="${e(workspaceUrl('/logs',profile))}">← ${e(c.back)}</a><h2>${e(c.diagnosis)} · ${e(data.host_id)}</h2><p>${e(c.status)}: ${e(state(data.status))} · ${e(data.reason_code||'')}</p>${values}${(data.network_empty||[]).map(scope=>`<p>${e(emptyNetworkScope(scope))}</p>`).join('')}${data.ipv6_empty?`<p>${e(c.ipv6Empty)}</p>`:''}<p>${e(c.missingFields)}: ${e(data.coverage_gap_count||0)} · ${e(c.commandIssues)}: ${e(data.issue_count)}</p>`+
    (gaps.length?table(c.gapColumns,gaps.map(diagnosisRow),e):'')+
    (ignored.length?table([c.gapColumns[0],'忽略欄位',...c.gapColumns.slice(2)],ignored.map(diagnosisRow),e):'')+
    issues.map(issue=>`<section class="panel roadmap-section"><h3>${e(reason(issue.reason_code))}</h3><p>${e(issue.stage)} · ${e(issue.error_type||'')}</p>${issue.command?`<pre class="log-content">${e(issue.command)}</pre>`:''}${['stderr','stdout'].map(name=>issue[name]?`<pre class="log-content">${e(issue[name].text)}</pre>`:'').join('')}</section>`).join('')+
    (hasMore?`<p>${e(c.boundedDiagnosis)}</p><button class="button" type="button" id="diagnosis-more">${e(c.more)}</button>`:'')+
    (!rows.length&&!issues.length&&!hasMore?`<p>${e(noIssues?c.diagnosisClear:c.diagnosisNoDetails)}</p>`:'')+
    (data.notes||[]).map(note=>`<p class="field-hint">${e(note)}</p>`).join('');
}
