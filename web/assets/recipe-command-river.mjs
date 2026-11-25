import {formatDateTime} from './i18n.mjs';
import {readBlockText} from './console-reader-state.mjs';

const commandStates={streaming:'執行中',completed:'完成',success:'完成',failed:'失敗',
 timeout:'逾時',interrupted:'已中斷',unknown:'退出狀態未知',unsupported:'不支援'};
const outputStates={missing:'未捕捉',truncated:'已截斷',streaming:'接收中'};
const streamKeys=['command','stdout','stderr'];
const inlineBytes=262144;

function stream(row,key,title,e){
 const entry=row[key]||{};
 if(key==='stderr'&&entry.state==='captured'&&entry.text===''&&!entry.preview_truncated)return '';
 const note=outputStates[entry.state];
 const message=[note,entry.preview_truncated?'僅顯示預覽':null].filter(Boolean).join(' · ');
 if(!entry.text&&!message)return '';
 const caption=key==='stderr'||message?`${title}${message?' · '+message:''}`:'';
 return `<div class="recipe-transcript-${key}">${caption?`<div class="recipe-transcript-meta">${caption}</div>`:''}${entry.text?`<pre>${key==='command'?'$ ':''}${e(entry.text)}</pre>`:''}</div>`;
}

async function fillConsoleOutput(items,api,cache,current){
 const jobs=[];
 for(const row of items){
  for(const key of streamKeys){
   const entry=row[key];
   if(!entry?.preview_truncated||!entry.block_id||!row.session_id||entry.state==='streaming')continue;
   const path=`/api/v1/console-sessions/${encodeURIComponent(row.session_id)}/blocks/${encodeURIComponent(entry.block_id)}/content`;
   if(cache.has(path)){Object.assign(entry,cache.get(path));continue;}
   jobs.push(async()=>{
    try{
     const read=(offset,limit)=>{
      if(!current())throw Error('superseded_host');
      return api(`${path}?offset=${offset}&limit=${limit}`);
     };
     const first=await read(0,16384);
     const size=Math.min(first.total_bytes,inlineBytes);
     const text=await readBlockText({head:first.text,size},(offset,limit)=>offset===0?first:read(offset,limit));
     const content={text,preview_truncated:first.total_bytes>size};
     cache.set(path,content);
     Object.assign(entry,content);
    }catch{/* Retain the API preview and its label when the block cannot be read. */}
   });
  }
 }
 for(let i=0;i<jobs.length&&current();i+=4){
  await Promise.all(jobs.slice(i,i+4).map(load=>load()));
 }
}

function commandExitCode(row){
 return Number.isInteger(row.exitcode)&&row.exitcode!==0?`退出碼 ${row.exitcode}`:'';
}

function commandOutcome(row){
 const status=row.exitcode===0&&['completed','success'].includes(row.status)?null:commandStates[row.status]||row.status||'未知';
 return [status,commandExitCode(row),
  row.stop_reason?`停止原因 ${row.stop_reason}`:null,
  row.termination_status?`終止狀態 ${row.termination_status}`:null].filter(Boolean).join(' · ');
}

function renderCommandOutput(row,e){
 const outcome=commandOutcome(row);
 return `${stream(row,'stdout','stdout',e)}${stream(row,'stderr','stderr',e)}${outcome?`<div class="recipe-transcript-meta">${e(outcome)}</div>`:''}`;
}

export function renderSourceCommand(row,e){
 return `<div class="recipe-transcript recipe-source-command" tabindex="0" role="region" aria-label="來源命令與輸出">${stream(row,'command','命令',e)}${renderCommandOutput(row,e)}</div>`;
}

export function commandAccounts(tasks,host){
 const receipts=new Map();
 for(const task of tasks){
  if(task.host_id!==host||!task.result)continue;
  for(const receipt of [task.result,...(task.result.children||[])]){
   const reference=receipt.recipe?.reference||task.reference;
   if(!receipts.has(reference))receipts.set(reference,[]);
   receipts.get(reference).push(receipt);
  }
 }
 return row=>{
  const evidence=receipts.get(row.reference)||[];
  const routines=evidence.flatMap(receipt=>receipt.routine_evidence||[]);
  const started=Date.parse(row.started_at);
  const actors=new Set(routines.filter(routine=>routine.status!=='skipped'&&
   Date.parse(routine.started_at)<=started&&started<=Date.parse(routine.completed_at))
   .map(routine=>routine.actor?.username).filter(Boolean));
  if(actors.size===1)return {kind:'os',username:[...actors][0]};
  if(routines.length)return null;

  const identities=evidence.flatMap(receipt=>[
   ...(receipt.identity_evidence||[]),
   ...(receipt.execution_identity?.verified===true?[{...receipt.execution_identity.actual,role:'os'}]:[])
  ]);
  for(const kind of ['os','ssh']){
   const names=new Set(identities.filter(actor=>actor.role===kind).map(actor=>actor.username).filter(Boolean));
   if(names.size)return names.size===1?{kind,username:[...names][0]}:null;
  }
  return null;
 };
}

export function renderCommandRows(data,e,profile,titles=new Map(),expanded=new Set(),host=''){
 const banners=(data.status==='partial'?'<p role="status">部分命令證據無法讀取。</p>':'')+
  (data.recording_incomplete?'<p role="status">河道未能保存所有命令區塊。</p>':'');
 if(!data.items.length)return banners+`<p>${host?'這台主機':'本次餐盤'}目前沒有已捕捉的命令證據。</p>`;
 const previousByHost=new Map();
 return banners+data.items.map(row=>{
  const title=titles.get(row.reference);
  const previous=previousByHost.get(row.host);
  previousByHost.set(row.host,row);
  const account=row.account;
  const sameHeading=row.reference===previous?.reference&&account?.kind===previous?.account?.kind&&account?.username===previous?.account?.username;
  const heading=sameHeading?'':`<h4 class="recipe-transcript-recipe">${title&&title!==row.reference?`<strong>${e(title)}</strong>`:''}<code>${e(row.reference)}</code>${account?`<span class="recipe-transcript-account">${account.kind==='ssh'?'SSH 帳號':'執行帳號'} <code>${e(account.username)}</code></span>`:''}</h4>`;
  const exitCode=commandExitCode(row);
  const exitTimeAttrs=exitCode?` class="recipe-transcript-exit-time" title="${e(exitCode)}"`:"";
  const folded=!expanded.has(row.id),bodyId=`recipe-command-output-${e(row.id)}`;
  const timestamp=row.started_at?`<time datetime="${e(row.started_at)}"${exitTimeAttrs}>${e(formatDateTime(row.started_at))}</time>`:`<span${exitTimeAttrs}>時間未知</span>`;
  return `${heading}<article class="recipe-transcript-entry" data-command-id="${e(row.id)}"><header class="recipe-transcript-header"><div class="recipe-transcript-meta"><span class="recipe-transcript-host">${e(row.host||host)}</span><button type="button" data-fold-command aria-controls="${bodyId}" aria-expanded="${!folded}">${timestamp}</button>${row.source.startsWith('saved_')?'<span>已保存的歷史證據</span>':''}${row.result_id?`<a href="/logs?${e(new URLSearchParams({profile,result:row.result_id}))}">開啟已保存結果 →</a>`:''}</div><button type="button" data-copy-command aria-label="複製區塊內容">複製</button></header>${stream(row,'command','命令',e)}<div id="${bodyId}" data-command-output${folded?' hidden':''}>${renderCommandOutput(row,e)}</div></article>`;
 }).join('');
}

export function mountCommandRiver(panel,{profile,id,e,api,isLive,alive,hosts,titles,tasks=()=>[]}){
 const options=hosts.map(value=>`<option value="${e(value)}">${e(value)}</option>`).join('');
 panel.innerHTML=`<h3 id="recipe-host-river-heading">主機河道</h3><select data-trace-host aria-label="選擇主機"><option value="">全部</option>${options}</select><div class="recipe-transcript" data-trace-rows role="region" aria-labelledby="recipe-host-river-heading" tabindex="0"></div><p class="field-hint" data-trace-status role="status"></p><span class="host-visually-hidden" data-trace-copy-status role="status"></span>`;
 const host=panel.querySelector('[data-trace-host]');
 const rows=panel.querySelector('[data-trace-rows]'),status=panel.querySelector('[data-trace-status]');
 let items=[],total=0,request=0,pending=false,previous=null,source=null,updateTimer=null,again=false;
 let outputCache=new Map(),catalogRead,loading=true;
 const expanded=new Set();
 const showLoading=()=>{
  loading=true;
  rows.innerHTML=`<p class="recipe-transcript-loading" role="status"><span class="recipe-task-spinner" aria-hidden="true"></span> ${host.value?`正在讀取 ${e(host.value)} 的河道…`:'正在讀取所有主機的河道…'}</p>`;
  rows.scrollTop=0;
 };
 host.value='';
 showLoading();
 const stop=()=>{
  source?.close();source=null;
  clearTimeout(updateTimer);updateTimer=null;
 };
 panel.ownerDocument.defaultView?.addEventListener('pagehide',stop,{once:true});
 const renderEvidence=(data,older=false)=>{
  // A newest page without overlap can follow a burst larger than the page.
  // Keep a contiguous range so scrolling back can fetch the gap.
  const saved=new Map(items.map(row=>[row.id,row]));
  if(!older&&!data.items.some(row=>saved.has(row.id)))saved.clear();
  for(const row of data.items)if(!older||!saved.has(row.id))saved.set(row.id,row);
  const compare=(a,b)=>{
   const at=a.started_at||'',bt=b.started_at||'';
   return at===bt?(a.id<b.id?-1:a.id>b.id?1:0):at<bt?-1:1;
  };
  const next=[...saved.values()].sort(compare);
  if(!older)total=data.total??next.length;
  status.textContent=items.length<total&&older&&items.length===next.length?'往上捲動以重試讀取較早的命令。':'';
  const byHost=new Map();
  for(const task of tasks()){
   if(!byHost.has(task.host_id))byHost.set(task.host_id,[]);
   byHost.get(task.host_id).push(task);
  }
  const accounts=new Map();
  const evidence={items:next.map(row=>{
   if(!accounts.has(row.host))accounts.set(row.host,commandAccounts(byHost.get(row.host)||[],row.host));
   return {...row,account:accounts.get(row.host)(row)};
  }),status:data.status,recording_incomplete:data.recording_incomplete};
  const signature=JSON.stringify([evidence,next.map(row=>titles?.get(row.reference))]);
  if(signature===previous)return;
  previous=signature;
  const top=rows.scrollTop,height=rows.scrollHeight;
  const follow=!items.length||height-rows.clientHeight-top<32;
  const focused=panel.ownerDocument.activeElement;
  const focusedCommand=focused?.closest('[data-command-id]');
  const control=focused?.hasAttribute('data-fold-command')?'[data-fold-command]':'[data-copy-command]';
  items=next;
  rows.innerHTML=renderCommandRows(evidence,e,profile,titles,expanded,host.value);
  if(focusedCommand&&rows.contains(focusedCommand)===false){
   const replacement=[...rows.querySelectorAll('[data-command-id]')].find(block=>block.dataset.commandId===focusedCommand.dataset.commandId);
   replacement?.querySelector(control)?.focus({preventScroll:true});
  }
  rows.scrollTop=older?top+rows.scrollHeight-height:follow?rows.scrollHeight:top;
 };
 const refresh=async(force=false,older=false)=>{
  if(!alive()||!isLive())stop();
  if(!alive())return;
  if(pending&&!force){again=true;return;}
  const token=++request;
  pending=true;
  const offset=older?items.length:0;
  if(older)status.textContent='讀取較早的命令…';
  const query=new URLSearchParams({profile,offset});
  if(host.value)query.set('host',host.value);
  try{
   const data=await api('/api/v1/recipe-runs/'+id+'/commands?'+query);
   if(token!==request||!alive())return;
   if(!source&&isLive()&&Number.isInteger(data.seq)&&typeof EventSource!=='undefined'){
    source=new EventSource('/api/v1/console-sessions/'+id+'/stream?after='+data.seq);
    source.onmessage=event=>{
     if(!alive()||!isLive()){stop();return;}
     let block;
     try{block=JSON.parse(event.data).block;}catch{return;}
     const target=host.value?block?.target_id===profile+' / '+host.value:block?.target_id?.startsWith(profile+' / ');
     if(block?.recipe_trace&&target&&updateTimer===null)
      updateTimer=setTimeout(()=>{updateTimer=null;refresh();},220);
    };
    source.onerror=stop;
   }
   const content=fillConsoleOutput(data.items,api,outputCache,()=>token===request&&alive());
   if(loading){
    loading=false;
    renderEvidence(data,older);
   }
   if(titles&&data.items.some(row=>!titles.has(row.reference))){
    catalogRead??=api('/api/v1/recipe-menu?'+new URLSearchParams({profile})).then(data=>{
     for(const {reference,title} of data.items)if(title&&!titles.has(reference))titles.set(reference,title);
    }).catch(()=>{});
   }
   await Promise.all([content,catalogRead]);
   if(token!==request||!alive())return;
   renderEvidence(data,older);
  }catch{
   if(token===request){
    if(items.length)status.textContent=older?'無法讀取較早的命令。':'無法更新主機河道。';
    else rows.innerHTML=`<p role="alert">${host.value?`無法讀取 ${e(host.value)} 的河道。`:'無法讀取所有主機的河道。'}</p>`;
   }
  }finally{if(token===request){pending=false;if(again){again=false;refresh();}}}
 };
 function clearHost(){
  items=[];total=0;previous=null;
  outputCache=new Map();
  showLoading();
  status.textContent='';
 }
 function selectHost(name,{scroll=true,changed=false}={}){
  if(name!==''&&!hosts.includes(name))return;
  if(name!==host.value||changed){
   host.value=name;
   clearHost();
  }
  if(scroll){
   panel.scrollIntoView?.({block:'start'});
   host.focus?.({preventScroll:true});
  }
  return refresh(true);
 }
 host.addEventListener('change',()=>selectHost(host.value,{scroll:false,changed:true}));
 rows.addEventListener('scroll',()=>{
  if(rows.scrollTop<48&&items.length<total&&!pending)refresh(false,true);
 });
 rows.addEventListener('click',async event=>{
  const button=event.target.closest('button[data-fold-command], button[data-copy-command]');
  if(!button)return;
  const block=button.closest('[data-command-id]'),commandId=block.dataset.commandId;
  if(button.hasAttribute('data-fold-command')){
   const folded=expanded.delete(commandId);
   if(!folded)expanded.add(commandId);
   block.querySelector('[data-command-output]').hidden=folded;
   button.setAttribute('aria-expanded',String(!folded));
   return;
  }
  const row=items.find(item=>item.id===commandId);
  if(!row)return;
  const message=panel.querySelector('[data-trace-copy-status]');
  message.textContent='';
  const text=streamKeys.flatMap(key=>{
   const entry=row[key];
   if(!entry)return [];
   const lines=entry.text?[key==='command'?'$ '+entry.text:entry.text]:[];
   if(entry.preview_truncated)lines.push(`[${key} · 僅顯示預覽]`);
   if(outputStates[entry.state])lines.push(`[${key} · ${outputStates[entry.state]}]`);
   return lines;
  }).concat(commandOutcome(row)).filter(Boolean).join('\n');
  try{
   await panel.ownerDocument.defaultView.navigator.clipboard.writeText(text);
   message.textContent='已複製區塊內容。';
  }catch{
   message.textContent='無法複製區塊內容。';
  }
 });
 refresh.selectHost=selectHost;
 return refresh;
}
