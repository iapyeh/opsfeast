import {plateEnabled,hostOnly} from '../recipe-launch.mjs';
import {formatDateTime} from '../i18n.mjs';
export const recipeTags = {
 asset: {
  hardware:'硬體與虛擬資源', 'system-platform':'系統平台與基礎軟體', network:'網路',
  storage:'儲存與檔案系統', applications:'執行環境與應用系統', data:'資料檔案與資料庫',
  'identity-access':'身分、憑證與存取權限', 'asset-management':'資產管理資訊',
 },
 action: {
  inventory:'盤點', check:'檢查', audit:'稽核', report:'報告', initialize:'初始化',
  create:'建立', configure:'設定', upgrade:'升級', rotate:'輪替', decommission:'退役',
  cleanup:'清理', backup:'備份', restore:'還原', notify:'通知',
 },
 topic: {
  configuration:'組態', status:'狀態', metrics:'指標', logs:'日誌', notifications:'通知',
  'time-sync':'時間同步', packages:'套件', processes:'行程', vulnerabilities:'弱點',
  capacity:'容量', raid:'RAID', replication:'複寫', recovery:'復原', accounts:'帳號',
  'access-control':'存取控制', keys:'金鑰', tokens:'權杖', certificates:'憑證',
  compliance:'合規', 'execution-history':'執行紀錄', 'retained-observations':'保存的觀測',
 },
};
export const domains = {hardware:'硬體與環境',storage:'儲存與檔案系統',software:'作業系統與軟體',network:'網路與通訊',workloads:'服務與工作負載',identity:'身分與存取',observability:'日誌與監控',analysis:'基準與異常分析',reports:'報告與成果',custom:'其他／未分類'};
const capabilities = {'hardware.identity':'主機識別與製造資訊','hardware.cpu':'CPU 規格與拓撲','hardware.memory':'記憶體與 DIMM','hardware.expansion':'PCIe／USB 與外接裝置','hardware.firmware':'韌體與開機安全','hardware.sensors':'溫度與風扇','hardware.health':'硬體健康與錯誤','storage.devices':'磁碟與控制器','storage.filesystems':'檔案系統與掛載','storage.topology':'儲存分層拓撲','storage.capacity':'空間與 inode','storage.io':'磁碟 I/O','storage.health':'磁碟與陣列健康','software.os':'OS 與核心','software.packages':'系統套件','software.environments':'語言與執行環境','software.libraries':'函式庫與相依關係','network.interfaces':'網路介面與 IP','network.resolution':'DNS 與名稱解析','network.routing':'路由與閘道','network.listeners':'監聽端點','network.policy':'防火牆與 NAT','network.connections':'連入／連出活動','network.traffic':'流量與網路錯誤','workloads.services':'系統服務','workloads.time':'時間同步','workloads.applications':'應用與資料庫','workloads.schedules':'cron／timers 與排程','workloads.processes':'行程特徵與活動','workloads.resources':'負載與資源壓力','identity.accounts':'使用者與群組','identity.authentication':'認證與 SSH 政策','identity.privileges':'sudo 與特權邊界','identity.activity':'登入與特權使用事件','observability.logs':'日誌來源、設定與輪替','observability.agents':'SNMP 與監控代理','analysis.configuration':'設定變更與偏差','analysis.performance':'效能基準與異常','analysis.behavior':'行為基準與關聯'};
const kinds = {inventory:'清冊',configuration:'設定',state:'狀態',metrics:'數值',events:'事件',analysis:'分析'};
export const linuxOnlySkip = '略過 · 此 Recipe 僅支援 Linux';
export const states = {queued:'等待開始',running:'執行中',stopping:'正在停止',stopped:'已停止',success:'成功',partial:'部分完成',failed:'失敗',unsupported:'不支援',skipped:'略過',completed:'全部完成',completed_with_gaps:'已結束，含未完成項目',stored:'已保存',updated:'已更新',not_configured:'未配置',interrupted:'服務中斷，遠端狀態未知'};
const times=value=>{try{return value?formatDateTime(value):'—';}catch{return '—';}};
const url=(path,profile,extra={})=>path+'?'+new URLSearchParams({profile,...extra});
const j=value=>JSON.stringify(value,null,2);

export const inventoryJobs = {'hardware-baseline':'硬體基本資料','system-configuration':'作業系統設定','network-configuration':'網路設定','software-inventory':'已安裝套件','storage-layout':'儲存配置','storage-capacity':'空間與 inode','service-state':'服務與監聽端點','network-state':'網路運作狀態','system-runtime':'開機與運行時間','resource-metrics':'負載與資源指標','hardware-sensors':'硬體感測：溫度／風扇'};
export function renderInventoryPicker(item,e) {
 const catalog=item.inventory_catalog;
 if(!catalog)return '';
 return `<fieldset class="inventory-picker" data-inventory-picker><legend>這次要採集哪些資料？</legend><label><input type="radio" name="_inventory_mode" value="default" checked> 預設一般工作（不含感測）</label><label><input type="radio" name="_inventory_mode" value="jobs"> 自選工作組</label><label><input type="radio" name="_inventory_mode" value="properties"> 自選個別欄位／感測項目</label><p class="field-hint">這是本次採集範圍，不會啟用排程。部分來源會共用查詢與身分檢查；平台、工具或權限不足仍會留下缺口。</p><div data-inventory-mode="jobs" hidden><div class="recipe-actions"><button type="button" class="button" data-inventory-defaults>勾選一般工作</button><button type="button" class="button" data-inventory-clear>清除工作</button></div>${Object.entries(catalog.jobs).map(([id,job])=>`<label><input type="checkbox" name="_inventory_job" value="${e(id)}" ${job.enabled?'checked':''} data-default="${job.enabled?'yes':'no'}"> ${e(inventoryJobs[id]||job.title)} <small>${e(id)}${job.enabled?'':' · 需明確選取'}</small></label>`).join('')}</div><div data-inventory-mode="properties" hidden>${Object.entries(catalog.jobs).map(([id,job])=>`<details><summary>${e(inventoryJobs[id]||job.title)}</summary>${Object.entries(catalog.properties).filter(([,p])=>p.job===id).map(([name,p])=>`<label><input type="checkbox" name="_inventory_property" value="${e(name)}"> <span>${e(name)}${p.unit?' · '+e(p.unit):''}<small>${e(p.description||'')}</small></span></label>`).join('')}</details>`).join('')}</div></fieldset>`;
}

export function renderOperationFields(item,e) {
 return `${renderInventoryPicker(item,e)}${Object.entries(item.inputs?.variables||{}).map(([name,spec])=>`<label>${e(name)} <small>${e(spec.type)}${spec.required?' · 必要值（可由既有設定供應）':''}</small>${spec.type==='boolean'?`<select name="${e(name)}"><option value="">沿用設定</option><option value="true">true</option><option value="false">false</option></select>`:['object','array'].includes(spec.type)?`<textarea name="${e(name)}" rows="2" maxlength="16000" placeholder="${e(spec.type==='object'?'{}':'[]')}"></textarea>`:`<input name="${e(name)}" maxlength="4000" placeholder="${e('default' in spec?j(spec.default):'沿用設定')}">`}</label>`).join('')||'<p>沒有可覆寫的宣告參數。</p>'}`;
}

export function renderCard(item,selected,e) {
  const platforms=item.platforms?.implemented||[];
  return `<article class="panel recipe-dish${selected?' recipe-dish-selected':''}" data-ref="${e(item.reference)}"><div class="recipe-card-heading"><label><input type="checkbox" data-select="${e(item.reference)}" ${selected?'checked':''} ${item.runnable&&item.launch?.mode!=='agent'?'':'disabled'}> <strong>${e(item.title)}</strong></label><span class="data-state data-state-neutral">${item.kind==='report'?'離線報告':'主機操作'}</span></div><p>${e(item.purpose)}</p><p class="recipe-limitation">${e(item.limitation)}</p><p class="field-hint">${e(domains[item.domain]||item.domain)} · ${e(item.version||'版本未知')} · ${e(item.source==='repository'?'Bundle':item.source)}</p><code class="recipe-reference">${e(item.reference)}</code><details><summary>適用條件、參數與驗證</summary><p>宣告平台：${e(platforms.join('、')||'請閱說明')}。靜態驗證${item.runnable?'通過':'未通過'}，不代表目標已具備工具、權限或原生驗證。</p><h4>相依工具</h4><pre>${e(j(item.dependencies))}</pre><h4>權限與副作用</h4><pre>${e(j({access_mode:item.access_mode,permissions:item.permissions,side_effects:item.side_effects}))}</pre><h4>驗證證據</h4><pre>${e(j(item.verification))}</pre>${item.guide?`<a href="/docs?doc=${e(encodeURIComponent(item.guide))}">閱讀完整 Recipe 指南 →</a>`:''}</details><details class="recipe-parameters"><summary>本次參數（留白沿用已配置值）</summary><p class="field-hint">憑證請預先配置於私有管理環境；此表單用於一般參數，不是密碼輸入介面。</p><form data-vars="${e(item.reference)}">${renderOperationFields(item,e)}${item.kind==='report'?'<label>已保存的結果 ID（每行一筆；需要原始結果的報告請填寫）<textarea name="_report_inputs" rows="2" placeholder="observations/recipe-run-UUID.json"></textarea></label>':''}</form></details></article>`;
}

export function renderBlueprint(blueprint,e) {
  const partial=blueprint.capabilities.filter(c=>c.integration==='partial').length;
  return `<details class="panel recipe-blueprint"><summary>Bundle 的完整菜單目標：${blueprint.capabilities.length} 項能力，${partial} 項部分供應、${blueprint.capabilities.length-partial} 項尚未整合</summary><p>從穩定清冊與設定，到動態數值、活動事件與基準分析。這是產品的涵蓋目標；「部分供應」只表示已有部分欄位，並非整項完成。具備足夠權限也不能補上尚未開發的採集能力。</p><div class="entry-grid">${blueprint.domains.map(d=>`<section><h3>${e(domains[d.id]||d.title)}</h3><ul>${blueprint.capabilities.filter(c=>c.domain===d.id).map(c=>`<li><strong>${e(capabilities[c.id]||c.title)}</strong> · ${e(kinds[c.observation_kind])} · ${c.integration==='partial'?'部分供應':'尚未整合'}<details><summary>涵蓋界線</summary><p>${e(c.scope_note)}</p></details></li>`).join('')}</ul></section>`).join('')}</div><a href="/docs?doc=docs/profiling-coverage.md">完整涵蓋與缺口說明 →</a></details>`;
}

export function renderReview(plan,e,catalog=null) {
 const pairs=plan.pairs||[],hosts=[...new Set(pairs.map(p=>p.host_id).filter(id=>id!=null))];
 const recipes=new Map(),items=new Map((catalog?.items||[]).map(i=>[i.reference,i]));
 const hostNames=new Map((catalog?.hosts||[]).map(h=>[h.host_id,h.title||h.host_id]));
 for(const pair of pairs){if(!recipes.has(pair.reference))recipes.set(pair.reference,[]);recipes.get(pair.reference).push(pair);}
 const runnable=pairs.filter(p=>!p.skip_reason);
 const elevated=runnable.some(p=>p.identity?.inventory_root_selection||['sudo','su'].includes(p.identity?.requested?.via)||(p.composition?.members||[]).some(m=>(m.routines||[]).some(r=>r.required_permission==='root')));
 const reports=pairs.filter(p=>p.kind==='report').length;
 const controllerNetwork=runnable.some(p=>p.permissions?.controller_https===true||items.get(p.reference)?.permissions?.controller_https===true);
 const modes={read:'讀取資料',write:'會寫入資料',read_write:'讀取與寫入資料',not_declared:'操作影響未宣告'};
 const scope=p=>plan.pending?'待驗證':p.inventory_selection?`${p.inventory_selection.properties.length} 個採集欄位`:(p.kind==='report'?'依已保存資料產生報告':'沿用既有設定');
 return `<div class="page-heading"><div><p class="eyebrow">執行前確認</p><h2>${plan.host_recipe?'主機限定 Recipe':'這次要執行的餐盤'}</h2><p>${hosts.length} 台主機 · ${recipes.size} 道 recipes · ${pairs.length} 項工作${reports?'（含 '+reports+' 項本機報告）':''}</p></div></div><section class="panel recipe-reviewed-hosts"><h3>本次主機 · ${hosts.length} 台</h3>${hosts.length?`<details><summary>${hosts.slice(0,3).map(id=>e(hostNames.get(id)||id)).join('、')}${hosts.length>3?`，以及其他 ${hosts.length-3} 台`:''}</summary><p>${hosts.map(id=>e(hostNames.get(id)||id)).join('、')}</p></details>`:'<p>本機離線報告，不連線主機。</p>'}</section><section class="panel"><h3>執行參數</h3><div class="recipe-thread-control"><label for="recipe-threads">本次同時執行數（threads）</label><input id="recipe-threads" type="number" min="1" step="1" value="${e(plan.threads??8)}"><p class="field-hint">${plan.pending?'設定預設值會獨立讀取；此數值只在按下確認執行時送出。':`最多同時處理 ${e(plan.threads??8)} 台主機，其餘排隊；同一主機內依序執行。`}只用於這次執行，不會儲存到餐盤或套餐。<a href="/settings/execution" target="_blank" rel="noopener">設定預設值</a></p><p id="recipe-threads-notice" role="status"></p></div><div class="recipe-review-table"><table><thead><tr><th scope="col">Recipe</th><th scope="col">採集範圍／參數</th><th scope="col">操作</th></tr></thead><tbody>${[...recipes].map(([ref,rows])=>{
  const item=items.get(ref),scopes=[...new Set(rows.filter(p=>!p.skip_reason).map(scope))];
  const skipped=rows.filter(p=>p.skip_reason==='linux_required');
  return `<tr><th scope="row">${e(item?.title||ref)}${item?.purpose?`<small>${e(item.purpose)}</small>`:''}</th><td>${scopes.map(e).join('；')}${skipped.length?`<small>${linuxOnlySkip}（${skipped.map(p=>e(hostNames.get(p.host_id)||p.host_id)).join('、')}）</small>`:''}${rows.some(p=>p.variable_names?.length)?'<small>套用各主機的既有參數與本次選擇</small>':''}</td><td>${rows[0].kind==='report'?'本機離線報告 · ':''}${e(modes[rows[0].access_mode]||'請查看詳細影響')}</td></tr>`;
 }).join('')}</tbody></table></div><p class="field-hint">每次命令／連線最多 ${e(plan.timeout)} 秒。${plan.host_recipe?'如需修改，請返回參數設定。':'修改菜色、主機或採集欄位，請返回選菜。'}</p></section><section class="panel"><h3>執行影響</h3><ul><li>${plan.pending?'執行權限與實際影響仍在驗證中。':elevated?'部分採集可能需要管理員權限，依主機既有授權設定執行。':'依主機既有帳號與權限設定執行。'}</li>${controllerNetwork?'<li>管理端會對外連線下載廠商安全公告（可重用近期快照），並產生弱點報告；不會在主機上更新或修補套件。</li>':''}<li>結果會依既有設定保存；也可能觸發已設定的報告、Vault 更新或通知。</li><li>明確選取的主機會略過停用開關；停用的跳板仍不可使用。不會自動安裝相依套件。</li>${pairs.some(p=>(p.side_effects||[]).length)?'<li>Recipes 有宣告操作影響，請展開下方詳細計畫確認。</li>':''}</ul></section><details class="panel recipe-review-details"><summary>詳細執行計畫（帳號、參數與技術資料）</summary>${plan.pending?'<p>驗證完成後提供帳號、參數與技術資料。</p>':renderTechnicalReview(plan,e)}</details><p id="recipe-execution-error" role="alert"></p><div class="recipe-confirmation"><p id="recipe-preview-status" class="field-hint" role="status" aria-live="polite" aria-atomic="true"></p><label><input id="recipe-confirm" type="checkbox" aria-describedby="recipe-preview-status"> 我已確認主機、菜色與執行影響。</label></div><div class="recipe-actions"><button class="button primary" id="recipe-start" disabled>確認執行這 ${pairs.length} 項工作</button><button class="button" id="recipe-edit">${plan.host_recipe?'返回參數設定':'返回選菜'}</button></div><p id="recipe-start-status" class="field-hint" role="status" hidden><span class="recipe-task-spinner" aria-hidden="true"></span> <span id="recipe-start-status-text"></span></p>`;
}

function renderTechnicalReview(plan,e) {
  return `<details><summary>你填寫的本次參數覆寫</summary><pre>${e(j(plan.overrides||[]))}</pre></details><p>Profile：<strong>${e(plan.profile)}</strong> · 共 ${plan.pairs.length} 次執行 · 每次命令／連線 timeout ${e(plan.timeout)} 秒；每個本機 worker 最長 ${e(plan.worker_deadline_seconds)} 秒${plan.worker_stage_deadline_seconds&&plan.connection_groups?.some(group=>group.references.length>1)?`，共用 worker 的每個階段最長 ${e(plan.worker_stage_deadline_seconds)} 秒`:""}。</p><p>明確選取主機會覆寫該目標的 host／source／recipe enabled 開關，不會修改設定；停用的跳板仍禁止使用。依賴不會自動安裝。保存結果後也可能派送此 Profile 已啟用的 consumers（例如產生 Vault 或寄信）；請先確認私有配置的效果。</p>${plan.pairs.map(p=>p.skip_reason==='linux_required'?`<article class="panel roadmap-section"><h3>${e(p.reference)}</h3><p>${e(p.host_id)} · ${linuxOnlySkip}</p></article>`:`<article class="panel roadmap-section"><h3>${e(p.reference)}</h3><p>目標：<strong>${e(p.host_id??'本機離線報告')}</strong> · 版本 ${e(p.version)} · 操作性質 ${e(p.access_mode)}</p><p>設定登入帳號：${e(p.identity.login_user||'本機／尚未指定')} · 執行方式 ${e(p.identity.requested?.via||'本機報告')}${p.identity.requested?.user?' → '+e(p.identity.requested.user):''}。身分尚未連線驗證。${p.identity.inventory_root_selection?'Inventory 會依已授權的設定嘗試其帳號／root 選擇政策。':''}</p>${p.inventory_selection?`<div class="inventory-reviewed"><p>Inventory 範圍：${p.inventory_selection.mode==='default'?'預設一般工作':p.inventory_selection.mode==='jobs'?'自選工作組':'自選欄位'} · ${p.inventory_selection.jobs.length} 組／${p.inventory_selection.properties.length} 個欄位</p><p>${e(p.inventory_selection.jobs.map(id=>inventoryJobs[id]||id).join('、'))}</p><details><summary>實際選取欄位</summary><pre>${e(j(p.inventory_selection.properties))}</pre></details></div>`:''}${p.kind==='report'?`<p>報告輸入結果：${e((p.input_ids||[]).join('、')||'沒有明確結果檔；依此報告的宣告選取資料')}</p>`:''}<p>有效參數名稱：${e(p.variable_names.join('、')||'無')}；參數值只在本次預覽記憶體中保留。</p><pre>${e(j(p.invocation))}</pre><details><summary>宣告副作用</summary><pre>${e(j(p.side_effects))}</pre></details></article>`).join('')}${(plan.connection_groups||[]).map(g=>`<section class="panel"><h3>${e(g.host_id)} · 共用一個主機連線</h3><p>先 login，後 root；不同主機獨立執行，失敗不自動重新連線。</p>${g.composition.members.map(m=>`<h4>${e(m.reference)}</h4><ul>${m.routines.map(r=>`<li>${e(r.id)} · ${e(r.required_permission)}${r.platforms.length?' · 平台：'+e(r.platforms.join('、')):''} · ${e(r.properties.length)} 個宣告欄位</li>`).join('')}</ul>`).join('')}</section>`).join('')}<p>Routine recipes 依主機共用連線；其他執行工具仍獨立執行。失敗不自動重試。CLI runner 的進度會顯示在下方，並非完整逐命令終端。停止會略過後續工作並終止所屬本機 worker；遠端命令停止與清理仍需另外確認。</p>`;
}

export {renderRun} from '../recipe-run-view.mjs';

export const copy = {
 loading:'正在準備菜單…',
 unauthorized:'請先登入管理帳號。',
 failure:detail=>(detail==='host_recipe_requires_host_page'?'此為主機限定 Recipe，請從主機專頁操作。':detail==='preflight_inputs_changed_retry'?'驗證期間設定或菜色檔案已變更，請返回選菜後重新檢閱。':detail==='recipe_disabled_on_plate'||detail==='meal_disabled_on_plate'?'選取項目或套餐成員已在此 Profile 的網頁餐盤停用。請重新載入餐盤並檢查選擇。':detail==='invalid_recipe_threads'?'同時執行數必須是大於零的整數。':`無法完成操作（${detail}）。請檢查選擇、必要參數與私有設定；不會自動重試。`),
 jsonError:(name,type)=>`${name}：請使用 ${type} 的 JSON 格式。`,
 typeError:(name,type)=>`${name}：資料型別需為 ${type}。`,
 selected:count=>`已選 ${count} 道菜色`,
 noHistory:'尚無 Web 執行紀錄。',
 setApplied:'已套用使用者套餐；尚未執行。',
 missingSet:count=>`套餐有 ${count} 個已不可用項目，未加入餐盤。`,
 inventoryEmpty:'請至少勾選一組工作或一個欄位；若要沿用一般工作，請選擇預設模式。',
};

export function renderRecipeChoice(item,e,profile,{selected=false,configure=false}={}) {
 if(hostOnly(item)&&!configure)return '';
 const meal=item.entry_kind==='meal';
 const target='/recipes?'+new URLSearchParams({...(profile?{profile}:{}),[meal?'meal':'recipe']:item.reference});
 const needsAgent=item.launch?.mode==='agent';
 const status=hostOnly(item)?'主機限定，請移出套餐':item.plate_enabled===false?'餐盤已停用':item.has_disabled_member?'含餐盤已停用項目':needsAgent?'請到專頁複製 agent prompt':item.runnable?'':'不可執行';
 const selectable=item.runnable&&(configure||plateEnabled(item)&&!needsAgent);
 return `<div class="menu-recipe${selected?' is-selected':''}" data-choice><input type="checkbox" aria-label="挑選 ${e(item.title)}" ${meal?'data-set':'data-dish'}="${e(item.reference)}"${selected?' checked':''}${selectable||selected?'':' disabled'}><span><a class="menu-recipe-title" target="_blank" rel="noopener" href="${e(target)}">${e(item.title)}</a>${item.is_meal||meal?' <small class="menu-meal-label">套餐</small>':''}<small><code>${e(item.reference)}</code></small>${item.purpose?`<span class="menu-recipe-purpose">${e(item.purpose)}</span>`:''}${status?`<small>${e(status)}</small>`:''}</span></div>`;
}
export function renderCategoryGuide(categories,blueprint,e,renderItems,closed) {
 return categories.map(category=>{
  const scope=(blueprint?.capabilities||[]).filter(cap=>cap.domain===category.id);
  const heading=`recipe-category-${category.id}`;
  return `<details class="panel menu-domain" data-domain="${e(category.id)}"${closed.has(category.id)?'':' open'}><summary><h2 id="${e(heading)}">${e(category.title)}</h2></summary>
  ${category.description?`<p>${e(category.description)}</p>`:''}${scope.length?`<h3>涵蓋範圍</h3><ul class="menu-capabilities">${scope.map(cap=>`<li><div><strong>${e(capabilities[cap.id]||cap.title)}</strong></div><p class="menu-capability-scope">${e(cap.scope_note)}</p></li>`).join('')}</ul>`:''}
  ${renderItems(category.id,heading)}</details>`;
 }).join('');
}
export function renderActiveRunLink(profile,run,e) {
 if(!run)return '';
 const title=run.state==='stopping'?'開啟停止中的餐盤河道':'開啟執行中的餐盤河道';
 return `<a class="button primary" href="${e(url('/recipe-plate',profile,{run:run.id}))}">${title}</a>`;
}
export function renderRecipePicker(items,categories,profile,e,{configure=false,refs=new Set()}={}) {
 return ` <div class="recipe-catalog-toolbar recipe-picker-filters"><div><label for="recipe-plate-query">搜尋</label><input type="search" id="recipe-plate-query" placeholder="搜尋名稱、用途或路徑"></div>
 ${configure?'':`<div><label for="recipe-plate-kind">類型</label><select id="recipe-plate-kind"><option value="meal">套餐</option><option value="recipe">Recipe</option><option value="">全部</option></select></div>`}
 <div><label for="recipe-plate-category">分類</label><select id="recipe-plate-category"><option value="">全部分類</option>${categories.map(({id,title})=>`<option value="${e(id)}">${e(title)}</option>`).join('')}</select></div></div>
 <p id="recipe-choices-empty" class="field-hint" role="status" ${items.length?'hidden':''}>${configure?'沒有符合條件的 Recipe。':'沒有符合條件的 Recipe 或套餐。'}</p>
 <div class="menu-choice-list">${items.map(item=>renderRecipeChoice(item,e,profile,{selected:refs.has(item.reference),configure})).join('')}</div>`;
}
export function renderLayout(data,items,categories,profile,e) {
 return `<div class="page-heading"><div><h1>執行餐盤</h1>${profile?'<span id="menu-active-run"></span>':''}</div></div>
 ${data.status!=='success'?'<p role="status" class="detail-note">部分 Recipe 來源未能讀取，以下列出已讀取的項目。</p>':''}
 <section class="panel menu-stage" id="recipe-choices"><h2>挑選 Recipe 與套餐</h2>
 ${renderRecipePicker(items,categories,profile,e)}</section><section class="panel menu-stage" id="recipe-hosts"><h2>主機挑選</h2>${profile?'':'<p class="field-hint">尚未設定預設 Profile · <a href="/settings/profiles">管理 Profiles</a></p>'}<div class="menu-host-all"><label><input type="checkbox" data-all-hosts ${data.hosts.some(h=>h.enabled!==false)?'':'disabled'}> All · 全部啟用主機</label></div><h3>Group · 群組</h3><div class="menu-host-grid">${(data.groups||[]).map(g=>`<label><input type="checkbox" data-group="${e(g.id)}" ${g.host_ids.some(id=>data.hosts.some(h=>h.host_id===id&&h.enabled!==false))?'':'disabled'}> ${e(g.title)} <small>${e(g.host_ids.filter(id=>data.hosts.some(h=>h.host_id===id&&h.enabled!==false)).length)} 台</small></label>`).join('')||'<p class="field-hint">尚無群組。</p>'}</div><h3>個別主機</h3><div class="menu-host-grid">${data.hosts.map(h=>`<label><input type="checkbox" data-host="${e(h.host_id)}"> ${e(h.title)}${h.title!==h.host_id?`<small>${e(h.host_id)}</small>`:''}${h.enabled===false?'<small>已停用</small>':''}</label>`).join('')||'<p class="field-hint">尚無可選主機。</p>'}</div><p class="field-hint">Group／All 只挑選啟用的主機；勾選只更新餐盤，不會開始執行。</p></section><section class="panel menu-stage" id="recipe-plate"><div class="panel-heading"><h2>餐盤</h2><button class="button" type="button" id="menu-reset-plate">Reset · 清空餐盤</button>${profile?'<button class="button" id="menu-save-plate">存成使用者套餐</button>':''}</div><div id="recipe-plate-content" aria-live="polite"></div><p id="recipe-plate-disabled" role="status" hidden></p><p id="recipe-plate-save-hint" class="field-hint" hidden>存成套餐前，請先從餐盤移出套餐，改為勾選各道 Recipe。</p>${profile?'<button class="button primary" id="recipe-preview">檢閱並執行餐盤</button>':''}</section><dialog id="menu-editor-dialog"><div id="menu-editor-content"></div></dialog>`;
}
export function mealTree(set,data,e,profile) {
 const catalog=new Map([...(data.sets||[]),...(data.user_sets||[])].map(s=>[s.id,s]));
 const items=new Map(data.items.map(i=>[i.reference,i]));let budget=200;
 const render=(meal,path)=>{
  if(budget--<=0)return '<li>更多內容請在執行檢閱中查看。</li>';
  if(path.has(meal.id))return '<li>套餐引用循環，無法執行。</li>';
  const next=new Set([...path,meal.id]);
  return (meal.recipes||meal.references||[]).map(ref=>{
   const item=items.get(ref),href='/recipes?'+new URLSearchParams({...(profile?{profile}:{}),recipe:ref});
   return `<li>${item?`<a target="_blank" rel="noopener" href="${e(href)}">${e(item.title)}</a>`:`${e(ref)} · 目前不可用`}</li>`;
  }).join('')+(meal.meals||[]).map(id=>{const child=catalog.get(id);return child?`<li><details><summary>${e(child.title)}</summary><ul>${render(child,next)||'<li>空套餐</li>'}</ul></details></li>`:`<li>${e(id)} · 套餐目前不可用</li>`;}).join('');
 };
 return render(set,new Set())||'<li>空套餐</li>';
}
export function renderPlate(data,hosts,recipes,e,scopes={},meals=new Set(),profile='') {
 const selectedHosts=data.hosts.filter(h=>hosts.has(h.host_id));
 const selectedRecipes=data.items.filter(i=>recipes.has(i.reference));
 const catalog=new Map([...(data.sets||[]),...(data.user_sets||[])].map(s=>[s.id,s]));
 return `<div class="menu-plate-columns"><section><h3>主機 <span>${selectedHosts.length}</span></h3>${selectedHosts.length?`<ul>${selectedHosts.map(h=>`<li><strong>${e(h.title)}</strong>${h.title!==h.host_id?`<small>${e(h.host_id)}</small>`:''}</li>`).join('')}</ul>`:'<p class="field-hint">尚未挑選主機。</p>'}</section><section><h3>Recipes <span>${selectedRecipes.length}</span> · 套餐 <span>${meals.size}</span></h3>${selectedRecipes.length||meals.size?`<ul>${[...meals].map(id=>{const set=catalog.get(id);return `<li>${set?`<details><summary><strong>${e(set.title)}</strong> · 套餐</summary><ul>${mealTree(set,data,e,profile)}</ul></details>`:`${e(id)} · 套餐目前不可用`}<button class="button" type="button" data-remove-meal="${e(id)}">移出餐盤</button></li>`;}).join('')}${selectedRecipes.map(i=>`<li><strong>${e(i.title)}</strong><small>${e(i.reference)}</small>${!plateEnabled(i)?`<button class="button" type="button" data-remove-dish="${e(i.reference)}">移出餐盤</button>`:i.inventory_catalog?`<button class="button" type="button" data-scope="${e(i.reference)}">採集欄位${scopes[i.reference]?'（已自選）':''}</button>`:''}</li>`).join('')}</ul><p class="field-hint">執行時展開套餐；同一道 recipe 每台主機執行一次，採集欄位取聯集。</p>`:'<p class="field-hint">尚未挑選 Recipes 或套餐。</p>'}</section></div>`;
}

export function setEditorRecipes(data,saved) {
 const refs=new Set(saved.recipes);
 const items=data.items.filter(i=>refs.has(i.reference)||!i.targets?.hosts&&!i.is_meal&&i.reference!=='system/inventory/overview');
 const known=new Set(items.map(item=>item.reference));
 return [...items,...[...refs].filter(ref=>!known.has(ref)).map(reference=>({
  reference,title:reference,purpose:'此 Recipe 已不可用，請取消勾選後再儲存。',runnable:false
 }))].sort((a,b)=>a.reference.localeCompare(b.reference));
}

export function renderSetEditor(data,saved,e,{heading="儲存餐盤為套餐",profile=data.profile,items=setEditorRecipes(data,saved)}={}) {
 const refs=new Set(saved.recipes);
 const categories=[...Object.entries(domains).map(([id,title])=>({id,title})),...(data.custom_categories||data.preferences?.categories||[])];
 const nested=saved.meals||[];
 return `<form id="menu-set-form" class="meal-editor-form">
 <section class="panel"><h1>${e(heading)}</h1><div class="meal-editor-fields">
 <label>名稱<input name="title" required maxlength="120" value="${e(saved.title||'')}"></label>
 <label>說明<textarea name="description" rows="3" maxlength="2000">${e(saved.description||'')}</textarea></label>
 </div></section>
 <section class="panel"><h2>挑選 Recipe</h2>${renderRecipePicker(items,categories,profile,e,{configure:true,refs})}
 ${nested.length?'<p class="field-hint">儲存時會保留此套餐現有的套餐引用。</p>':''}</section>
 <section class="panel" data-set-scopes ${items.some(i=>i.inventory_catalog&&refs.has(i.reference))?'':'hidden'}><h2>各道 Recipe 的採集欄位</h2>
 ${items.filter(i=>i.inventory_catalog).map(i=>`<details data-set-scope="${e(i.reference)}" ${refs.has(i.reference)?'':'hidden'}><summary>${e(i.title)}</summary>${renderScopeEditor(i,saved.selections?.[i.reference],e)}</details>`).join('')}</section>
 <p id="menu-editor-error" role="alert"></p><div class="recipe-actions"><button class="button primary" type="submit">儲存套餐</button><button class="button" type="button" data-editor-cancel>取消</button></div></form>`;
}
export function renderCategoryEditor(categories,e) {
 return `<form id="menu-category-form"><h2>管理自訂分類</h2><p>Bundle 類別固定；你的 recipe 可以使用 Bundle 類別或自訂類別。</p><label>新增／修改<select name="category_id"><option value="">新增分類</option>${categories.map(c=>`<option value="${e(c.id)}">${e(c.title)}</option>`).join('')}</select></label><label>名稱<input name="title" required maxlength="120"></label><label>概要說明<textarea name="description" maxlength="2000"></textarea></label><p id="menu-editor-error" role="alert"></p><div class="recipe-actions"><button class="button" type="submit">儲存分類</button><button class="button" type="button" data-editor-cancel>取消</button></div></form>`;
}
export function renderSetDelete(saved,e,data={}) {
 const parents=[...(data.sets||[]),...(data.user_sets||[])].filter(s=>(s.meals||[]).includes(saved.id)||saved.id==='bundle:inventory-overview'&&(s.recipes||[]).includes('system/inventory/overview'));
 return `<h2>刪除套餐</h2><p>確認從此 Profile 刪除「${e(saved.title)}」？只移除此套餐及其引用。Recipe、主機與觀測資料會保留。</p>${parents.length?`<p>將同時從以下套餐移除引用：${parents.map(s=>e(s.title)).join('、')}。因此變空的套餐會保留並標示。</p>`:''}<p id="menu-editor-error" role="alert"></p><div class="recipe-actions"><button type="button" class="button" id="menu-delete-confirm">確認刪除套餐</button><button type="button" class="button" data-editor-cancel>取消</button></div>`;
}

export function renderScopeEditor(item,scope,e,{set=false}={}) {
 if(!item.inventory_catalog)return '';
 const data=item.inventory_catalog,selected=new Set(scope?.properties||Object.entries(data.properties).filter(([,p])=>scope?.jobs?scope.jobs.includes(p.job):data.jobs[p.job].enabled).map(([id])=>id));
 return `<section data-scope-ref="${e(item.reference)}"><label>採集範圍<select data-scope-mode><option value="default" ${scope?'':'selected'}>沿用這道 recipe 的預設欄位</option><option value="properties" ${scope?'selected':''}>自選欄位</option></select></label><div class="menu-editor-checks">${Object.entries(data.properties).map(([id,p])=>`<label><input type="checkbox" data-scope-property value="${e(id)}" ${selected.has(id)?'checked':''}> ${e(id)} <small>${e(p.description||'')}</small></label>`).join('')}</div><p class="field-hint">只有選「自選欄位」才套用以下勾選。缺少工具或權限仍會留下缺口；不會啟用排程。</p></section>`;
}
