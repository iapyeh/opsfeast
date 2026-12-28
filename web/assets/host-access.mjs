import {loadWidgets} from './profiling.mjs';

const path='/api/v1/hosts/access';
const states={pending:'等待中',running:'檢查中',success:'通過',failed:'失敗',skipped:'略過',unknown:'未確認'};
const tests={connection:'連線',identity:'身分驗證',su:'su',sudo:'sudo',restoration:'身分還原',cleanup:'連線清理'};
const reasons={
  authentication_failed:'登入驗證失敗',host_key_mismatch:'主機金鑰不符',unknown_host_key:'主機金鑰尚未確認',
  timeout:'連線逾時',connection_refused:'主機拒絕連線',name_resolution_failed:'無法解析主機名稱',
  missing_authentication_source:'缺少登入憑證來源',ssh_banner_unavailable:'未收到 SSH 協定識別訊息',
  already_root:'已是 root',sudo_disabled:'已停用 sudo',missing_su_password:'缺少 su 密碼',
  connection_failed:'連線失敗，請檢查主機、跳板與登入設定',connection_unverified:'未確認登入身分',
  login_unavailable:'登入帳號無法使用',login_cleanup_unverified:'未確認登入連線已清理',
  su_failed:'未通過 su',su_entry_failed:'無法切換帳號，請檢查 su 密碼與政策',
  sudo_entry_failed:'無法取得 root，請檢查 sudo 密碼與政策',sudo_failed:'sudo 失敗，請檢查密碼與政策',
  su_identity_failed:'切換帳號後身分驗證失敗',sudo_identity_failed:'sudo 後身分驗證失敗',
  cleanup_failed:'連線清理失敗',restoration_failed:'未能還原原本身分',identity_failed:'無法驗證帳號身分',
  identity_mismatch:'實際身分與設定不符',not_attempted:'未執行',restoration_unverified:'未確認身分還原'
};
export function selectAccessHosts(hosts,mode,group,checked){
  return hosts.filter(h=>h.enabled&&(mode==='all'||(mode==='group'&&h.groups.includes(group))||
    (mode==='manual'&&checked.has(h.host_id))));
}
function resultText(row){
  if(row.reason_code==='sudo_disabled')return '停用';
  if(row.reason_code==='already_root')return '不需要';
  return states[row.status]||states.unknown;
}
export function accessDetails(row,e){
  if(!row.tests)return '';
  return `<h3>${e(row.host)} · 帳號檢查明細</h3><div class="access-scroll"><table><thead><tr><th>帳號</th><th>檢查</th><th>結果</th><th>說明</th></tr></thead>
  <tbody>${row.tests.map(t=>`<tr><th scope="row">${e(t.user)}</th><td>${e(tests[t.test]||t.test)}</td><td data-state="${e(t.status)}">${e(resultText(t))}</td><td>${e(reasons[t.reason_code]||t.reason_code||'—')}</td></tr>`).join('')}</tbody></table></div>
  ${row.status==='failed'?`<p>主機檢查代碼：<code>${e(row.reason)}</code></p>`:''}`;
}
function operation(row,test){
  const steps=row.tests?.filter(t=>t.test===test)||[];
  if(!steps.length)return '—';
  if(steps.length===1)return resultText(steps[0]);
  if(steps.some(t=>t.status==='failed'))return '失敗';
  const applicable=steps.filter(t=>!['sudo_disabled','already_root'].includes(t.reason_code));
  if(!applicable.length)return '免測';
  return applicable.every(t=>t.status==='success')?'通過':'略過';
}
function summary(row,index){
  const connection=row.tests?.find(t=>t.test==='connection');
  return {recid:index+1,su:operation(row,'su'),sudo:operation(row,'sudo'),host:row.host,status:states[row.status]||states.unknown,
    login:row.login||row.user||'—',connection:connection?resultText(connection):'—',
    root:row.root?`可用 · ${row.root.user} (${row.root.via})`:row.tests?'未確認':'—'};
}
function scopeTitle(scope){
  return scope?scope.test==='connection'?'測試連線':`測試 ${scope.test} · ${scope.user}`:'完整檢查';
}
function previousRun(run){
  if(!run)return '';
  const rows=Object.values(run.hosts);
  const outcome=run.status==='error'?'中斷':rows.length===1?`${rows[0].host} ${states[rows[0].status]}`:
    ['success','failed','skipped','unknown'].map(s=>states[s]+' '+rows.filter(r=>r.status===s).length).join('、');
  return `上次${scopeTitle(run.scope)}（${new Date(run.started_at).toLocaleString('zh-TW')}）· ${outcome}。新檢查會取代該結果。\n`;
}

export function savedHostTester({host,profile,request,getRevision,dirty,editorError,e}){
  let testing=false;
  const latest=()=>request(path+'?'+new URLSearchParams({profile})).then(data=>data.run);
  return async (test,user,node)=>{
    if(testing)return;
    if(!host.enabled||dirty()){node.textContent='請先儲存變更並確認主機已啟用，再測試已儲存的設定。';return;}
    const revision=getRevision(),scope={test,user},title=scopeTitle(scope);
    testing=true;
    try{
      const previous=await latest();
      if(previous?.status==='running'){node.textContent='此 Profile 正在檢查，請至「連線與權限檢查」查看進度。';return;}
      if(dirty()||revision!==getRevision()){node.textContent='設定已變更，請核對後再測試。';return;}
      const login=host.login_user||'連線時確認';
      const route=host.connection.local?'本機':`SSH${host.connection.via||host.has_inline_via?'（經跳板）':''}，${host.has_proxy_command?'會':'可能'}在本機執行代理命令`;
      const action=test==='connection'?'只驗證連線與登入身分，不執行 su 或 sudo。':
        test==='su'?`從登入帳號 su 到 ${user}，驗證身分後返回。`:
        `以 ${user} 執行 sudo 到 root，若非登入帳號會先 su 到該帳號。`;
      if(!confirm(`${previousRun(previous)}${profile} / ${host.host_id} · ${title}\n${route} · 登入帳號 ${login}\n${action}\n將依已儲存設定實際連線${test==='connection'?'一次':'最多兩次'}，可能留下稽核紀錄或造成帳號鎖定。離開頁面仍會繼續。確定測試？`))return;
      node.textContent=title+' · 檢查中…';
      node.scrollIntoView({block:'nearest'});
      const {run}=await request(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
        profile,hosts:[host.host_id],scope,expected_revision:revision,previous_id:previous?.id??null,confirm:true})});
      let current=run;
      while(current.status==='running'){
        await new Promise(resolve=>setTimeout(resolve,800));
        if(node.isConnected===false)return;
        current=await latest();
        if(current?.id!==run.id)throw new Error('superseded');
      }
      const row=current.hosts[host.host_id];
      const changed=revision!==getRevision()||dirty()?'（僅代表測試時已儲存的設定）':'';
      node.innerHTML=`<strong data-state="${e(row.status)}">${e(title)} · ${e(states[row.status]||states.unknown)}</strong> · ${e(new Date(current.started_at).toLocaleString('zh-TW'))}${changed}${accessDetails(row,e)}`;
      if(current.status==='error')node.textContent+=' 檢查中斷，請核對設定及登入帳號。';
    }catch(error){
      editorError(node,error,error.status===409?'設定或檢查紀錄已變更，請重新整理核對。':error.status===422?'請核對主機、登入帳號與權限設定。':'無法確認結果，請先至「連線與權限檢查」核對，避免重複執行。');
    }finally{testing=false;}
  };
}

let gridId=0;
export async function mountAccess(root,{snapshot,profile,e,request,setBreadcrumb,back,title}){
  const heading='連線與權限檢查',enabled=snapshot.hosts.filter(h=>h.enabled);
  setBreadcrumb([{label:title,url:back},{label:heading}]);
  const option=(value,label)=>`<option value="${e(value)}">${e(label)}</option>`;
  root.innerHTML=`<a class="host-back" href="${e(back)}">← 返回主機管理</a>
    <div class="page-heading host-page-heading"><div><h1>${heading}</h1>
    <p class="intro">檢查登入、切換帳號（su）與取得 root（sudo）。不執行配方，也不寫入盤點資料。</p></div></div>
    <div class="access-page"><section class="panel"><h2>檢查範圍</h2>
    <p>Profile <strong>${e(profile)}</strong> · ${enabled.length} 台已啟用，略過 ${snapshot.hosts.length-enabled.length} 台已停用主機。</p>
    <fieldset id="access-fields" disabled><legend class="host-visually-hidden">選取主機</legend>
      <div class="access-modes">${[['all','全部已啟用主機'],['group','依群組'],['manual','勾選主機']].map(([id,text],i)=>`<label><input type="radio" name="scope" value="${id}" ${!i?'checked':''}>${text}</label>`).join('')}</div>
      <label hidden id="access-group-label">選擇群組<select id="access-group"><option value="">請選擇</option>${snapshot.groups.map(g=>option(g.id,g.label===g.id?g.id:g.label+' · '+g.id)).join('')}</select></label>
      <div hidden id="access-manual">${enabled.map((h,i)=>`<label><input type="checkbox" value="${i}">${e(h.host_id)}${h.label?' · '+e(h.label):''}</label>`).join('')}</div>
      <details id="access-targets"><summary></summary><ul></ul></details>
      <p>將實際連線，可能執行代理命令，並逐一測試已設定帳號。失敗可能留下稽核紀錄或造成帳號鎖定。離開頁面後仍會繼續。</p>
      <button type="button" class="button primary" id="access-start">開始檢查</button>
    </fieldset><p role="alert" id="access-error"></p></section>
    <section class="panel"><h2>最近一次檢查</h2><p id="access-progress" role="status">讀取中…</p>
    <div id="access-results"></div><div id="access-detail" tabindex="-1"></div>
    <p class="field-hint">root 可用表示採集候選帳號在這次檢查中取得 UID 0，並通過身分還原與清理。實際配方仍會重新驗證。結果僅保留到下一次檢查或 Web 重啟。</p></section></div>`;
  const q=id=>root.querySelector('#access-'+id), fields=q('fields'), start=q('start');
  const box=q('results'),detail=q('detail'),progress=q('progress'),error=q('error');
  let selected=[],run=null,timer,grid,rows=[];
  const narrow=matchMedia('(max-width: 900px)');
  function update(){
    const mode=fields.querySelector('input[name=scope]:checked').value;
    q('manual').hidden=mode!=='manual';
    q('group-label').hidden=mode!=='group';
    const ids=new Set([...fields.querySelectorAll('input[type=checkbox]:checked')].map(c=>enabled[c.value].host_id));
    selected=selectAccessHosts(enabled,mode,q('group').value,ids);
    const targets=q('targets');
    targets.querySelector('summary').textContent=selected.length?`將檢查 ${selected.length} 台主機 · 查看帳號與連線方式`:'尚未選取可檢查的主機';
    targets.querySelector('ul').innerHTML=selected.map(h=>`<li><strong>${e(h.host_id)}</strong> · ${h.connection.local?'本機':'SSH'}${h.has_proxy_command?'（代理命令）':''} · 登入 ${e(h.login_user||'連線時確認')} ${h.users.map(u=>e(u.name)+(u.sudo?'':'（停用 sudo）')).join('、')}</li>`).join('');
    start.disabled=!selected.length;
  }
  fields.onchange=update;
  update();
  function show(index){
    const row=rows[index];
    if(!row?.tests)return;
    detail.innerHTML=accessDetails(row,e);
    detail.focus();
  }
  box.addEventListener('keydown',event=>{
    const button=event.target.closest('[data-access-index]');
    if(button&&['Enter',' '].includes(event.key)){
      event.preventDefault();
      event.stopPropagation();
      show(Number(button.dataset.accessIndex));
    }
  },true);
  box.addEventListener('click',event=>{
    const button=event.target.closest('[data-access-index]');
    if(button)show(Number(button.dataset.accessIndex));
  });
  let generation=0;
  async function render(){
    const version=++generation;
    grid?.destroy();grid=null;
    box.replaceChildren();
    if(!run){progress.textContent='目前沒有檢查紀錄。';return;}
    rows=Object.values(run.hosts);
    const count=status=>rows.filter(r=>r.status===status).length;
    const done=rows.length-count('pending')-count('running');
    const stamp=new Date(run.started_at).toLocaleString('zh-TW',{hour12:false});
    progress.textContent=`${scopeTitle(run.scope)} · ${stamp} · ${run.status==='running'?'檢查中':run.status==='error'?'檢查中斷':'檢查完成'} ${done} / ${rows.length} 台 · 通過 ${count('success')} · 失敗 ${count('failed')} · 略過 ${count('skipped')} · 未確認 ${count('unknown')}${run.scope?' · 未評估採集 root':' · root 可用 '+rows.filter(r=>r.root).length+' 台'}${run.revision!==snapshot.revision?'（檢查後設定已變更）':''}`;
    const records=rows.map(summary);
    const action=r=>rows[r.recid-1]?.tests?`<button class="access-open" type="button" data-access-index="${r.recid-1}" aria-label="查看 ${e(r.host)} 的檢查明細">查看明細</button>`:'';
    const cols=[['host','主機',17],['login','帳號',13],['connection','連線',9],['su','su',8],['sudo','sudo',9],['status','結果',9],['root','採集 root',23],['action','明細',12]];
    if(run.status!=='running'&&!narrow.matches){
      try{
        const {w2grid}=await loadWidgets(root.ownerDocument);
        if(version!==generation)return;
        grid=new w2grid({name:'hostAccess'+ ++gridId,fixedBody:false,multiSelect:false,
          show:{toolbar:false,emptyRecords:false},recordHeight:40,records,
          columns:cols.map(([field,text,width])=>({field,text,size:width+'%',sortable:field!=='action',
            render:field==='action'?action:r=>e(r[field])}))});
        grid.render(box);
        return;
      }catch{grid?.destroy();grid=null;}
    }
    box.innerHTML=records.map(r=>`<article><h3>${e(r.host)}</h3><p>${e(r.login)} · 連線 ${e(r.connection)} · su ${e(r.su)} · sudo ${e(r.sudo)} · 結果 <strong data-state="${e(rows[r.recid-1].status)}">${e(r.status)}</strong> · 採集 root ${e(r.root)}</p>${action(r)}</article>`).join('');
  }
  function fail(err){
    fields.disabled=true;
    progress.textContent='無法取得最新進度。';
    error.textContent=(err.status===409?'設定或最近一次檢查已變更。':err.status===401?'請重新登入。':'無法確認檢查狀態。')+' 請重新整理查看最新進度，避免重複執行。';
  }
  async function refresh(options){
    try{
      const result=await request(options?path:path+'?'+new URLSearchParams({profile}),options);
      if(run?.id!==result.run?.id){detail.replaceChildren();}
      run=result.run;
      fields.disabled=run?.status==='running'||!enabled.length;
      await render();
      if(run?.status==='running')timer=setTimeout(()=>refresh(),1000);
    }catch(err){fail(err);}
  }
  start.onclick=()=>{
    if(fields.disabled||!selected.length)return;
    const hosts=selected.map(h=>h.host_id);
    const previous=previousRun(run);
    if(!confirm(`${previous}確定連線至 ${profile} 的 ${hosts.length} 台主機並測試 su、sudo？\n${hosts.join('、')}`))return;
    fields.disabled=true;
    progress.textContent='正在送出檢查…';
    refresh({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      profile,hosts,expected_revision:snapshot.revision,previous_id:run?.id??null,confirm:true})});
  };
  narrow.onchange=render;
  window.addEventListener('pagehide',()=>{clearTimeout(timer);grid?.destroy();narrow.onchange=null;},{once:true});
  window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
  await refresh();
}
