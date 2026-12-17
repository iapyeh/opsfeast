import {mealEntries} from './recipe-discovery.mjs';
import {agentMeal,plateEnabled,hostMeal} from './recipe-launch.mjs';
import {mealTree,renderSetEditor,renderSetDelete,setEditorRecipes} from './locales/recipe-menu-zh-TW.mjs';
import {bindRecipePicker,readScopeEditors} from './recipe-menu-layout.mjs';
import {workspaceUrl} from './workspace-url.mjs';

export function renderMealDetail(meal,data,{e,profile}) {
 const parents=[...(data.sets||[]),...(data.user_sets||[])].filter(m=>m.meals.includes(meal.id)||meal.id==='bundle:inventory-overview'&&(m.recipes||[]).includes('system/inventory/overview'));
 const restricted=hostMeal(meal,data);
 const bundled=meal.id.startsWith('bundle:');
 return `<a href="${e(workspaceUrl('/recipes',profile))}">← Recipes 與套餐清單</a><article class="panel"><h1>${e(meal.title)}</h1><p>${e(meal.description)}</p>
 <p>套餐 · ${bundled?'Bundle':'Profile 自訂'} · ${meal.runnable?'可執行':'不可執行'}</p><code>${e(meal.id)}</code>
 <div class="recipe-actions">${bundled?'':'<button class="button" id="meal-edit">修改套餐</button><button class="button" id="meal-delete">刪除套餐</button>'}
 ${!restricted&&meal.runnable&&plateEnabled(meal)&&!agentMeal(meal,data)&&profile?`<a class="button" href="${e(workspaceUrl('/recipe-plate',profile,{meal:meal.id}))}">加入執行餐盤</a>`:''}</div>
 ${!plateEnabled(meal)?`<p class="field-hint">${meal.plate_enabled===false?'此套餐已在餐盤停用。':'此套餐含餐盤已停用項目。'}</p>`:''}
 ${restricted?'<p>此套餐含主機限定 Recipe，不能加入餐盤。請從主機專頁操作，或修改套餐移除限定項目。</p>':agentMeal(meal,data)?'<p>此套餐包含需要 agent 協助的 Recipe；請開啟下方各 Recipe 專頁，複製建議 prompt 到對話。</p>':''}<h2>套餐內容</h2><ul>${mealTree(meal,data,e,profile)}</ul>
 ${parents.length?`<h2>引用此套餐的套餐</h2><ul>${parents.map(m=>`<li><a href="${e(workspaceUrl('/recipes',profile,{meal:m.id}))}">${e(m.title)}</a></li>`).join('')}</ul>`:''}
 <p class="field-hint">修改會影響之後引用此套餐的執行；主機屬於執行餐盤，已保存的執行紀錄不變。可執行表示靜態內容可展開，不是 enabled 設定或主機可用性保證。</p>
 <p role="status" id="meal-notice"></p></article><div id="meal-editor"></div><dialog id="meal-delete-dialog"><div id="meal-delete-content"></div></dialog>`;
}

export function readMealForm(form,existingMeals=[]) {
 const values=new FormData(form),recipes=[...form.querySelectorAll('[data-dish]:checked')].map(i=>i.dataset.dish);
 return {title:values.get('title').trim(),description:values.get('description'),recipes,
  meals:[...existingMeals],selections:readScopeEditors(form,recipes)};
}

export function confirmMealDeletion(dialog,content,meal,data,e,onConfirm) {
 content.innerHTML=renderSetDelete(meal,e,data);
 const cancel=content.querySelector('[data-editor-cancel]');
 const confirm=content.querySelector('#menu-delete-confirm');
 cancel.addEventListener('click',()=>dialog.close());
 dialog.oncancel=event=>{if(confirm.disabled)event.preventDefault();};
 confirm.addEventListener('click',async()=>{
  if(confirm.disabled)return;
  confirm.disabled=cancel.disabled=true;
  try{await onConfirm();dialog.close();}
  catch(error){content.querySelector('#menu-editor-error').textContent=error.message;}
  finally{confirm.disabled=cancel.disabled=false;}
 });
 dialog.showModal();
}

export function applyMealPreferences(data,preferences) {
 data.preferences=preferences;
 if(!Array.isArray(preferences.sets))return;
 const overrides=new Map(preferences.sets.map(meal=>[meal.id,meal]));
 const removed=new Set(preferences.removed_bundle_meals);
 data.sets=(data.sets||[]).filter(meal=>!removed.has(meal.id)).map(meal=>overrides.get(meal.id)||meal);
 data.user_sets=preferences.sets.filter(meal=>!meal.id.startsWith('bundle:'));
}

export function mountMealDetail(root,{data,id,profile,e,api,edit=false,copy=null,onDeleted=()=>{location.href=workspaceUrl('/recipes',profile);},onCreated=identifier=>{window.history.replaceState(null,'',workspaceUrl('/recipes',profile,{meal:identifier}));}}) {
 if(!profile){root.innerHTML='<p role="status">請先設定預設 Profile，再管理套餐。</p>';return;}
 const apply=preferences=>applyMealPreferences(data,preferences);
 const mutate=(action,changes)=>api('/api/v1/recipe-menu/preferences',{profile,expected_revision:data.preferences.revision,action,changes});
 const showEditor=(saved,editing=false)=>{
  const content=root.querySelector('#meal-editor');
  const items=setEditorRecipes(data,saved);
  content.innerHTML=renderSetEditor(data,saved,e,{heading:editing?'修改套餐':'建立套餐',profile,items});
  const form=content.querySelector('#menu-set-form');
  bindRecipePicker(form,items);
  const scopes=form.querySelector('[data-set-scopes]');
  const scopeSections=[...form.querySelectorAll('[data-set-scope]')];
  for(const input of form.querySelectorAll('[data-dish]')){
   input.addEventListener('change',()=>{
    input.closest('[data-choice]').classList.toggle('is-selected',input.checked);
    const section=scopeSections.find(section=>section.dataset.setScope===input.dataset.dish);
    if(section)section.hidden=!input.checked;
    scopes.hidden=!scopeSections.some(section=>!section.hidden);
   });
  }
  form.querySelector('[data-editor-cancel]').addEventListener('click',()=>editing?render():onDeleted());
  form.addEventListener('submit',async event=>{
   event.preventDefault();const button=event.submitter;button.disabled=true;
   try {
    const changes=readMealForm(form,saved.meals),before=new Set(data.user_sets.map(m=>m.id));
    const preferences=await mutate(editing?'set.update':'set.create',editing?{id:saved.id,...changes}:changes);
    apply(preferences);
    if(!editing){id=data.user_sets.find(m=>!before.has(m.id)).id;onCreated(id);}
    render();root.querySelector('#meal-notice').textContent='已儲存套餐；不會啟動執行。';
   }catch(error){content.querySelector('#menu-editor-error').textContent=error.message==='nested_meal_members_not_supported'?'目前只支援新增 Recipe。':error.message;button.disabled=false;}
  });
 };
 const render=()=>{
  if(id==='new'){
   root.innerHTML=`<a href="${e(workspaceUrl('/recipes',profile))}">← Recipes 與套餐清單</a><div id="meal-editor"></div>`;
   let saved={title:'',description:'',recipes:[],meals:[],selections:{}};
   if(copy){
    const source=mealEntries(data).find(meal=>meal.id===copy);
    if(!source){
     root.querySelector('#meal-editor').innerHTML='<p role="alert">找不到要複製的套餐。</p>';
     return;
    }
    const title=`${source.title}（副本）`;
    const members=source.recipes||source.references||[];
    const mealRefs=new Set(['system/inventory/overview',...data.items.filter(i=>i.is_meal).map(i=>i.reference)]);
    const recipes=members.filter(reference=>!mealRefs.has(reference));
    saved={title:title.length<=120?title:source.title,description:source.description,
     recipes,meals:[],selections:source.selections||{}};
    if(source.meals?.length||recipes.length!==members.length)root.querySelector('#meal-editor').insertAdjacentHTML('beforebegin','<p class="field-hint">複製只會帶入直接加入的 Recipe。請在下方挑選還需要加入的 Recipe。</p>');
   }else{
    try{const key='opsfeast-meal-prefill:'+data.preferences.scope_id,raw=sessionStorage.getItem(key);sessionStorage.removeItem(key);if(raw)saved={...saved,...JSON.parse(raw),meals:[]};}catch{}
   }
   showEditor(saved);return;
  }
  const meal=mealEntries(data).find(m=>m.id===id);
  if(!meal){root.innerHTML='<p role="alert">找不到此套餐。</p>';return;}
  root.innerHTML=renderMealDetail(meal,data,{profile,e});
  root.querySelector('#meal-edit')?.addEventListener('click',()=>showEditor(meal,true));
  root.querySelector('#meal-delete')?.addEventListener('click',()=>{
   const dialog=root.querySelector('#meal-delete-dialog'),content=root.querySelector('#meal-delete-content');
   confirmMealDeletion(dialog,content,meal,data,e,async()=>{apply(await mutate('set.delete',{id:meal.id}));onDeleted();});
  });
  if(edit&&!meal.id.startsWith('bundle:')){edit=false;showEditor(meal,true);}
 };
 render();
}
