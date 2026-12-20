import {hostOnly,hostLinks} from './recipe-launch.mjs';
import {mountRecipeDetail} from './recipe-detail.mjs';
import {categoriesFor,entryKind,filterRecipes,mealEntries,recipeDomains,recipeEntries} from './recipe-discovery.mjs';
import {recipeTags,renderCategoryEditor,renderCategoryGuide} from './locales/recipe-menu-zh-TW.mjs';
import {workspaceUrl} from './workspace-url.mjs';
import {applyMealPreferences,mountMealDetail} from './recipe-meals.mjs';

const tagFacets=['action','topic'];
const checkboxFacets=['asset','category',...tagFacets];
const selectFacets=['source','kind'];

function renderEntryActions(item,e,profile,id) {
 const enabled=item.plate_enabled!==false;
 const recipe=entryKind(item)==='recipe';
 const meal=item.entry_kind==='meal';
 return `<div class="recipe-catalog-row-actions">
 <button type="button" class="button recipe-catalog-row-menu" popovertarget="${e(id)}" aria-label="管理 ${e(item.title)}">管理</button>
 <div id="${e(id)}" popover class="recipe-catalog-row-popover recipe-catalog-manage-actions">
 ${hostOnly(item)&&item.launch?.mode==='agent'?'':`<button type="button" data-entry-action="enabled">${enabled?'停用':'啟用'}</button>`}
 ${recipe?'<button type="button" data-entry-action="categories">修改分類</button>':''}
 ${meal?`<a href="${e(workspaceUrl('/recipes',profile,{meal:'new',copy:item.reference}))}">複製</a>`:''}
 ${meal&&item.source==='profile'?`<a href="${e(workspaceUrl('/recipes',profile,{meal:item.reference,edit:'1'}))}">修改</a>`:''}
 </div></div>`;
}

export function renderRecipeTable(items,{e,profile},heading) {
 if(!items.length)return '<p class="field-hint">此分類目前沒有項目。</p>';
 return `<div class="table-scroll"><table class="roadmap-table catalog-records" role="table" aria-labelledby="${e(heading)}"><thead><tr><th scope="col">名稱</th><th scope="col">類型</th><th scope="col">來源</th><th scope="col">用途</th><th scope="col">${profile?'狀態與操作':'狀態'}</th></tr></thead><tbody>${items.map((item,index)=>`
 <tr data-entry-kind="${item.entry_kind==='meal'?'meal':'recipe'}" data-entry-ref="${e(item.reference)}"><td><a href="${e(workspaceUrl('/recipes',profile,{[item.entry_kind==='meal'?'meal':'recipe']:item.reference}))}">${e(item.title)}</a><br><small class="field-hint">${e(item.reference)}</small></td>
 <td>${entryKind(item)==='meal'?'套餐':'Recipe'}</td><td>${e(item.source==='repository'?'Bundle':item.source==='profile'?'Profile 自訂':item.source)}</td><td>${e(item.purpose||'')}</td>
 <td>${profile?renderEntryActions(item,e,profile,`${heading}-actions-${index}`):item.runnable?'可執行':'不可執行'}${profile&&!item.runnable?'<small>未通過執行檢查</small>':''}${item.has_disabled_member?'<small>含餐盤已停用項目</small>':''}</td></tr>`).join('')}</tbody></table></div>`;
}

export function renderRestricted(items,{profile,hosts,e}) {
 return `<h2>主機限定 Recipe</h2><p class="field-hint">選擇主機前往該主機的 Recipes 頁籤。這些操作不會列入執行餐盤。</p>
 <div class="table-scroll"><table class="roadmap-table catalog-records" role="table"><thead><tr><th>名稱</th><th>限定主機</th><th>執行方式</th><th>管理</th></tr></thead>
 <tbody>${items.map((item,index)=>`<tr data-entry-kind="recipe" data-entry-ref="${e(item.reference)}">
 <td><a href="${e(workspaceUrl('/recipes',profile,{recipe:item.reference}))}">${e(item.title)}</a><br><small>${e(item.reference)}</small></td>
 <td><span class="catalog-field" aria-hidden="true">限定主機</span>${hostLinks(item.targets.hosts,profile,e,hosts)}</td>
 <td><span class="catalog-field" aria-hidden="true">執行方式</span>${!item.runnable?'尚不可執行':item.launch?.mode==='agent'?'Agent':item.plate_enabled===false?'網頁執行已停用':'直接執行'}</td>
 <td>${profile?renderEntryActions(item,e,profile,'host-only-'+index):''}</td></tr>`).join('')}</tbody></table></div>`;
}

export async function mountRecipeCatalog(root,{e,profiles=null,search='',fetchImpl=fetch}) {
 const api=async(path,body)=>{
  const response=await fetchImpl(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await response.json();
  if(!response.ok)throw new Error(response.status===401?'請先登入管理帳號。':data.detail==='menu preferences changed; reload'?'設定已被更新，請重新讀取清單後再試。':data.detail||'無法讀取 Recipes。');
  return data;
 };
 root.innerHTML='<p role="status">正在讀取 Recipes…</p>';
 try {
  if(!profiles)profiles=await api('/api/v1/profiles');
  const profile=profiles.default_profile,query=new URLSearchParams(search);
  if(query.get('recipe'))return mountRecipeDetail(root,{profile,reference:query.get('recipe'),e,api});
  const data=await api('/api/v1/recipe-menu'+(profile?'?'+new URLSearchParams({profile}):''));
  if(query.get('meal'))return mountMealDetail(root,{data,id:query.get('meal'),edit:query.get('edit')==='1',copy:query.get('copy'),profile,e,api});
  let preferences=data.preferences;
  root.innerHTML=`<div class="page-heading recipe-catalog-heading">
  <h1>Recipes</h1>
  <button type="button" class="button" id="recipe-catalog-refresh">重新讀取清單</button></div>
  ${data.status!=='success'?'<p role="status">部分來源無法讀取；以下保留可用項目與檢查結果。</p>':''}
  <section class="panel recipe-catalog-controls" aria-label="搜尋與篩選">
  <div class="recipe-catalog-search"><div class="recipe-catalog-toolbar">
  <button type="button" class="button" id="recipe-catalog-filter-toggle" aria-controls="recipe-catalog-filters" aria-expanded="false">分類與標籤<span id="recipe-catalog-filter-count"></span></button>
  <label class="catalog-query">搜尋 Recipes<input type="search" id="recipe-catalog-query" value="${e(query.get('q')||'')}" placeholder="搜尋名稱、用途或路徑"></label>
  </div>
  <div class="recipe-catalog-filters" id="recipe-catalog-filters" role="group" aria-label="篩選條件" hidden>
  <fieldset><legend>資產類別</legend><div id="recipe-catalog-asset" class="recipe-tag-options">
  ${Object.entries(recipeTags.asset).map(([id,label])=>`<label><input type="checkbox" value="${e(id)}"> ${e(label)}</label>`).join('')}
  <button type="button" class="recipe-catalog-clear-asset" id="recipe-catalog-clear-asset" aria-label="顯示全部資產類別" disabled>全部</button></div></fieldset>
  <fieldset><legend>Recipe 分類</legend><div id="recipe-catalog-category" class="recipe-tag-options"></div></fieldset>
  <fieldset><legend>動作標籤</legend><div id="recipe-catalog-action" class="recipe-tag-options"></div></fieldset>
  <fieldset><legend>主題標籤</legend><div id="recipe-catalog-topic" class="recipe-tag-options"></div></fieldset>
  <div class="recipe-catalog-selects">
  <label>來源<select id="recipe-catalog-source"><option value="">全部來源</option>${(data.sources||[]).map(s=>`<option value="${e(s.name)}">${e(s.name==='repository'?'Bundle':s.name==='profile'?'Profile 自訂':s.name)}${s.status!=='available'?' · '+e(s.status):''}</option>`).join('')}</select></label>
  <label>類型<select id="recipe-catalog-kind"><option value="">Recipes 與套餐</option><option value="recipe">Recipe</option><option value="meal">套餐</option></select></label>
  </div></div></div></section>
  <div class="recipe-catalog-results">
  <p role="status" id="recipe-catalog-count"></p>
  ${profile?'<p class="field-hint">啟用開關適用於此 Profile 的網頁餐盤。執行仍需通過 Recipe 檢查並確認本次選擇。</p>':''}
  <p role="status" id="recipe-catalog-save-status"></p>
  </div>
  <section class="panel" id="restricted-recipes" hidden></section>
  <section class="panel" id="recipe-meals-section" aria-labelledby="recipe-meals-heading" hidden><div class="panel-heading recipe-catalog-section-heading"><h2 id="recipe-meals-heading">套餐</h2>${profile?`<a class="button" id="recipe-meal-create" href="${e(workspaceUrl('/recipes',profile,{meal:'new'}))}" target="_blank" rel="noopener">建立套餐</a>`:''}</div><div id="recipe-meals-list"></div></section>
  <section id="recipe-catalog-section" aria-labelledby="recipe-list-heading"><div class="panel-heading recipe-catalog-section-heading"><h2 id="recipe-list-heading">Recipe</h2>${profile?'<button type="button" class="button" id="recipe-catalog-categories">管理自訂分類</button>':''}</div><div id="recipe-category-guide"></div></section>
  <dialog id="catalog-editor"><div id="catalog-editor-content"></div></dialog>`;
  for(const key of selectFacets)root.querySelector('#recipe-catalog-'+key).value=query.get(key)||'';
  const checkedValues=facet=>[...root.querySelectorAll(`#recipe-catalog-${facet} input:checked`)].map(input=>input.value);
  const checkboxOptions=(options,selected)=>options.map(([id,label])=>
   `<label><input type="checkbox" value="${e(id)}" ${selected.includes(id)?'checked':''}> ${e(label)}</label>`).join('');
  const categoryChoices=(selected=checkedValues('category'))=>{
   const categories=categoriesFor(preferences?.categories);
   root.querySelector('#recipe-catalog-category').innerHTML=checkboxOptions(categories.map(({id,title})=>[id,title]),selected);
  };
  categoryChoices(query.getAll('category'));
  let items=[];
  const guide=root.querySelector('#recipe-category-guide');
  const restricted=root.querySelector('#restricted-recipes');
  const mealsSection=root.querySelector('#recipe-meals-section');
  const mealsList=root.querySelector('#recipe-meals-list');
  root.querySelector('#recipe-meal-create')?.addEventListener('click',event=>{
   if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
   const editor=window.open('','_blank','popup,width=1080,height=850');
   if(!editor)return;
   event.preventDefault();
   editor.opener=null;
   editor.location.replace(event.currentTarget.href);
  });
  const closed=new Set();
  const loadResults=()=>{
   const recipes=recipeEntries(data);
   items=[...recipes.filter(item=>item.reference!=='system/inventory/overview'),...mealEntries(data,recipes)];
   for(const facet of tagFacets){
    const selected=checkedValues(facet);
    const available=new Set([...selected,...items.flatMap(item=>item.tags?.[facet]||[])]);
    const options=Object.entries(recipeTags[facet]).filter(([id])=>available.has(id));
    root.querySelector('#recipe-catalog-'+facet).innerHTML=checkboxOptions(options,selected)||
     '<p class="field-hint">目前沒有可用的標籤。</p>';
   }
  };
  const render=()=>{
   const filters={q:root.querySelector('#recipe-catalog-query').value};
   let filterCount=0;
   for(const key of selectFacets){
    filters[key]=root.querySelector('#recipe-catalog-'+key).value;
    if(filters[key])filterCount++;
   }
   for(const facet of checkboxFacets){
    filters[facet]=checkedValues(facet);
    filterCount+=filters[facet].length;
   }
   root.querySelector('#recipe-catalog-clear-asset').disabled=!filters.asset.length;
   root.querySelector('#recipe-catalog-filter-count').textContent=filterCount?`（${filterCount}）`:'';
   const matches=filterRecipes(items,filters);
   const active=filterCount>0||filters.q.trim();
   const specific=matches.filter(hostOnly);
   restricted.hidden=!specific.length;
   restricted.innerHTML=specific.length?renderRestricted(specific,{profile,e,hosts:data.hosts}):'';
   const meals=matches.filter(item=>entryKind(item)==='meal');
   mealsSection.hidden=filters.kind==='recipe'||(!meals.length&&filters.kind!=='meal'&&!!active);
   mealsList.innerHTML=renderRecipeTable(meals,{e,profile},'recipe-meals-heading');
   root.querySelector('#recipe-catalog-section').hidden=filters.kind==='meal';
   const grouped=new Map();
   for(const item of matches.filter(i=>!hostOnly(i)))for(const id of recipeDomains(item)){
    if(!grouped.has(id))grouped.set(id,[]);
    grouped.get(id).push(item);
   }
   for(const section of guide.querySelectorAll('details[data-domain]')){
    if(section.open)closed.delete(section.dataset.domain);
    else closed.add(section.dataset.domain);
   }
   const categories=categoriesFor(preferences?.categories).filter(({id})=>
    !active||grouped.has(id)&&(!filters.category.length||filters.category.includes(id)));
   guide.innerHTML=categories.length?renderCategoryGuide(categories,data.blueprint,e,
    (id,heading)=>renderRecipeTable(grouped.get(id)||[],{e,profile},heading),closed)
    :'<p class="field-hint">沒有符合條件的項目。</p>';
   root.querySelector('#recipe-catalog-count').textContent=`顯示 ${matches.length} ／ 共 ${items.length} 個項目`;
  };
  const filterToggle=root.querySelector('#recipe-catalog-filter-toggle');
  const filterPanel=root.querySelector('#recipe-catalog-filters');
  const setFilterOpen=open=>{
   filterPanel.hidden=!open;
   filterToggle.setAttribute('aria-expanded',String(open));
  };
  filterToggle.addEventListener('click',()=>setFilterOpen(filterPanel.hidden));
  root.addEventListener('click',event=>{
   if(!filterPanel.hidden&&!filterPanel.contains(event.target)&&!filterToggle.contains(event.target))setFilterOpen(false);
  });
  root.addEventListener('keydown',event=>{
   if(event.key==='Escape'&&!filterPanel.hidden){
    setFilterOpen(false);
    filterToggle.focus();
   }
  });
  root.querySelector('#recipe-catalog-clear-asset').addEventListener('click',()=>{
   for(const input of root.querySelectorAll('#recipe-catalog-asset input:checked'))input.checked=false;
   render();
  });
  for(const facet of checkboxFacets)root.querySelector('#recipe-catalog-'+facet).addEventListener('change',render);
  for(const key of ['query',...selectFacets])root.querySelector('#recipe-catalog-'+key).addEventListener(key==='query'?'input':'change',render);
  const dialog=root.querySelector('#catalog-editor'),content=root.querySelector('#catalog-editor-content');
  root.addEventListener('toggle',event=>{
   const menu=event.target;
   if(event.newState!=='open'||!menu.matches('.recipe-catalog-row-popover'))return;
   const anchor=menu.previousElementSibling.getBoundingClientRect();
   const left=Math.max(8,Math.min(anchor.right-menu.offsetWidth,window.innerWidth-menu.offsetWidth-8));
   const below=anchor.bottom+6;
   const top=below+menu.offsetHeight<=window.innerHeight-8?below:Math.max(8,anchor.top-menu.offsetHeight-6);
   menu.style.left=`${left}px`;menu.style.top=`${top}px`;
  },true);
  let saving=false;
  dialog.addEventListener('cancel',event=>{if(saving)event.preventDefault();});
  const savePreferences=async(action,changes)=>{
   if(saving)throw new Error('正在儲存其他變更，請稍後再試。');
   saving=true;
   try {
    preferences=await api('/api/v1/recipe-menu/preferences',{profile,expected_revision:preferences.revision,action,changes});
    applyMealPreferences(data,preferences);
    categoryChoices();
    loadResults();
    render();
   } finally {saving=false;}
  };
  const editEntry=event=>{
   const button=event.target.closest('button[data-entry-action]');
   if(!button||saving)return;
   const {entryKind:kind,entryRef:reference}=button.closest('tr').dataset;
   const item=items.find(item=>item.reference===reference&&(item.entry_kind||'recipe')===kind);
   if(!item)return;
   button.closest('.recipe-catalog-row-popover')?.hidePopover?.();
   const status=root.querySelector('#recipe-catalog-save-status');
   status.textContent='';
   if(button.dataset.entryAction==='enabled'){
    const enabled=item.plate_enabled===false;
    const action=enabled?'啟用':'停用';
    content.innerHTML=`<form><h2>確認${action}</h2><p>確定要在此 Profile 的${hostOnly(item)?'主機頁面':'網頁餐盤'}${action}「${e(item.title)}」嗎？</p>
    <p role="alert" id="menu-editor-error"></p><div class="recipe-actions"><button type="button" class="button" data-editor-cancel autofocus>取消</button><button type="submit" class="button primary">確認${action}</button></div></form>`;
    const form=content.querySelector('form');
    const cancel=form.querySelector('[data-editor-cancel]');
    const confirm=form.querySelector('[type="submit"]');
    cancel.addEventListener('click',()=>dialog.close());
    form.addEventListener('submit',async event=>{
     event.preventDefault();
     if(saving)return;
     cancel.disabled=confirm.disabled=true;
     try{
      await savePreferences(kind+'.enabled',{reference,enabled});
      dialog.close();
      status.textContent=`${item.title} 已${action}。`;
     }catch(error){form.querySelector('#menu-editor-error').textContent='儲存失敗：'+error.message;}
     finally{cancel.disabled=confirm.disabled=false;}
    });
    dialog.showModal();
    return;
   }
   if(entryKind(item)==='meal')return;
   const assigned=recipeDomains(item);
   const options=categoriesFor(preferences.categories).filter(category=>category.id!=='custom');
   content.innerHTML=`<form><h2>修改分類</h2><p>${e(item.title)}</p><fieldset><legend>所屬分類</legend><div class="menu-editor-checks">${options.map(({id,title})=>
    `<label><input type="checkbox" name="categories" value="${e(id)}" ${assigned.includes(id)?'checked':''}> ${e(title)}</label>`).join('')}</div></fieldset>
    <p class="field-hint">取消全部勾選再儲存，會放入「其他／未分類」。恢復自動分類會撤銷手動設定，依 Recipe 的能力、來源分類與路徑判定。</p>
    <p role="alert" id="menu-editor-error"></p><div class="recipe-actions"><button type="submit">儲存分類</button><button type="submit" value="reset">恢復自動分類</button><button type="button" data-editor-cancel>取消</button></div></form>`;
   const form=content.querySelector('form');
   const cancel=form.querySelector('[data-editor-cancel]');
   cancel.addEventListener('click',()=>dialog.close());
   form.addEventListener('submit',async event=>{
    event.preventDefault();
    if(saving)return;
    const categories=event.submitter?.value==='reset'?null:new FormData(form).getAll('categories');
    const buttons=[...form.querySelectorAll('button')];
    buttons.forEach(button=>{button.disabled=true;});
    try{await savePreferences(kind+'.categories',{reference,categories});dialog.close();status.textContent=`${item.title} 的分類已更新。`;}
    catch(error){form.querySelector('#menu-editor-error').textContent=error.message;}
    finally{buttons.forEach(button=>{button.disabled=false;});}
   });
   dialog.showModal();
  };
  restricted.addEventListener('click',editEntry);
  guide.addEventListener('click',editEntry);
  mealsList.addEventListener('click',editEntry);
  root.querySelector('#recipe-catalog-refresh').addEventListener('click',async event=>{
   if(saving)return;
   event.target.disabled=true;
   try{const fresh=await api('/api/v1/recipe-menu'+(profile?'?'+new URLSearchParams({profile}):''));Object.assign(data,fresh);preferences=data.preferences;categoryChoices();loadResults();render();}
   catch(error){root.querySelector('#recipe-catalog-count').textContent='讀取失敗：'+error.message+'；保留先前清單。';}
   finally{event.target.disabled=false;}
  });
  root.querySelector('#recipe-catalog-categories')?.addEventListener('click',()=>{
   content.innerHTML=renderCategoryEditor(preferences?.categories||[],e);
   content.querySelector('[data-editor-cancel]').addEventListener('click',()=>dialog.close());
   const form=content.querySelector('#menu-category-form');
   form.elements.namedItem('category_id').addEventListener('change',()=>{const current=preferences.categories.find(c=>c.id===form.elements.namedItem('category_id').value);form.elements.namedItem('title').value=current?.title||'';form.elements.namedItem('description').value=current?.description||'';});
   form.addEventListener('submit',async event=>{
    event.preventDefault();const button=event.submitter;button.disabled=true;
    try{const {category_id:id,title,description}=Object.fromEntries(new FormData(form));await savePreferences(id?'category.update':'category.create',id?{id,title,description}:{title,description});dialog.close();}
    catch(error){content.querySelector('#menu-editor-error').textContent=error.message;button.disabled=false;}
   });dialog.showModal();
  });
  loadResults();
  render();
 }catch(error){root.innerHTML=`<p role="alert">${e(error.message)}</p>`;}
}
