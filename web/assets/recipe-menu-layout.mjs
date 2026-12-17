import {renderLayout,renderPlate,renderScopeEditor,renderActiveRunLink} from './locales/recipe-menu-zh-TW.mjs';
import {categoriesFor,filterRecipes,mealEntries,recipeEntries} from './recipe-discovery.mjs';
import {agentMeal,plateEnabled,hostOnly,hostMeal} from './recipe-launch.mjs';

export function hostSelection(data,selected,kind,id,checked) {
  const enabled=new Set(data.hosts.filter(h=>h.enabled!==false).map(h=>h.host_id));
  const names=kind==='all'?[...enabled]:kind==='group'?(data.groups||[]).find(g=>g.id===id)?.host_ids.filter(h=>enabled.has(h))||[]:[id];
  const known=new Set(data.hosts.map(h=>h.host_id));
  const next=new Set(selected);
  for(const name of names)if(known.has(name))checked?next.add(name):next.delete(name);
  return next;
}
export function selectionMark(names,selected) {
  const count=names.filter(name=>selected.has(name)).length;
  return {checked:names.length>0&&count===names.length,indeterminate:count>0&&count<names.length};
}
export function applyUserSet(data,saved) {
 const knownRecipes=new Set(data.items.filter(i=>!hostOnly(i)&&i.runnable&&i.launch?.mode!=='agent').map(i=>i.reference)),knownHosts=new Set(data.hosts.map(h=>h.host_id));
 const excluded=new Set([...(data.sets||[]),...(data.user_sets||[])].filter(m=>hostMeal(m,data)).map(m=>m.id));
 return {recipes:new Set(saved.recipes.filter(ref=>knownRecipes.has(ref))),hosts:new Set((saved.hosts||[]).filter(id=>knownHosts.has(id))),meals:new Set((saved.meals||[]).filter(id=>!excluded.has(id)))};
}
export function readScopeEditors(root,allowed=null) {
 const selections={};
 for(const section of root.querySelectorAll('[data-scope-ref]')){
  if(allowed&&!allowed.includes(section.dataset.scopeRef))continue;
  if(section.querySelector('[data-scope-mode]').value!=='properties')continue;
  const properties=[...section.querySelectorAll('[data-scope-property]:checked')].map(i=>i.value);
  if(!properties.length)throw new Error('請至少選擇一個採集欄位。');
  selections[section.dataset.scopeRef]={properties};
 }return selections;
}
export function bindRecipePicker(root,items) {
 const query=root.querySelector('#recipe-plate-query'),category=root.querySelector('#recipe-plate-category');
 const kind=root.querySelector('#recipe-plate-kind');
 const choices=[...root.querySelectorAll('[data-choice]')];
 const empty=root.querySelector('#recipe-choices-empty');
 const filter=()=>{
  if(category){
   category.disabled=kind?.value==='meal';
   if(category.disabled)category.value='';
  }
  const matches=new Set(filterRecipes(items,{q:query?.value,category:category?.value?[category.value]:[],kind:kind?.value??''}));
  choices.forEach((row,i)=>{row.hidden=!matches.has(items[i]);});
  if(empty)empty.hidden=matches.size>0;
 };
 query?.addEventListener('input',filter);
 category?.addEventListener('change',filter);
 kind?.addEventListener('change',filter);
 filter();
}
export function mountMenuLayout(root,{data,profile,initialRecipe,initialMeal,e,onExecute,storage=typeof sessionStorage==='undefined'?null:sessionStorage}) {
 let selectedRecipes=new Set(),selectedHosts=new Set(),selectedMeals=new Set(),scopes={};
 let activeRun;
 const updateActiveRunLink=()=>{
  const slot=root.querySelector('#menu-active-run');
  if(slot)slot.innerHTML=renderActiveRunLink(profile,activeRun,e);
 };
 const key='opsfeast-menu-draft-v2:'+ (data.preferences?.scope_id||profile||'bundle');
 try {
  const draft=JSON.parse(storage?.getItem(key)||'null');
  if(draft&&Array.isArray(draft.recipes)&&Array.isArray(draft.hosts)){
   const restored=applyUserSet(data,draft);selectedRecipes=restored.recipes;selectedHosts=restored.hosts;selectedMeals=restored.meals;scopes=draft.scopes||{};
  }
 }catch{}
 const recipes=recipeEntries(data).filter(item=>!hostOnly(item));
 const meals=mealEntries(data,recipes).filter(m=>!hostMeal(m,data)).map(meal=>agentMeal(meal,data)?{...meal,launch:{mode:'agent'}}:meal);
 if(initialRecipe==='system/inventory/overview'){
  initialMeal=initialMeal||'bundle:inventory-overview';
  initialRecipe=null;
 }
 if(initialRecipe&&recipes.some(i=>i.reference===initialRecipe&&i.runnable&&plateEnabled(i)&&i.launch?.mode!=='agent'))selectedRecipes.add(initialRecipe);
 if(initialMeal&&meals.some(meal=>meal.id===initialMeal&&plateEnabled(meal)&&meal.launch?.mode!=='agent'))selectedMeals.add(initialMeal);
 const items=[...meals,...recipes.filter(item=>!item.is_meal)]
  .sort((a,b)=>a.reference.localeCompare(b.reference));
 root.innerHTML=renderLayout(data,items,categoriesFor(data.custom_categories||data.preferences?.categories),profile,e);
 bindRecipePicker(root,items);
 updateActiveRunLink();
 const update=()=>{
  root.querySelectorAll('[data-dish]').forEach(input=>{input.checked=selectedRecipes.has(input.dataset.dish);input.closest('.menu-recipe').classList.toggle('is-selected',input.checked);});
  root.querySelectorAll('[data-set]').forEach(input=>{input.checked=selectedMeals.has(input.dataset.set);input.closest('.menu-recipe').classList.toggle('is-selected',input.checked);});
  root.querySelectorAll('[data-host]').forEach(input=>{input.checked=selectedHosts.has(input.dataset.host);});
  const enabled=new Set(data.hosts.filter(h=>h.enabled!==false).map(h=>h.host_id));
  const all=root.querySelector('[data-all-hosts]');if(all)Object.assign(all,selectionMark([...enabled],selectedHosts));
  root.querySelectorAll('[data-group]').forEach(input=>{const group=(data.groups||[]).find(g=>g.id===input.dataset.group);Object.assign(input,selectionMark(group.host_ids.filter(id=>enabled.has(id)),selectedHosts));});
  root.querySelector('#recipe-plate-content').innerHTML=renderPlate({...data,items:recipes},selectedHosts,selectedRecipes,e,scopes,selectedMeals,profile);
  root.querySelectorAll('[data-remove-dish]').forEach(button=>button.addEventListener('click',()=>{selectedRecipes.delete(button.dataset.removeDish);update();}));
  const blockedRecipes=recipes.filter(item=>selectedRecipes.has(item.reference)&&!plateEnabled(item));
  const blockedMeals=meals.filter(item=>selectedMeals.has(item.id)&&!plateEnabled(item));
  const blocked=root.querySelector('#recipe-plate-disabled');
  if(blocked){
   blocked.hidden=!blockedRecipes.length&&!blockedMeals.length;
   blocked.textContent=blocked.hidden?'':`已選項目目前無法執行：${[...blockedRecipes,...blockedMeals].map(item=>item.title).join('、')}。請移出餐盤，或回 Recipes 調整啟用設定。`;
   const preview=root.querySelector('#recipe-preview');
   if(preview)preview.disabled=!blocked.hidden;
  }
  const hasMeal=selectedMeals.size>0||selectedRecipes.has('system/inventory/overview');
  const saveButton=root.querySelector('#menu-save-plate'),saveHint=root.querySelector('#recipe-plate-save-hint');
  if(saveButton)saveButton.disabled=hasMeal;
  if(saveHint)saveHint.hidden=!hasMeal;
  const disabledRecipes=new Set(recipes.filter(item=>!plateEnabled(item)).map(item=>item.reference));
  root.querySelectorAll('[data-dish]').forEach(input=>{
   if(disabledRecipes.has(input.dataset.dish))input.disabled=!input.checked;
  });
  root.querySelectorAll('[data-remove-meal]').forEach(button=>button.addEventListener('click',()=>{selectedMeals.delete(button.dataset.removeMeal);update();}));
  root.querySelectorAll('[data-scope]').forEach(button=>button.addEventListener('click',()=>{
   const item=data.items.find(i=>i.reference===button.dataset.scope),dialog=root.querySelector('#menu-editor-dialog'),content=root.querySelector('#menu-editor-content');
   content.innerHTML=`<form id="menu-scope-form"><h2>${e(item.title)} · 採集欄位</h2>${renderScopeEditor(item,scopes[item.reference],e)}<p role="alert" id="menu-editor-error"></p><button class="button" type="submit">套用欄位選擇</button><button class="button" type="button" data-editor-cancel>取消</button></form>`;
   content.querySelector('[data-editor-cancel]').addEventListener('click',()=>dialog.close());
   content.querySelector('form').addEventListener('submit',event=>{event.preventDefault();try{const selection=readScopeEditors(content);delete scopes[item.reference];Object.assign(scopes,selection);dialog.close();update();}catch(error){content.querySelector('#menu-editor-error').textContent=error.message;}});dialog.showModal();
  }));
  try{storage?.setItem(key,JSON.stringify({recipes:[...selectedRecipes],hosts:[...selectedHosts],meals:[...selectedMeals],scopes}));}catch{}
 };
 root.querySelectorAll('[data-dish]').forEach(input=>input.addEventListener('change',()=>{input.checked?selectedRecipes.add(input.dataset.dish):selectedRecipes.delete(input.dataset.dish);update();}));
 root.querySelectorAll('[data-set]').forEach(input=>input.addEventListener('change',()=>{input.checked?selectedMeals.add(input.dataset.set):selectedMeals.delete(input.dataset.set);update();}));
 root.querySelectorAll('[data-host], [data-group], [data-all-hosts]').forEach(input=>input.addEventListener('change',()=>{selectedHosts=hostSelection(data,selectedHosts,input.hasAttribute('data-all-hosts')?'all':input.hasAttribute('data-group')?'group':'host',input.dataset.group||input.dataset.host,input.checked);update();}));
 root.querySelector('#menu-reset-plate')?.addEventListener('click',()=>{
  selectedRecipes.clear();selectedHosts.clear();selectedMeals.clear();scopes={};update();
 });
 root.querySelector('#recipe-preview')?.addEventListener('click',()=>onExecute?.({meals:[...selectedMeals],hosts:[...selectedHosts],recipes:[...selectedRecipes].map(reference=>({reference,vars:{},inputs:[],...(scopes[reference]?{inventory_selection:scopes[reference]}:{})}))}));
 root.querySelector('#menu-save-plate')?.addEventListener('click',()=>{if(selectedMeals.size||selectedRecipes.has('system/inventory/overview'))return;storage?.setItem('opsfeast-meal-prefill:'+data.preferences.scope_id,JSON.stringify({title:'',description:'',recipes:[...selectedRecipes],meals:[],selections:scopes}));location.href='/recipes?'+new URLSearchParams({profile,meal:'new'});});
 update();
 return run=>{activeRun=run;updateActiveRunLink();};
}
