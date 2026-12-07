import test from 'node:test';
import assert from 'node:assert/strict';
import {renderRecipeTable,mountRecipeCatalog} from '../web/assets/recipe-catalog.mjs';
import {filterRecipes} from '../web/assets/recipe-discovery.mjs';
import {mountMenuLayout} from '../web/assets/recipe-menu-layout.mjs';
import {mountRecipeMenu} from '../web/assets/recipe-menu.mjs';
import {loginDestination} from '../web/assets/login-navigation.mjs';
const e=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const items=[
 {reference:'system/network/check/port',title:'Port check',purpose:'Network reachability',source:'repository',version:'1.0',status:'success',runnable:true},
 {reference:':finance/rate',title:'USD <rate>',purpose:'Monthly quote',source:'profile',status:'success',runnable:false},
 {reference:'team:system/network/check/custom',title:'External',purpose:'Review errors',source:'team',status:'failed',runnable:false,errors:['<unsafe>']}
];
test('catalog filters exact source, category and human search independently',()=>{
 assert.deepEqual(filterRecipes(items,{source:'profile'}).map(i=>i.reference),[':finance/rate']);
 assert.deepEqual(filterRecipes(items,{category:['network','storage'],q:'REACHABILITY'}),[items[0]]);
 assert.deepEqual(filterRecipes(items,{source:'team'}),[items[2]]);
 assert.deepEqual(filterRecipes(items,{source:'profile',category:['network']}),[]);
});
const disk={reference:'system/storage/inventory/disks-raid',title:'Disk and RAID',
 source:'repository',runnable:true,tags:{asset:['hardware','storage'],action:['inventory','check'],topic:['raid','status']}};
const summary={reference:'feast/report/execution-summary',title:'Execution summary',
 source:'repository',runnable:true,tags:{asset:[],action:['report'],topic:['execution-history']}};
const overview={reference:'system/inventory/overview',title:'Overview',is_meal:true,
 source:'repository',runnable:true,tags:{asset:['hardware','storage'],action:['inventory'],topic:[]}};
test('catalog combines Asset with Action and Topic, with OR within each facet',()=>{
 const entries=[disk,summary,overview,...items];
 assert.deepEqual(filterRecipes(entries),entries);
 assert.deepEqual(filterRecipes(entries,{asset:['hardware','asset-management'],action:['report','check'],topic:['raid','logs']}),[disk]);
 assert.deepEqual(filterRecipes(entries,{asset:['storage'],action:['inventory','check']}),[disk,overview]);
 assert.deepEqual(filterRecipes(entries,{asset:['storage'],action:['check'],topic:['logs']}),[]);
 assert.deepEqual(filterRecipes(entries,{asset:['asset-management']}),[]);
 assert.deepEqual(filterRecipes(entries,{action:['report']}),[summary]);
 assert.deepEqual(filterRecipes(entries,{asset:['hardware'],kind:'meal'}),[overview]);
 assert.match(renderRecipeTable([overview],{e,profile:'main'},'overview'),/recipe=system%2Finventory%2Foverview[^"]*"[^]*<td>套餐<\/td>/);
});
test('review list includes drafts and safe exact links with Profile controls',()=>{
 const profile='qa&profile';
 const html=renderRecipeTable(items,{e,profile},'fixture-category');
 assert.doesNotMatch(html,/草稿/);assert.match(html,/<table/);assert.doesNotMatch(html,/加入執行餐盤/);assert.match(html,/popovertarget="fixture-category-actions-0"/);assert.match(html,/data-entry-action="categories"/);assert.match(html,/USD &lt;rate&gt;/);
 assert.match(html,/\/recipes\?recipe=%3Afinance%2Frate&amp;profile=qa%26profile/);
 assert.match(html,/aria-labelledby="fixture-category"[^]*Port check/);
 assert.match(html,/>停用<[^]*USD &lt;rate&gt;[^]*未通過執行檢查/);
 assert.doesNotMatch(html,/已啟用|已停用/);
 assert.doesNotMatch(html,/add=%3Afinance|add=team|data-host|data-dish|recipe-preview|<unsafe>|<rate>/);

 assert.match(renderRecipeTable([],{e,profile:'main'},'overview'),/目前沒有項目/);
});
class Element {
 innerHTML='';textContent='';value='';events={};nodes={};
 querySelector(s){return this.nodes[s]??=new Element();}
 querySelectorAll(){return [];}
 addEventListener(name,handler){this.events[name]=handler;}
}
test('catalog controls switch assets, preserve checked facets and show an empty asset category',async()=>{
 const root=new Element(),checked={asset:[],category:[],action:[],topic:[]};
 root.querySelectorAll=selector=>(checked[selector.match(/-(asset|category|action|topic) /)?.[1]]||[]).map(value=>({value}));
 await mountRecipeCatalog(root,{e,profiles:{default_profile:'main'},fetchImpl:async()=>({
  ok:true,json:async()=>({status:'success',items:[disk,summary,overview],sets:[{id:'bundle:inventory-overview',title:'Overview preset',recipes:[disk.reference]}],preferences:{categories:[]}}),
 })});
 const assets=root.querySelector('#recipe-catalog-asset');
 const results=root.querySelector('#recipe-category-guide');
 assert.equal([...root.innerHTML.matchAll(/type="checkbox"/g)].length,8);
 assert.doesNotMatch(root.innerHTML,/type="radio"|id="recipe-catalog-status"/);
 assert.match(root.innerHTML,/id="recipe-catalog-filter-toggle"[^]*id="recipe-catalog-query"[^]*id="recipe-catalog-asset"/);
 assert.match(root.innerHTML,/id="recipe-catalog-filters"[^>]* hidden/);
 assert.match(root.innerHTML,/分類與標籤/);
 assert.doesNotMatch(root.innerHTML,/清單管理/);
 assert.match(root.innerHTML,/id="recipe-list-heading">Recipe<\/h2>[^]*管理自訂分類/);
 assert.match(root.innerHTML,/id="recipe-meals-heading">套餐<\/h2>[^]*meal=new[^>]*target="_blank" rel="noopener">建立套餐/);
 assert.match(results.innerHTML,/<details[^>]*data-domain="storage" open[^]*Disk and RAID/);
 assert.match(results.innerHTML,/Execution summary/);
 assert.doesNotMatch(results.innerHTML,/Overview/);
 const mealList=root.querySelector('#recipe-meals-list');
 assert.match(mealList.innerHTML,/Overview preset/);
 assert.doesNotMatch(mealList.innerHTML,/system\/inventory\/overview/);
 assert.doesNotMatch(mealList.innerHTML,/修改分類/);
 assert.doesNotMatch(root.innerHTML+results.innerHTML,/recipe-catalog-(runnable|unavailable)|查看此分類的項目/);
 assert.match(root.querySelector('#recipe-catalog-action').innerHTML,/value="check"/);
 checked.category=['storage','network'];
 checked.action=['check'];
 checked.topic=['raid'];
 checked.asset=['storage','asset-management'];
 assets.events.change();
 assert.equal(root.querySelector('#recipe-catalog-filter-count').textContent,'（6）');
 assert.match(results.innerHTML,/Disk and RAID/);
 assert.doesNotMatch(results.innerHTML,/Execution summary|Overview/);
 await root.querySelector('#recipe-catalog-refresh').events.click({target:{}});
 assert.match(root.querySelector('#recipe-catalog-category').innerHTML,/value="storage" checked/);
 assert.match(root.querySelector('#recipe-catalog-topic').innerHTML,/value="raid" checked/);
 assert.match(results.innerHTML,/Disk and RAID/);
 checked.asset=['asset-management'];
 assets.events.change();
 assert.match(results.innerHTML,/沒有符合條件的項目/);
});
test('catalog mounts read-only using saved default Profile and refresh preserves filters',async()=>{
 const root=new Element(),calls=[];let updated=false;
 await mountRecipeCatalog(root,{e,profiles:{default_profile:'main'},search:'?profile=other&q=reachability',fetchImpl:async(path,options)=>{
  calls.push([path,options]);return {ok:true,json:async()=>({status:'success',items:updated?items.slice(0,1):items,sources:[{name:'repository',status:'available'},{name:'profile',status:'available'}],preferences:{categories:[],revision:'fixture'}})};
 }});
 assert.equal(calls[0][0],'/api/v1/recipe-menu?profile=main');
 const runnable=root.querySelector('#recipe-category-guide');
 const search=root.querySelector('#recipe-catalog-query'),source=root.querySelector('#recipe-catalog-source');
 search.value='REACHABILITY';
 search.events.input();
 assert.match(runnable.innerHTML,/Port check/);
 source.value='profile';
 source.events.change();
 assert.match(runnable.innerHTML,/沒有符合條件的項目/);
 search.value='Monthly quote';
 search.events.input();
 assert.match(runnable.innerHTML,/USD &lt;rate&gt;[^]*未通過執行檢查/);
 assert.doesNotMatch(root.innerHTML,/前往執行餐盤|recipe-hosts|recipe-preview/);
 updated=true;await root.querySelector('#recipe-catalog-refresh').events.click({target:{}});
 assert.match(runnable.innerHTML,/沒有符合條件的項目/);
 assert.ok(calls.every(([,options])=>!options.method));
});
test('catalog reports discovery failure instead of an empty list',async()=>{
 const root=new Element();await mountRecipeCatalog(root,{e,profiles:{default_profile:'main'},fetchImpl:async()=>({ok:false,status:401,json:async()=>({})})});
 assert.match(root.innerHTML,/role="alert"/);assert.match(root.innerHTML,/請先登入/);
});
test('row switch saves the exact reference only after confirming enable or disable',async()=>{
 const root=new Element(),calls=[];
 let preferences={revision:'first',categories:[],assignments:{},disabled:{recipe:[],meal:[]}};
 const dialog=root.querySelector('#catalog-editor'),content=root.querySelector('#catalog-editor-content');
 dialog.showModal=()=>{dialog.open=true;};
 dialog.close=()=>{dialog.open=false;};
 await mountRecipeCatalog(root,{e,profiles:{default_profile:'main'},fetchImpl:async(path,options)=>{
  if(!options.method)return {ok:true,json:async()=>({status:'success',items:[disk],preferences})};
  assert.equal(path,'/api/v1/recipe-menu/preferences');
  const payload=JSON.parse(options.body);
  calls.push(payload);
  preferences={...preferences,revision:String(calls.length),disabled:{recipe:payload.changes.enabled?[]:[disk.reference],meal:[]}};
  return {ok:true,json:async()=>preferences};
 }});
 const guide=root.querySelector('#recipe-category-guide');
 const button={dataset:{entryAction:'enabled'},closest:()=>({dataset:{entryKind:'recipe',entryRef:disk.reference}})};
 const open=()=>guide.events.click({target:{closest:()=>button}});
 const form=content.querySelector('form');
 for(const [index,enabled] of [false,true].entries()){
  const action=enabled?'啟用':'停用',revision=preferences.revision;
  open();
  assert.equal(dialog.open,true);
  assert.match(content.innerHTML,new RegExp(`確認${action}[^]*Disk and RAID`));
  assert.equal(calls.length,index);
  form.querySelector('[data-editor-cancel]').events.click();
  assert.equal(dialog.open,false);
  assert.equal(calls.length,index);
  open();
  await form.events.submit({preventDefault(){}});
  assert.equal(dialog.open,false);
  assert.deepEqual(calls.at(-1),{profile:'main',expected_revision:revision,action:'recipe.enabled',changes:{reference:disk.reference,enabled}});
  assert.match(guide.innerHTML,new RegExp(`data-entry-action="enabled">${enabled?"停用":"啟用"}<`));
  assert.equal(root.querySelector('#recipe-catalog-save-status').textContent,`Disk and RAID 已${action}。`);
 }
});
test('add link merges with restored plate and ignores draft references',()=>{
 let stored=JSON.stringify({recipes:[items[0].reference],hosts:['synthetic-host'],meals:[]});
 const data={items:[...items,{reference:':other',title:'Other',runnable:true}],hosts:[{host_id:'synthetic-host'}],groups:[],sets:[],blueprint:{},preferences:{scope_id:'fixture'}};
 const storage={getItem:()=>stored,setItem:(_,value)=>{stored=value;}};
 mountMenuLayout(new Element(),{data,profile:'main',profiles:{},initialRecipe:':other',e,storage});
 assert.deepEqual(JSON.parse(stored).recipes,[items[0].reference,':other']);assert.deepEqual(JSON.parse(stored).hosts,['synthetic-host']);
 mountMenuLayout(new Element(),{data,profile:'main',profiles:{},initialRecipe:':finance/rate',e,storage});
 assert.ok(!JSON.parse(stored).recipes.includes(':finance/rate'));
});
test('login preserves catalog reviews and plate scope with strict separate destinations',()=>{
 for(const next of ['/recipes?recipe=%3Afinance%2Frate','/recipes?status=unavailable&source=profile','/recipe-plate?add=%3Afinance%2Frate','/recipe-plate?history=1','/recipe-plate?run=fixture'])assert.equal(loginDestination('?next='+encodeURIComponent(next)),next);
 for(const next of ['/recipes?run=old','/recipe-plate?recipe=wrong','/recipe-plate?run=a&run=b','//evil/recipe-plate','/recipe-plate#bad'])assert.equal(loginDestination('?next='+encodeURIComponent(next)),'/workspace');
});
test('plate consumes add query so reset and reload do not re-add the recipe',async()=>{
 const previous=globalThis.window;let destination;
 globalThis.window={history:{replaceState:(_,__,url)=>{destination=url;}}};
 try {
  const root=new Element();await mountRecipeMenu(root,{e,profiles:{default_profile:'main'},search:'?add=system%2Fnetwork%2Fcheck%2Fport',fetchImpl:async()=>({ok:true,json:async()=>({status:'success',items,hosts:[],groups:[],sets:[],blueprint:{}})})});
  assert.equal(destination,'/recipe-plate?profile=main');
  assert.match(root.querySelector('#recipe-plate-content').innerHTML,/Port check/);
  root.querySelector('#menu-reset-plate').events.click();
  assert.doesNotMatch(root.querySelector('#recipe-plate-content').innerHTML,/Port check/);
 }finally{globalThis.window=previous;}
});
