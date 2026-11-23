import {mountRecipeDetail} from './recipe-detail.mjs';
import {recipeDomains} from './recipe-menu-layout.mjs';
import {domains,recipeTags,renderCategoryEditor} from './locales/recipe-menu-zh-TW.mjs';
import {workspaceUrl} from './workspace-url.mjs';
import {mealEntries,mountMealDetail} from './recipe-meals.mjs';

const entryKind=item=>item.entry_kind||(item.is_meal?'meal':'recipe');
const tagFacets=['action','topic'];
const checkboxFacets=['asset','category',...tagFacets];
const selectFacets=['source','kind'];

export function filterRecipes(items,{q='',source='',category=[],kind='',asset=[],action=[],topic=[]}={}) {
 const needle=q.trim().toLocaleLowerCase();
 return items.filter(item=>(!source||item.source===source)&&(!kind||entryKind(item)===kind)&&
  (!category.length||recipeDomains(item).some(id=>category.includes(id)))&&
  (!asset.length||asset.some(id=>item.tags?.asset?.includes(id)))&&
  (!action.length||action.some(id=>item.tags?.action?.includes(id)))&&
  (!topic.length||topic.some(id=>item.tags?.topic?.includes(id)))&&
  (!needle||[item.title,item.reference,item.purpose,item.version].some(value=>String(value||'').toLocaleLowerCase().includes(needle))));
}

function renderRecipeTable(items,{e,profile},heading,emptyMessage) {
 if(!items.length)return `<p class="field-hint">${e(emptyMessage)}</p>`;
 return `<div class="table-scroll"><table class="roadmap-table" aria-labelledby="${heading}"><thead><tr><th scope="col">名稱</th><th scope="col">類型</th><th scope="col">來源</th><th scope="col">用途</th></tr></thead><tbody>${items.map(item=>`
 <tr><td><a href="${e(workspaceUrl('/recipes',profile,{[item.entry_kind==='meal'?'meal':'recipe']:item.reference}))}">${e(item.title)}</a><br><small class="field-hint">${e(item.reference)}</small></td>
 <td>${entryKind(item)==='meal'?'套餐':'Recipe'}</td><td>${e(item.source==='repository'?'Bundle':item.source==='profile'?'Profile 自訂':item.source)}</td><td>${e(item.purpose||'')}</td></tr>`).join('')}</tbody></table></div>`;
}

export function renderRecipeGroup(items,{e,profile,runnable}) {
 const heading=runnable?'recipe-catalog-runnable':'recipe-catalog-unavailable';
 const title=runnable?'可執行':'不可執行';
 const emptyMessage=runnable?'沒有符合條件的可執行項目。':'目前沒有不可執行的項目。';
 return `<h2 id="${heading}">${title} <small>${items.length}</small></h2>
 ${renderRecipeTable(items,{e,profile},heading,emptyMessage)}`;
}

export async function mountRecipeCatalog(root,{e,profiles=null,search='',fetchImpl=fetch}) {
 const api=async(path,body)=>{
  const response=await fetchImpl(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await response.json();
  if(!response.ok)throw new Error(response.status===401?'請先登入管理帳號。':data.detail||'無法讀取 Recipes。');
  return data;
 };
 root.innerHTML='<p role="status">正在讀取 Recipes…</p>';
 try {
  if(!profiles)profiles=await api('/api/v1/profiles');
  const profile=profiles.default_profile,query=new URLSearchParams(search);
  if(query.get('recipe'))return mountRecipeDetail(root,{profile,reference:query.get('recipe'),e,api});
  const data=await api('/api/v1/recipe-menu'+(profile?'?'+new URLSearchParams({profile}):''));
  if(query.get('meal'))return mountMealDetail(root,{data,id:query.get('meal'),profile,e,api});
  let preferences=data.preferences;
  root.innerHTML=`<div class="page-heading recipe-catalog-heading">
  <h1>Recipes</h1>
  <details class="recipe-catalog-manage"><summary class="button">清單管理</summary>
  <div class="recipe-catalog-manage-actions">
  <button type="button" id="recipe-catalog-refresh">重新讀取清單</button>${profile?`<a href="${e(workspaceUrl('/recipes',profile,{meal:'new'}))}">建立套餐</a><button type="button" id="recipe-catalog-categories">管理自訂分類</button>`:''}
  </div></details></div>
  ${data.status!=='success'?'<p role="status">部分來源無法讀取；以下保留可用項目與檢查結果。</p>':''}
  <section class="panel recipe-catalog-controls" aria-label="搜尋與篩選">
  <div class="recipe-catalog-search"><div class="recipe-catalog-toolbar">
  <button type="button" class="button" id="recipe-catalog-filter-toggle" aria-controls="recipe-catalog-filters" aria-expanded="false">分類與標籤<span id="recipe-catalog-filter-count"></span></button>
  <input aria-label="搜尋 Recipes" type="search" id="recipe-catalog-query" value="${e(query.get('q')||'')}" placeholder="搜尋名稱、用途或路徑">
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
  <details><summary>狀態說明</summary><p class="field-hint">可執行／不可執行是靜態檢查結果。啟用設定、主機條件與執行授權請在餐盤檢閱。</p></details>
  </div>
  <div id="recipe-catalog-items">
  <section id="recipe-catalog-runnable-group" class="recipe-catalog-group"></section>
  <section id="recipe-catalog-unavailable-group" class="recipe-catalog-group"></section>
  </div><dialog id="catalog-editor"><div id="catalog-editor-content"></div></dialog>`;
  for(const key of selectFacets)root.querySelector('#recipe-catalog-'+key).value=query.get(key)||'';
  const checkedValues=facet=>[...root.querySelectorAll(`#recipe-catalog-${facet} input:checked`)].map(input=>input.value);
  const checkboxOptions=(options,selected)=>options.map(([id,label])=>
   `<label><input type="checkbox" value="${e(id)}" ${selected.includes(id)?'checked':''}> ${e(label)}</label>`).join('');
  const categoryChoices=(selected=checkedValues('category'))=>{
   const options=[...Object.entries(domains),...(preferences?.categories||[]).map(({id,title})=>[id,title])];
   root.querySelector('#recipe-catalog-category').innerHTML=checkboxOptions(options,selected);
  };
  categoryChoices(query.getAll('category'));
  let runnableItems=[];
  const loadResults=()=>{
   const items=[...data.items,...mealEntries(data)];
   runnableItems=items.filter(item=>item.runnable);
   const unavailableItems=items.filter(item=>!item.runnable);
   root.querySelector('#recipe-catalog-unavailable-group').innerHTML=renderRecipeGroup(unavailableItems,{e,profile,runnable:false});
   for(const facet of tagFacets){
    const selected=checkedValues(facet);
    const available=new Set([...selected,...runnableItems.flatMap(item=>item.tags?.[facet]||[])]);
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
   const matches=filterRecipes(runnableItems,filters);
   root.querySelector('#recipe-catalog-runnable-group').innerHTML=renderRecipeGroup(matches,{e,profile,runnable:true});
   root.querySelector('#recipe-catalog-count').textContent=`可執行：顯示 ${matches.length} ／ 共 ${runnableItems.length} 個項目`;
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
  root.querySelector('#recipe-catalog-refresh').addEventListener('click',async event=>{
   event.target.disabled=true;
   try{const fresh=await api('/api/v1/recipe-menu'+(profile?'?'+new URLSearchParams({profile}):''));Object.assign(data,fresh);preferences=data.preferences;categoryChoices();loadResults();render();}
   catch(error){root.querySelector('#recipe-catalog-count').textContent='讀取失敗：'+error.message+'；保留先前清單。';}
   finally{event.target.disabled=false;}
  });
  root.querySelector('#recipe-catalog-categories')?.addEventListener('click',()=>{
   const dialog=root.querySelector('#catalog-editor'),content=root.querySelector('#catalog-editor-content');
   content.innerHTML=renderCategoryEditor(preferences?.categories||[],e);
   content.querySelector('[data-editor-cancel]').addEventListener('click',()=>dialog.close());
   const form=content.querySelector('#menu-category-form');
   form.elements.namedItem('id').addEventListener('change',()=>{const current=preferences.categories.find(c=>c.id===form.elements.namedItem('id').value);form.elements.namedItem('title').value=current?.title||'';form.elements.namedItem('description').value=current?.description||'';});
   form.addEventListener('submit',async event=>{
    event.preventDefault();const button=event.submitter;button.disabled=true;
    try{const values=Object.fromEntries(new FormData(form));preferences=await api('/api/v1/recipe-menu/preferences',{profile,expected_revision:preferences.revision,action:values.id?'category.update':'category.create',changes:values.id?values:{title:values.title,description:values.description}});categoryChoices();render();dialog.close();}
    catch(error){content.querySelector('#menu-editor-error').textContent=error.message;button.disabled=false;}
   });dialog.showModal();
  });
  loadResults();
  render();
 }catch(error){root.innerHTML=`<p role="alert">${e(error.message)}</p>`;}
}
