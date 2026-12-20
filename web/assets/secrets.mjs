const actions={add:'新增密碼',update:'修改',delete:'刪除',reveal:'顯示',copy:'複製',check:'檢查完整性'};
const purpose={'password':'登入 / su','sudo-password':'sudo','vars.su.password':'su','vars.sudo.password':'sudo'};
const label=row=>[row.host,row.user??'主機層級',row.field].join(' ／ ');
const errors={
  reauthentication_failed:'管理員密碼錯誤或登入已失效。',
  administrator_login_required:'請重新登入管理員帳號。',
  secret_rate_limited:'驗證次數過多，請稍後再試。',
  revision_conflict:'設定已變更，請重新載入清單。',
  secret_still_referenced:'另一個欄位仍引用這筆密碼，無法修改或刪除。',
  invalid_secret_value:'密碼不可為空，sudo 專用密碼不能使用保留值 false。',
  yaml_alias_edit_unsupported:'設定含 YAML 錨點或別名，無法安全修改。',
  default_profile_changed_reload:'預設 Profile 已變更，請重新載入。'
};

export function renderSecrets(rows,e,query='',checks=[]){
  return rows.map((row,index)=>{
    if(![label(row),row.source,row.reference,purpose[row.field]].some(v=>v.toLowerCase().includes(query.trim().toLowerCase())))return '';
    const state=checks.find(item=>item.host===row.host&&item.user===row.user&&item.field===row.field)?.state;
    const buttons=['reveal','copy','update','delete'].map(action=>
      `<button type="button" class="button" data-secret="${index}" data-action="${action}" aria-label="${e(actions[action]+' '+label(row))}">${actions[action]}</button>`).join('');
    return `<tr><th scope="row"><strong>${e(row.host)}</strong><small>${e(row.user??'主機層級')}</small></th>
      <td>${e(purpose[row.field])}<small>${e(row.field)}</small></td>
      <td><details><summary>${e(row.source)} · ${row.uses} 處引用</summary><code>${e(row.reference)}</code></details></td>
      <td>••••••••<small class="${state==='unavailable'?'secret-warning':''}">${state==='verified'?'已驗證':state==='unavailable'?'無法解密':'尚未檢查'}</small></td>
      <td><div class="secret-actions">${buttons}</div></td></tr>`;
  }).join('');
}

export async function mountSecrets(root,{profile,e,setBreadcrumb,request}){
  const post=(action,values={})=>request('/api/v1/secrets/'+action,{
    method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile,...values})
  });
  setBreadcrumb([{label:'主機',url:'/hosts'},{label:'Secrets'}]);
  let snapshot=await post('list'),checks=[],timer,epoch=0;
  root.innerHTML=`<a class="host-back" href="/hosts">← 主機</a>
    <div class="page-heading host-page-heading"><div>
    <h1>Secrets</h1><p class="intro">管理 OpsFeast 保存的密碼，不會變更遠端帳號。每次操作都需驗證管理員密碼。</p></div>
    <div class="secret-actions"><button class="button" id="secret-check">檢查完整性</button>
    <button class="button primary" id="secret-add">＋ 新增密碼</button></div></div>
    <section class="panel secret-list"><div class="host-list-heading"><div><h2 id="secret-title"></h2>
    <p>金鑰保管 · ${snapshot.provider==='keychain'?'macOS 鑰匙圈':'使用者家目錄的私有金鑰檔'}　<a href="/hosts#convert-secrets">轉換現有明文密碼</a></p></div>
    <label>搜尋密碼引用<input id="secret-search" type="search" placeholder="主機、帳號、用途或來源檔" autocomplete="off"></label></div>
    <p role="status" id="secret-status"></p>
    <div class="secret-scroll"><table aria-labelledby="secret-title"><thead><tr><th>主機 / 帳號</th><th>用途</th><th>來源 / 引用</th><th>密碼</th><th>操作</th></tr></thead>
    <tbody></tbody></table></div></section>
    <dialog class="secret-dialog" aria-labelledby="secret-action"></dialog>`;
  const get=selector=>root.querySelector(selector);
  const dialog=get('dialog'),status=get('#secret-status'),search=get('#secret-search');
  function render(){
    get('#secret-title').textContent='密碼清單 · '+snapshot.rows.length;
    get('#secret-add').disabled=!snapshot.available.length;
    get('#secret-check').disabled=!snapshot.rows.length;
    get('tbody').innerHTML=renderSecrets(snapshot.rows,e,search.value,checks)||
      `<tr><td colspan="5">${snapshot.rows.length?'沒有符合條件的引用。':'尚無 Secret。請新增密碼，或從主機頁轉換明文密碼。'}</td></tr>`;
  }
  function clear(){
    epoch++;
    clearTimeout(timer);
    dialog.replaceChildren();
    if(dialog.open)dialog.close();
  }
  dialog.oncancel=event=>{event.preventDefault();clear();};
  window.addEventListener('pagehide',clear);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)clear();});
  function open(action,row){
    clear();
    const id=epoch,editing=action==='add'||action==='update';
    const note={
      check:'逐筆驗證目前引用的密碼能否解密，不會顯示密碼，也不會連線測試。',
      copy:'複製後，系統剪貼簿或同步紀錄可能保留密碼。請在使用後清除。',
      reveal:'顯示 30 秒，切換分頁或關閉視窗會立即隱藏。',
      delete:'將移除本機設定欄位及目前的加密紀錄。登入可能失敗，sudo 可能改用其他密碼。舊備份不會刪除。',
      update:'將替換本機密碼並移除原加密紀錄。請先確認遠端密碼。',
      add:'可選擇已宣告的帳號及已知登入帳號中尚未設定的欄位。'
    };
    dialog.innerHTML=`<form autocomplete="off"><h2 id="secret-action">${actions[action]}</h2><p>Profile：${e(profile)}</p>
      ${row?`<strong>${e(label(row))}</strong><small>${e(row.source)}</small>`:''}
      <p>${note[action]}</p>
      ${action==='add'?`<label>主機 ／ 帳號 ／ 欄位<select name="slot">${snapshot.available.map((item,i)=>`<option value="${i}">${e(label(item)+' · '+item.source)}</option>`).join('')}</select></label>`:''}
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
      const target=action==='add'?snapshot.available[Number(fields.slot.value)]:row;
      const payload={expected_revision:snapshot.revision,admin_password:fields.admin.value};
      if(target)Object.assign(payload,{host:target.host,user:target.user,field:target.field});
      if(editing)payload.password=fields.value1.value;
      const submit=form.querySelector('button[type=submit]');
      if(submit.disabled)return;
      submit.disabled=true;
      const writing=editing||action==='delete';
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
        if(action==='reveal'||action==='copy'){
          dialog.innerHTML=`<h2 id="secret-action">${e(label(row))}</h2><p>30 秒後自動關閉</p><pre></pre><div class="secret-actions"><button class="button primary" id="secret-close">立即隱藏</button></div>`;
          get('#secret-close').onclick=clear;
          get('#secret-close').focus();
          timer=setTimeout(clear,30000);
          if(action==='reveal'){
            dialog.querySelector('pre').textContent=result.password;
          }else{
            const copy=async()=>{
              if(epoch!==id)return;
              try{
                await navigator.clipboard.writeText(result.password);
                if(epoch===id){clear();status.textContent='已複製密碼，使用後請清除剪貼簿。';}
              }catch{
                if(epoch!==id)return;
                dialog.querySelector('pre').textContent='瀏覽器未允許自動複製，請按下方按鈕或檢查剪貼簿權限。';
                if(!get('#secret-retry')){
                  const retry=document.createElement('button');
                  retry.className='button';retry.id='secret-retry';retry.textContent='複製到剪貼簿';retry.onclick=copy;
                  dialog.querySelector('.secret-actions').prepend(retry);
                }
              }
            };
            await copy();
          }
          return;
        }
        clear();
        if(action==='check'){
          checks=result.checks;
          status.textContent=`已檢查 ${checks.length} 筆，${checks.filter(item=>item.state!=='verified').length} 筆無法解密。`;
        }else{
          status.textContent='已儲存，正在更新清單…';
          search.value='';
          try{snapshot=await post('list');}
          catch{status.textContent='已儲存，但無法更新清單，請重新載入。';return;}
          checks=[];
          status.textContent=`已${actions[action]} · ${label(target)}`+(result.previous_record==='unconfirmed'?'。舊加密檔移除狀態不明，請檢查儲存空間。':'');
        }
        render();
      }catch(error){
        if(epoch!==id)return;
        if(writing)status.textContent='';
        alert.textContent=errors[error.code]||'無法確認結果。請重新載入並檢查設定、金鑰與存取權限。';
        submit.disabled=false;
      }
    };
  }
  get('tbody').onclick=event=>{
    const button=event.target.closest('button[data-action]');
    if(button)open(button.dataset.action,snapshot.rows[Number(button.dataset.secret)]);
  };
  get('#secret-check').onclick=()=>open('check');
  get('#secret-add').onclick=()=>open('add');
  search.oninput=render;
  render();
}
