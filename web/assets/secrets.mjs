const actions={add:'新增密碼',update:'修改',reveal:'顯示',check:'檢查完整性'};
export const kind={'password':'帳號密碼','sudo-password':'權限提升密碼','vars.su.password':'切換帳號密碼','vars.sudo.password':'權限提升密碼（變數設定）'};
const label=row=>[row.host,row.user??'主機層級',kind[row.field]].join(' ／ ');
const errors={
  reauthentication_failed:'管理員密碼錯誤或登入已失效。',
  administrator_login_required:'請重新登入管理員帳號。',
  secret_rate_limited:'驗證次數過多，請稍後再試。',
  revision_conflict:'設定已變更，請重新載入清單。',
  secret_still_referenced:'另一個欄位仍引用這筆密碼，無法修改。',
  invalid_secret_value:'密碼不可為空，權限提升密碼不能使用保留值 false。',
  yaml_alias_edit_unsupported:'設定含 YAML 錨點或別名，無法安全修改。',
  default_profile_changed_reload:'預設 Profile 已變更，請重新載入。'
};

const matches=(item,row)=>item.host===row.host&&item.user===row.user&&item.field===row.field;

export function renderSecrets(rows,e,query='',checks=[]){
  const key=row=>JSON.stringify([row.host,row.user]);
  const counts=new Map();
  for(const row of rows)counts.set(key(row),(counts.get(key(row))||0)+1);
  const groups=new Map(),needle=query.trim().toLowerCase();
  rows.forEach((row,index)=>{
    if(![label(row),row.source,row.reference,row.field].some(v=>v.toLowerCase().includes(needle)))return;
    if(!groups.has(row.host))groups.set(row.host,[]);
    groups.get(row.host).push(index);
  });
  function account(index){
    const row=rows[index];
    const state=checks.find(item=>matches(item,row))?.state;
    const buttons=['reveal','update'].map(action=>
      `<button type="button" class="button" data-secret="${index}" data-action="${action}"${row.uses>1&&action==='update'?' disabled':''} aria-label="${e(actions[action]+' '+label(row))}">${actions[action]}</button>`).join('');
    return `<tr><th scope="row">${e(row.user??'主機層級')}
      ${counts.get(key(row))>1?`<small>${e(kind[row.field])}</small>`:''}
      ${row.source==='hosts.yaml'?'':`<small>${e(row.source)}</small>`}
      ${row.uses>1?`<small class="secret-warning">${row.uses} 處共用，無法修改</small>`:''}
      ${state==='unavailable'?'<small class="secret-warning">無法解密，請檢查金鑰與加密紀錄。</small>':
        state==='failed'?'<small class="secret-warning">無法讀取密碼，請執行完整性檢查。</small>':''}</th>
      <td><div class="secret-actions">${buttons}</div></td></tr>`;
  }
  return Array.from(groups,([host,indices])=>
    `<tbody><tr class="secret-host"><th scope="rowgroup" colspan="2">${e(host)}</th></tr>
      ${indices.map(account).join('')}</tbody>`).join('');
}

export function secretRequests(request,profile){
  return (action,values={})=>request('/api/v1/secrets/'+action,{
    method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile,...values})
  });
}

export function createSecretDialog({get,dialog,status,profile,e,post,updateCheck=()=>{},onComplete}){
  let timer,epoch=0;
  function clear(){
    epoch++;
    clearTimeout(timer);
    dialog.replaceChildren();
    if(dialog.open)dialog.close();
  }
  dialog.oncancel=event=>{event.preventDefault();clear();};
  window.addEventListener('pagehide',clear);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)clear();});
  function open(action,row,snapshot){
    clear();
    const id=epoch,editing=action==='add'||action==='update';
    const note={
      check:'逐筆驗證目前引用的密碼能否解密，不會顯示密碼，也不會連線測試。',
      reveal:'顯示 30 秒，切換分頁或關閉視窗會立即隱藏。',
      update:'確認後立即替換本機密碼並清理舊紀錄，不會修改遠端密碼。',
      add:row?'確認後立即儲存至本機，不會修改遠端密碼。':'可選擇已宣告的帳號及已知登入帳號中尚未設定的欄位。'
    };
    dialog.innerHTML=`<form autocomplete="off"><h2 id="secret-action">${actions[action]}</h2><p>Profile：${e(profile)}</p>
      ${row?`<strong>${e(label(row))}</strong><small>${e(row.source)}</small>`:''}
      <p>${note[action]}</p>
      ${action==='add'&&!row?`<label>主機 ／ 帳號 ／ 密碼類別<select name="slot">${snapshot.available.map((item,i)=>`<option value="${i}">${e(label(item)+' · '+item.source)}</option>`).join('')}</select></label>`:''}
      ${editing?'<label>新的主機密碼<input type="password" name="value1" autocomplete="new-password" required></label><label>再次輸入主機密碼<input type="password" name="value2" autocomplete="new-password" required></label>':''}
      <label>OpsFeast 管理員密碼<input type="password" name="admin" autocomplete="off" required></label>
      <p role="alert" class="secret-warning"></p>
      <div class="secret-actions"><button type="button" class="button" id="secret-cancel">取消</button>
      <button type="submit" class="button primary">確認${actions[action]}</button></div></form>`;
    const form=dialog.querySelector('form'),fields=form.elements,alert=form.querySelector('[role=alert]');
    get('#secret-cancel').onclick=clear;
    dialog.showModal();
    form.onsubmit=async event=>{
      event.preventDefault();
      if(editing&&fields.value1.value!==fields.value2.value){alert.textContent='兩次輸入的主機密碼不一致。';return;}
      const target=action==='add'&&!row?snapshot.available[Number(fields.slot.value)]:row;
      const payload={expected_revision:snapshot.revision,admin_password:fields.admin.value};
      if(target)Object.assign(payload,{host:target.host,user:target.user,field:target.field});
      if(editing)payload.password=fields.value1.value;
      const submit=form.querySelector('button[type=submit]');
      if(submit.disabled)return;
      submit.disabled=true;
      const writing=editing;
      if(writing)status.textContent='若視窗在完成前關閉，請重新載入確認儲存結果。';
      fields.admin.value='';
      if(editing)fields.value1.value=fields.value2.value='';
      alert.textContent='正在驗證…';
      try{
        const pending=post(action,payload);
        delete payload.admin_password;
        delete payload.password;
        const result=await pending;
        if(epoch!==id||document.hidden)return;
        if(action==='reveal'){
          updateCheck(row,'verified');
          dialog.innerHTML=`<h2 id="secret-action">${e(label(row))}</h2>
            <p>密碼將在 30 秒後隱藏。</p><pre></pre>
            <p id="secret-copy-status" role="status">複製後請清除剪貼簿，系統可能保留複製紀錄。</p>
            <div class="secret-actions"><button type="button" class="button" id="secret-copy">複製</button>
            <button type="button" class="button primary" id="secret-close">立即隱藏</button></div>`;
          const value=dialog.querySelector('pre'),copy=get('#secret-copy'),feedback=get('#secret-copy-status');
          value.textContent=result.password;
          get('#secret-close').onclick=clear;
          get('#secret-close').focus();
          timer=setTimeout(clear,30000);
          copy.onclick=async()=>{
            if(epoch!==id||document.hidden||copy.disabled)return;
            copy.disabled=true;
            try{
              await navigator.clipboard.writeText(value.textContent);
              if(epoch===id)feedback.textContent='已複製密碼，使用後請清除剪貼簿。';
            }catch{
              if(epoch===id)feedback.textContent='無法寫入剪貼簿，請檢查瀏覽器權限或手動複製。';
            }finally{
              if(epoch===id)copy.disabled=false;
            }
          };
          return;
        }
        clear();
        await onComplete(action,result,target);
      }catch(error){
        if(epoch!==id)return;
        if(writing)status.textContent='';
        if(action==='reveal'&&error.code==='secret_operation_failed'){
          updateCheck(row,'failed');
        }
        alert.textContent=errors[error.code]||'無法確認結果。請重新載入並檢查設定、金鑰與存取權限。';
        submit.disabled=false;
      }
    };
  }
  return open;
}

export async function mountSecrets(root,{profile,e,setBreadcrumb,request}){
  const post=secretRequests(request,profile);
  setBreadcrumb([{label:'主機',url:'/hosts'},{label:'Secrets'}]);
  let snapshot=await post('list'),checks=[];
  root.innerHTML=`<a class="host-back" href="/hosts">← 主機</a>
    <div class="page-heading host-page-heading"><div>
    <h1>Secrets</h1><p class="intro">管理 OpsFeast 保存的密碼，不會變更遠端帳號。顯示、變更或檢查密碼前需驗證管理員密碼。</p></div>
    <button class="button primary" id="secret-add">＋ 新增密碼</button></div>
    <section class="panel secret-integrity" aria-labelledby="secret-integrity-title">
      <div><h2 id="secret-integrity-title">檢查完整性</h2>
      <p id="secret-check-hint">檢查目前 Profile 的所有密碼能否在本機解密，不受搜尋條件影響。檢查過程不會顯示密碼，也不會連線至遠端主機測試登入。</p>
      <p id="secret-result" role="status"></p></div>
      <button class="button" id="secret-check" aria-describedby="secret-check-hint">檢查全部密碼</button>
    </section>
    <section class="panel secret-list"><div class="host-list-heading"><div><h2 id="secret-title"></h2>
    <p>金鑰保管 · ${snapshot.provider==='keychain'?'macOS 鑰匙圈':'使用者家目錄的私有金鑰檔'}　<a href="/hosts#convert-secrets">轉換現有明文密碼</a></p></div>
    <label>搜尋密碼<input id="secret-search" type="search" placeholder="主機、帳號或來源檔" autocomplete="off"></label></div>
    <p role="status" id="secret-status"></p>
    <div class="secret-scroll"><table aria-labelledby="secret-title"></table></div></section>
    <dialog class="secret-dialog" aria-labelledby="secret-action"></dialog>`;
  const get=selector=>root.querySelector(selector);
  const dialog=get('dialog'),status=get('#secret-status'),search=get('#secret-search');
  const summary=get('#secret-result');
  function updateCheck(row,state){
    const previous=checks.find(item=>matches(item,row));
    if(previous?.state===state||(!previous&&state==='verified'))return;
    if(previous?.state==='unavailable'&&state==='failed')return;
    if(previous)previous.state=state;
    else checks.push({host:row.host,user:row.user,field:row.field,state});
    summary.textContent='';
    render();
  }
  function render(){
    get('#secret-title').textContent='密碼清單 · '+snapshot.rows.length;
    get('#secret-add').disabled=!snapshot.available.length;
    get('#secret-check').disabled=!snapshot.rows.length;
    const groups=renderSecrets(snapshot.rows,e,search.value,checks);
    get('table').innerHTML=`<thead><tr><th scope="col">帳號</th><th scope="col">操作</th></tr></thead>`+
      (groups||`<tbody><tr><td colspan="2">${snapshot.rows.length?'沒有符合條件的密碼。':'尚無 Secret。請新增密碼，或從主機頁轉換明文密碼。'}</td></tr></tbody>`);
  }
  const show=createSecretDialog({get,dialog,status,profile,e,post,updateCheck,onComplete:async(action,result,target)=>{
    if(action==='check'){
      checks=result.checks;
      const failed=checks.filter(item=>item.state!=='verified').length;
      summary.className=failed?'secret-warning':'';
      summary.textContent=failed?`共檢查 ${checks.length} 筆，${failed} 筆無法解密。請查看帳號旁的警告。`:
        `${checks.length} 筆密碼皆可正常解密。`;
      if(failed)search.value='';
    }else{
      status.textContent='已儲存，正在更新清單…';
      search.value='';
      try{snapshot=await post('list');}
      catch{status.textContent='已儲存，但無法更新清單，請重新載入。';return;}
      checks=[];
      summary.textContent='';
      status.textContent=`已${actions[action]} · ${label(target)}`+(result.previous_record==='unconfirmed'?'。舊加密檔移除狀態不明，請檢查儲存空間。':'');
    }
    render();
  }});
  const open=(action,row)=>show(action,row,snapshot);
  get('table').onclick=event=>{
    const button=event.target.closest('button[data-action]');
    if(button)open(button.dataset.action,snapshot.rows[Number(button.dataset.secret)]);
  };
  get('#secret-check').onclick=()=>open('check');
  get('#secret-add').onclick=()=>open('add');
  search.oninput=render;
  render();
}
