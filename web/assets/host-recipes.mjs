import {workspaceUrl} from './workspace-url.mjs';
import {reviewPlate} from './recipe-execution.mjs';
import {readVariables,readInventorySelection} from './recipe-menu.mjs';
import {renderOperationFields,copy} from './locales/recipe-menu-zh-TW.mjs';

export function scopedPrompt(item,profile,host) {
 const values={profile,host_id:host};
 const prompt=item.launch.prompt.replace(/\{\{(profile|host_id)\}\}/g,(_,key)=>values[key]);
 return `本次僅限 Profile ${profile} 的主機 ${host}，Recipe ${item.reference}。若下列指示與此範圍不符，請停止並確認。\n\n${prompt}`;
}

export function hostSelectionForRecipe(item,host,form) {
 const choice={reference:item.reference,vars:readVariables(form,item.inputs?.variables||{}),inputs:[]};
 const scope=readInventorySelection(form,item.inventory_catalog);
 if(scope)choice.inventory_selection=scope;
 return {host_recipe:true,hosts:[host],recipes:[choice]};
}

export function renderHostRecipes(items,{profile,host,e}) {
 return items.filter(item=>item.targets?.hosts.includes(host.host_id)).map(item=>{
  const url=workspaceUrl('/recipes',profile,{recipe:item.reference});
  const agent=item.launch?.mode==='agent';
  const reason=!item.runnable?'尚未通過執行檢查':host.enabled===false?'主機已停用':!agent&&item.plate_enabled===false?'已停用網頁執行':'';
  const action=reason?`<p class="field-hint">${reason}</p>`:agent?
   `<button class="button" data-copy-host-prompt>複製 Agent Prompt</button>
    <details class="recipe-agent-prompt"><summary>檢視給 Agent 的指示</summary><textarea readonly rows="7" aria-label="Agent Prompt">${e(scopedPrompt(item,profile,host.host_id))}</textarea></details>
    <p role="status"></p>`:
   `<button class="button primary" data-run-host-recipe>執行</button>`;
  return `<article class="panel host-recipe" data-host-recipe="${e(item.reference)}"><h3>${e(item.title)}</h3>
   <p>${e(item.purpose||'')}</p><div class="recipe-actions"><a class="button" href="${e(url)}" aria-label="檢視詳情 · ${e(item.title)}">檢視詳情</a>${action}</div></article>`;
 }).join('')||'<p class="field-hint">這台主機尚無限定 Recipe。</p>';
}

export async function mountHostRecipes(root,{profile,host,e,l,request}) {
 const api=async(path,body)=>{
  try{return await request(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
  catch(error){throw new Error(error.status===401?copy.unauthorized:copy.failure(error.code||error.status));}
 };
 root.innerHTML=`<h2>主機限定 Recipe</h2><div data-host-recipes><p role="status">正在讀取…</p></div>
  <section class="panel"><h2>原有 Recipe 設定</h2><p>${e(l.recipesNote)}</p><ul>${host.recipe_references.map(r=>`<li>${e(r)}</li>`).join('')}</ul></section>`;
 const slot=root.querySelector('[data-host-recipes]');
 try{
  const data=await api('/api/v1/recipe-menu?'+new URLSearchParams({profile}));
  const list=()=>{
   slot.innerHTML=(data.status==='failed'?'<p role="status">部分來源無法讀取，清單可能不完整。</p>':'')+renderHostRecipes(data.items,{profile,host,e});
   for(const card of slot.querySelectorAll('[data-host-recipe]')){
    const item=data.items.find(i=>i.reference===card.dataset.hostRecipe);
    card.querySelector('[data-copy-host-prompt]')?.addEventListener('click',async()=>{
     const text=card.querySelector('textarea'),status=card.querySelector('[role=status]');
     try{await navigator.clipboard.writeText(text.value);status.textContent='已複製，請貼到 Agent 對話。';}
     catch{card.querySelector('details').open=true;text.focus();text.select();status.textContent='請手動複製已選取的文字。';}
    });
    card.querySelector('[data-run-host-recipe]')?.addEventListener('click',()=>{
     slot.innerHTML=`<form class="panel recipe-parameters"><h3>${e(item.title)} · ${e(host.host_id)}</h3>
      <p>本次參數留白沿用設定。請勿輸入密碼。</p>${renderOperationFields(item,e)}
      <p role="alert"></p><button class="button primary" type="submit">檢閱執行內容</button>
      <button class="button" type="button" data-cancel>取消</button></form>`;
     const form=slot.querySelector('form');
     form.querySelector('[data-cancel]').onclick=list;
     const picker=form.querySelector('[data-inventory-picker]');
     if(picker){
      picker.onchange=()=>{
       const mode=new FormData(form).get('_inventory_mode');
       for(const panel of picker.querySelectorAll('[data-inventory-mode]'))panel.hidden=panel.dataset.inventoryMode!==mode;
      };
      for(const button of picker.querySelectorAll('button'))button.onclick=()=>{
       for(const job of picker.querySelectorAll('[data-default]'))job.checked=button.hasAttribute('data-inventory-defaults')&&job.dataset.default==='yes';
      };
     }
     form.onsubmit=event=>{
      event.preventDefault();
      try{
       const selection=hostSelectionForRecipe(item,host.host_id,new FormData(form));
       reviewPlate(slot,{profile,selection,e,api,catalog:data,onEdit:()=>slot.replaceChildren(form),
        onStarted:run=>{location.href=workspaceUrl('/recipe-plate',profile,{run:run.id});}});
      }catch(error){form.querySelector('[role=alert]').textContent=error.message;}
     };
    });
   }
  };
  list();
 }catch(error){slot.textContent=error.message;}
}
