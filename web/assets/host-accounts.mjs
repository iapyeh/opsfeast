// Credential values stay in the verified Secret dialog, outside account PATCH requests.
import {createSecretDialog,secretRequests,kind} from './secrets.mjs';
export function accountPatch(name,sudo,{remove=false,forget=false}={}) {
  return {users:{[name]:remove?null:forget?{sudo,forget_password:true}:{sudo}}};
}
export function accountRows(users,{l,e,host}) {
  function tests(user){
    if(!host?.enabled)return '';
    const button=(mode,label)=>`<button type="button" class="button" data-account-test="${mode}" data-user="${e(user.name)}" aria-label="${label} · ${e(user.name)}">${label}</button>`;
    const login=host.login_user===user.name;
    return (login?'':button('su','測試 su'))+(user.sudo?button('sudo',!login&&host.login_user?'測試 su → sudo':'測試 sudo'):'');
  }
  return users.map(user=>`<tr><th scope="row">${e(user.name)}</th><td>${e(user.sudo?l.on:l.off)}</td><td><div class="host-account-actions">${tests(user)}<button type="button" class="button" data-account-edit="${e(user.name)}">${e(l.accountEdit)}</button><button type="button" class="button" data-account-remove="${e(user.name)}">${e(l.accountRemove)}</button></div></td></tr>`).join('');
}
export function mountHostAccounts(root,{profile,host,l,e,request,getRevision,onSaved,onTest}) {
  let users=host.users.map(user=>({...user})),busy=false,editing=null,removing=false;
  root.innerHTML=`<section class="panel roadmap-section host-accounts-panel"><div class="panel-heading"><h2>${e(l.users)}</h2><button class="button primary" type="button" id="account-add">${e(l.accountAdd)}</button></div><p>${e(l.usersNote)}</p><p class="host-account-login">${e(l.connectionAccount)}：<strong>${e(host.login_user||l.unknown)}</strong> · ${e(l.connectionAccountHint)}</p><div class="host-account-list" id="account-list"></div><div class="host-test-result" id="account-test-result" role="status"></div><p id="account-status" class="host-account-status" role="status"></p></section><dialog class="host-confirm-dialog" id="account-dialog"><form id="account-form"><h2 id="account-title"></h2><p id="account-scope"></p><label>${e(l.accountName)}<input id="account-name" required maxlength="200" autocomplete="off"></label><p class="field-hint" id="account-name-hint">${e(l.accountNameHint)}</p><label class="draft-toggle" id="account-sudo-field"><input type="checkbox" id="account-sudo">${e(l.accountSudo)}</label><p class="field-hint" id="account-secret-hint">${e(l.accountSecretHint)}</p><section id="account-passwords" aria-labelledby="account-password-title" hidden>
    <fieldset class="account-storage">
      <legend id="account-password-title">${e(l.passwordTitle)}</legend>
      <div class="account-option" id="account-keep-field">
        <label class="draft-toggle" id="account-keep-label"><input type="radio" name="storage" id="account-keep" aria-controls="account-keep-body">${e(l.accountKeep)}</label>
        <div id="account-keep-body"><div id="account-password-actions"></div><p class="field-hint" id="account-keep-hint">${e(l.passwordHint)}</p></div>
      </div>
      <div class="account-option" id="account-forget-field" hidden>
        <label class="draft-toggle"><input type="radio" name="storage" id="account-forget" aria-controls="account-forget-hint" aria-describedby="account-forget-hint">${e(l.accountForget)}</label>
        <p class="field-hint" id="account-forget-hint">${e(l.accountForgetHint)}</p>
      </div>
    </fieldset>
    <div id="account-privileges" hidden></div>
    <p class="field-hint" role="status" id="account-password-status"></p>
    </section><p id="account-error" role="alert" tabindex="-1"></p><div class="setup-actions"><button class="button primary" id="account-save" type="submit"></button><button class="button" id="account-cancel" type="button">${e(l.cancel)}</button></div></form></dialog><dialog class="secret-dialog" aria-labelledby="secret-action"></dialog>`;
  const $=id=>root.querySelector('#'+id),dialog=$('account-dialog');
  const post=secretRequests(request,profile),status=$('account-password-status'),panel=$('account-password-actions');
  const privileges=$('account-privileges');
  function forgetting(){
    return !$('account-forget-field').hidden&&$('account-forget').checked;
  }
  function canSubmit(){
    return editing===null||removing||forgetting()||
      $('account-sudo').checked!==users.find(user=>user.name===editing).sudo;
  }
  function syncActions(){
    const save=$('account-save');
    save.hidden=!canSubmit();
    save.textContent=removing?l.accountRemove:editing===null?l.accountSave:l.accountSaveChanges;
    $('account-cancel').textContent=save.hidden?l.accountClose:l.cancel;
  }
  $('account-sudo').onchange=syncActions;
  function syncStorage(){
    syncActions();
    const hasPassword=!$('account-forget-field').hidden;
    const forget=forgetting();
    $('account-keep-label').hidden=!hasPassword;
    $('account-keep-body').hidden=forget;
    $('account-forget-hint').hidden=!forget;
  }
  $('account-keep').onchange=$('account-forget').onchange=syncStorage;
  let generation=0,showSecret;
  async function loadPasswords(user,saved=null){
    const token=++generation,revision=getRevision();
    panel.innerHTML=privileges.innerHTML='';
    privileges.hidden=true;
    const warning=saved?.previous_record==='unconfirmed'?'。'+l.cleanupWarning:'';
    const refreshFailed=l.passwordRefreshFailed+warning;
    status.textContent=saved?l.passwordRefreshing:l.passwordLoading;
    const current=()=>generation===token&&dialog.open&&editing===user.name;
    let snapshot;
    try{snapshot=await post('list');}
    catch{
      if(current())status.textContent=saved?refreshFailed:l.passwordLoadFailed;
      return;
    }
    if(!current())return;
    if(getRevision()!==revision||(!saved&&snapshot.revision!==revision)){
      status.textContent=saved?refreshFailed:l.errors.revision_conflict;
      return;
    }
    const belongs=item=>item.host===host.host_id&&item.user===user.name;
    const entries=snapshot.rows.filter(belongs);
    const empty=snapshot.available.find(item=>belongs(item)&&item.field==='password');
    if(saved){
      // A concurrent edit must not silently rebase an older account or host draft.
      let latest;
      try{latest=await request('/api/v1/hosts?'+new URLSearchParams({profile}));}
      catch{if(current())status.textContent=refreshFailed;return;}
      if(!current())return;
      const fresh=latest.hosts.find(item=>item.host_id===host.host_id);
      const policy=rows=>rows.map(item=>[item.name,item.sudo]).sort((a,b)=>a[0].localeCompare(b[0]));
      const changed=['connection','groups','enabled','label','description','source'].some(key=>
        JSON.stringify(fresh?.[key])!==JSON.stringify(host[key]));
      if(!fresh||changed||latest.revision!==snapshot.revision||
         JSON.stringify(policy(fresh.users))!==JSON.stringify(policy(users))){
        status.textContent=refreshFailed;
        return;
      }
      onSaved(snapshot.revision);
      user.has_password=!empty;
      $('account-forget-field').hidden=!user.has_password;
    }
    const login=entries.some(item=>item.field==='password');
    if(empty)entries.unshift(empty);
    const controlsFor=(item,index)=>{
      const button=(action,text)=>`<button type="button" class="button" data-credential="${index}" data-operation="${action}" aria-label="${e(text+' '+kind[item.field])}">${e(text)}</button>`;
      const controls=item===empty?button('add',l.passwordAdd):button('reveal',l.passwordShow)+
        (item.uses>1?`<small class="secret-warning">${e(l.passwordShared)}</small>`:button('update',l.passwordEdit));
      const title=item.field==='password'?'':`<strong>${e(kind[item.field])}</strong>`;
      return `<div class="account-credential">${title}<div class="secret-actions">${controls}</div></div>`;
    };
    const accountIndex=entries.findIndex(item=>item.field==='password');
    panel.innerHTML=accountIndex>=0?controlsFor(entries[accountIndex],accountIndex):
      `<p class="field-hint">${e(l.passwordLiteral)} <a href="/hosts#convert-secrets">${e(l.passwordConvert)}</a></p>`;
    $('account-keep-hint').hidden=!login&&!empty;
    privileges.innerHTML=entries.map((item,i)=>i===accountIndex?'':controlsFor(item,i)).join('');
    privileges.hidden=!privileges.innerHTML;
    syncStorage();
    status.textContent=saved?l.passwordSaved+warning:'';
    panel.onclick=privileges.onclick=event=>{
      const button=event.target.closest('button[data-credential]');
      if(!button||busy||!current())return;
      const item=entries[Number(button.dataset.credential)];
      if(!item||($('account-forget').checked&&item.field==='password'))return;
      showSecret??=createSecretDialog({get:selector=>root.querySelector(selector),dialog:root.querySelector('.secret-dialog'),
        profile,e,post,status,onComplete:async(action,result)=>{
          busy=true;$('account-save').disabled=true;$('account-cancel').disabled=true;
          try{await loadPasswords(users.find(item=>item.name===editing),result);}
          finally{busy=false;$('account-save').disabled=false;$('account-cancel').disabled=false;}
        }});
      showSecret(button.dataset.operation,item,snapshot);
    };
  }
  function render(){
    $('account-list').innerHTML=users.length?`<div class="table-scroll"><table class="roadmap-table"><thead><tr><th scope="col">${e(l.accountName)}</th><th scope="col">${e(l.sudo)}</th><th scope="col">${e(l.accountActions)}</th></tr></thead><tbody>${accountRows(users,{l,e,host})}</tbody></table></div>`:`<p>${e(l.noAccounts)}</p>`;
    root.querySelectorAll('[data-account-test]').forEach(button=>button.onclick=()=>onTest(button.dataset.accountTest,button.dataset.user,$('account-test-result')));
    root.querySelectorAll('[data-account-edit]').forEach(button=>button.onclick=()=>open(button.dataset.accountEdit));
    root.querySelectorAll('[data-account-remove]').forEach(button=>button.onclick=()=>open(button.dataset.accountRemove,true));
  }
  function open(name=null,remove=false){
    generation++;editing=name;removing=remove;
    const user=users.find(item=>item.name===name);
    $('account-title').textContent=remove?l.accountRemove:name?l.accountEdit:l.accountAdd;
    $('account-scope').textContent=(remove?l.accountRemoveHint:l.accountScope).replace('{host}',host.host_id);
    $('account-name').value=name||'';$('account-name').readOnly=name!==null;
    $('account-sudo').checked=user?user.sudo:false;
    $('account-sudo-field').hidden=remove;
    $('account-forget-field').hidden=remove||!user?.has_password;
    $('account-forget').checked=false;
    $('account-keep').checked=true;
    syncStorage();
    $('account-name-hint').hidden=remove;$('account-secret-hint').hidden=remove||!!user;
    $('account-passwords').hidden=remove||!user;
    $('account-error').textContent='';
    $('account-save').className=remove?'button danger':'button primary';
    dialog.showModal();
    if(user&&!remove)loadPasswords(user);
    (remove?$('account-cancel'):name?$('account-sudo'):$('account-name')).focus();
  }
  $('account-add').onclick=()=>open();
  $('account-cancel').onclick=()=>{if(!busy)dialog.close();};
  dialog.oncancel=event=>{if(busy)event.preventDefault();};
  $('account-form').onsubmit=async event=>{
    event.preventDefault();if(busy||!canSubmit())return;
    const name=$('account-name').value.trim();
    if(!name||(!editing&&users.some(user=>user.name===name))){$('account-error').textContent=l.accountDuplicate;$('account-error').focus();return;}
    const forget=forgetting();
    const sudo=$('account-sudo').checked;
    busy=true;$('account-save').disabled=true;$('account-cancel').disabled=true;
    $('account-error').textContent=l.saving;
    try{
      const saved=await request('/api/v1/hosts',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile,host_id:host.host_id,expected_revision:getRevision(),changes:accountPatch(name,sudo,{remove:removing,forget})})});
      if(saved.configuration_changed!==true||typeof saved.revision!=='string')throw new Error('account_save_unconfirmed');
      onSaved(saved.revision);
      if(removing)users=users.filter(user=>user.name!==name);
      else{const user=users.find(item=>item.name===name);if(user){user.sudo=sudo;if(forget)user.has_password=false;}else users.push({name,sudo,has_password:false});}
      render();dialog.close();$('account-status').textContent=saved.secret_cleanup==='unconfirmed'?l.cleanupWarning:forget?l.accountForgot:l.accountSaved;$('account-add').focus();
    }catch(error){$('account-error').textContent=l.errors[error.code]||l.errors.default;$('account-error').focus();}
    finally{busy=false;$('account-save').disabled=false;$('account-cancel').disabled=false;}
  };
  render();
}
