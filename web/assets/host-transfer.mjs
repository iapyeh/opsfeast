// Human-only, single-file host exchange. No persistent browser storage.
const messages = {
  reauthentication_failed:'管理員密碼錯誤，請重新輸入。',
  credential_destination_changed:'連線設定或跳板已改變，無法安全沿用原密碼。請保留原設定，或在檔案中明確指定新密碼。',
  foreign_secret:'檔案含 Secret 引用。請由來源環境重新匯出含明文密碼或不含密碼的 YAML。',
  invalid_host_yaml:'無法套用。請檢查 YAML 格式、主機、群組、跳板及 Recipe 路徑。',
  single_file_required:'只接受已整合的單一 YAML，不能引用其他檔案。',
  duplicate_host:'同一個 Host ID 出現多次，請修正後再試。',
  yaml_too_large:'單一 YAML 上限為 2 MiB。',
  yaml_alias_edit_unsupported:'不支援 YAML 錨點或別名，請先展開。',
  relative_recipe_source:'引用檔使用相對 Recipe 路徑，整合後位置會改變。請先改用明確的來源參照。',
  host_export_failed:'無法完成匯出。請檢查設定及 Secret 完整性，未下載部分資料。',
  no_host_changes:'沒有需要套用的變更。',
  secret_rate_limited:'驗證次數過多，請稍後再試。',
  secret_storage_failed:'無法建立加密記錄，請檢查金鑰保管服務及儲存空間。原設定未變更。'
};
export const transferMenu = `<button type="button" class="button" popovertarget="host-transfer-menu">匯入／匯出 ▾</button>
  <div id="host-transfer-menu" popover>
    <button type="button" data-transfer="redacted">匯出 hosts.yaml（不含密碼）</button>
    <button type="button" data-transfer="plaintext">匯出 hosts.yaml（含明文密碼）</button>
    <button type="button" data-transfer="import">匯入 hosts.yaml</button>
  </div>
  <dialog id="host-transfer" class="host-confirm-dialog" aria-labelledby="transfer-title"></dialog>`;

export function previewMarkup(plan,e){
  const list=(title,items)=>items.length?`<details><summary>${title}（${items.length}）</summary><ul>${items.map(name=>`<li>${e(name)}</li>`).join('')}</ul></details>`:'';
  return `<h3>異動預覽</h3>
    <p>新增 ${plan.added.length} · 修改 ${plan.updated.length} · 移除 ${plan.removed.length} · 未變更 ${plan.unchanged}</p>
    ${list('新增主機',plan.added)}${list('修改主機',plan.updated)}${list('移除主機',plan.removed)}${list('同名主機',plan.conflicts)}
    <p>沿用 ${plan.retained} 筆密碼。套用範圍內有 ${plan.plaintext} 筆明文，將轉換 ${plan.converted} 筆。</p>
    ${plan.removed_credentials?`<p class="secret-warning">將移除 ${plan.removed_credentials} 筆密碼設定，包含已移除的主機與帳號。</p>`:''}
    ${plan.plaintext>plan.converted?'<p class="secret-warning">未轉換的密碼會以明文寫入 hosts.yaml。</p>':''}
    ${plan.shared_changed?'<p class="secret-warning">群組、預設值或 Recipe 來源將變更，可能影響其他主機。</p>':''}
    ${plan.sources>1?`<p>現有 ${plan.sources} 個來源會整合到 hosts.yaml。舊引用檔仍保留在磁碟上，可能含明文。</p>`:''}`;
}

function download(blob) {
  const url=URL.createObjectURL(blob), a=document.createElement('a');
  a.href=url;a.download='hosts.yaml';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}

export function mountHostTransfer(root,{profile,snapshot,e}){
  const menu=root.querySelector('#host-transfer-menu'), dialog=root.querySelector('#host-transfer');
  const get=selector=>dialog.querySelector(selector);
  let busy=false;
  menu.ontoggle=()=>{
    if(!menu.matches(':popover-open'))return;
    const box=root.querySelector('[popovertarget="host-transfer-menu"]').getBoundingClientRect();
    menu.style.left=Math.max(8,box.right-menu.offsetWidth)+'px';
    menu.style.top=(box.bottom+menu.offsetHeight<innerHeight?box.bottom+4:Math.max(8,box.top-menu.offsetHeight-4))+'px';
  };
  menu.onclick=event=>{
    const action=event.target.closest('[data-transfer]')?.dataset.transfer;
    if(!action)return;
    menu.hidePopover();
    open(action);
  };
  function open(action){
    const importing=action==='import',plaintext=action==='plaintext';
    let plan=null;
    dialog.innerHTML=`<form>
      <h2 id="transfer-title">${importing?'匯入 hosts.yaml':plaintext?'匯出含明文密碼的 hosts.yaml':'匯出不含密碼的 hosts.yaml'}</h2>
      <p>Profile <strong>${e(profile)}</strong> · 目前共 ${snapshot.hosts.length} 台主機，包含停用的主機。</p>
      ${importing?`<fieldset><legend>來源與處理方式</legend>
        <label>單一 YAML 檔案<input type="file" accept=".yaml,.yml" required aria-describedby="transfer-limit"></label>
        <small id="transfer-limit">UTF-8，最多 2 MiB，不支援 include。</small>
        <label>匯入方式<select name="mode">
          <option value="keep">合併，保留既有同名設定</option>
          <option value="overwrite">合併，採用檔案中的同名設定</option>
          <option value="replace">取代全部，移除檔案中未列出的主機</option>
        </select></label>
        <p>同名主機以整筆為單位。合併時同名群組設定、default 及 recipe_sources 也依上述選擇處理。相同主機與帳號省略密碼欄位時會沿用原值。明確指定空字串或移除帳號則不保留。</p>
        <label class="draft-toggle"><input type="checkbox" name="convert" checked>將明文密碼轉換為 Secret</label>
        </fieldset><p>只匯入可信任的檔案。請先核對連線目的地、代理命令及 Recipe 來源。寫入前會備份原檔，註解和排版不會保留。</p>
        <div id="transfer-preview" aria-live="polite"></div>`:
        `<p>所有引用檔會整合為單一 YAML，不包含私鑰檔或其他外部檔案。</p>
        <p class="secret-warning">${plaintext?'會解開所有受管理的 Secret，下載檔包含明文密碼。請使用安全位置保存，搬移完成後刪除檔案。':'會移除已知的登入、su 和 sudo 密碼與 Secret 引用。自訂變數、代理命令等仍可能含敏感資料，分享前請檢查。'}</p>`}
      <div id="transfer-auth" ${importing?'hidden':''}><label>管理員密碼<input type="password" autocomplete="current-password" required ${importing?'disabled':''}></label></div>
      <p role="alert"></p>
      <div class="setup-actions"><button class="button primary" type="submit">${importing?'預覽異動':'驗證並下載'}</button>
      <button class="button" type="button" data-cancel>取消</button></div></form>`;
    const form=get('form'), file=get('[type=file]'), password=get('[type=password]'), submit=get('[type=submit]'), error=get('[role=alert]');
    const auth=get('#transfer-auth'),preview=get('#transfer-preview'),fieldset=get('fieldset');
    function reset(){
      plan=null;preview.replaceChildren();error.textContent='';auth.hidden=true;
      password.value='';password.disabled=true;submit.textContent='預覽異動';submit.disabled=false;
    }
    if(importing)fieldset.onchange=reset;
    dialog.oncancel=event=>{if(busy)event.preventDefault();};
    dialog.onclose=()=>{dialog.replaceChildren();plan=null;};
    get('[data-cancel]').onclick=()=>dialog.close();
    form.onsubmit=async event=>{
      event.preventDefault();if(busy||submit.disabled)return;
      const operation=!importing?'export':plan?'import':'preview';
      const body={profile,expected_revision:snapshot.revision};
      if(operation!=='preview')body.admin_password=password.value;
      password.value='';error.textContent='';busy=true;
      if(fieldset)fieldset.disabled=true;
      submit.disabled=true;get('[data-cancel]').disabled=true;
      let done=false,blocked=false;
      try{
        if(importing){
          const source=file.files[0];
          if(!source||source.size>2097152)throw Error('yaml_too_large');
          body.text=new TextDecoder('utf-8',{fatal:true}).decode(await source.arrayBuffer());
          body.mode=form.elements.mode.value;body.convert=form.elements.convert.checked;
          if(plan)body.preview_id=plan.preview_id;
        }else body.plaintext=plaintext;
        const response=await fetch('/api/v1/hosts/transfer/'+operation,{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        if(!response.ok){
          if(response.status===409)throw Error('stale');
          if(response.status===401)throw Error('login');
          if(response.status===404)throw Error('restart');
          throw Error((await response.json()).detail);
        }
        if(operation==='export'){
          download(await response.blob());dialog.close();
        }else if(operation==='preview'){
          plan=await response.json();
          preview.innerHTML=previewMarkup(plan,e);
          blocked=!(plan.added.length||plan.updated.length||plan.removed.length||plan.shared_changed||plan.converted);
          if(blocked)preview.insertAdjacentHTML('beforeend',`<p>${messages.no_host_changes}</p>`);
          else{
            auth.hidden=false;password.disabled=false;submit.textContent=body.mode==='replace'?'確認取代全部':'確認合併';
            preview.scrollIntoView({block:'nearest'});
          }
        }else{
          const result=await response.json();
          done=true;
          dialog.innerHTML=`<h2 id="transfer-title">匯入完成</h2><p>已轉換 ${result.converted} 筆密碼。備份編號 <code>${e(result.backup_id)}</code></p>
            ${result.secret_cleanup==='unconfirmed'?'<p role="alert">設定已寫入，但無法確認舊密碼是否清理完成。請檢查儲存空間與權限，勿重複匯入。</p>':''}
            ${result.audit_warning?'<p role="alert">已寫入設定，但未能記錄完成狀態。請勿重複匯入。</p>':''}
            <button type="button" class="button primary">更新主機清單</button>`;
          dialog.onclose=()=>location.reload();get('button').onclick=()=>dialog.close();get('button').focus();
        }
      }catch(ex){
        const hints={stale:'預覽或設定已改變，請重新整理後再試。',login:'請重新登入。',restart:'Web 服務尚未載入匯入／匯出功能，請重啟後再試。'};
        error.textContent=messages[ex.message]||hints[ex.message]||'操作未完成或無法確認結果。請重新整理檢查設定後再試。';
      }finally{
        busy=false;
        if(!done){
          if(fieldset)fieldset.disabled=false;
          submit.disabled=blocked;get('[data-cancel]').disabled=false;
        }
      }
    };
    dialog.showModal();
  }
}
