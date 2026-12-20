import test from 'node:test';
import assert from 'node:assert/strict';
import {mealEntries,filterRecipes} from '../web/assets/recipe-discovery.mjs';
import {renderMealDetail,readMealForm,confirmMealDeletion,mountMealDetail} from '../web/assets/recipe-meals.mjs';
import {renderRecipeTable} from '../web/assets/recipe-catalog.mjs';
import {renderSetEditor} from '../web/assets/locales/recipe-menu-zh-TW.mjs';
import {loginDestination} from '../web/assets/login-navigation.mjs';
const e=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const child={id:'child',title:'Child <meal>',description:'Synthetic',recipes:[':valid'],meals:[],selections:{}};
const parent={id:'parent',title:'Parent',description:'Outer',recipes:[],meals:['child'],selections:{}};
const data={items:[{reference:':valid',title:'Valid',runnable:true},{reference:':draft',title:'Draft',status:'success',runnable:false}],sets:[{...parent,id:'bundle:foundation'}],user_sets:[child,parent]};
test('combined list is a table of review links with Profile preference controls',()=>{
 const meals=mealEntries(data),html=renderRecipeTable([...data.items,...meals].filter(item=>item.runnable),{e,profile:'main'},'fixture-category');
 assert.match(html,/<table/);assert.match(html,/meal=child/);assert.match(html,/recipe=%3Avalid/);
 assert.doesNotMatch(html,/加入執行餐盤|修改套餐|刪除套餐/);
 assert.match(html,/data-entry-kind="meal" data-entry-ref="child"[^]*data-entry-action="enabled"/);
 assert.equal([...html.matchAll(/data-entry-action="categories"/g)].length,1);
 assert.equal([...html.matchAll(/>複製<\/a>/g)].length,3);
 assert.equal([...html.matchAll(/>修改<\/a>/g)].length,2);
 assert.doesNotMatch(html,/data-entry-action="delete"|meal=bundle%3Afoundation[^"]*edit=1/);
 assert.match(html,/meal=child[^"]*edit=1|edit=1[^"]*meal=child/);
 assert.deepEqual(filterRecipes(meals,{kind:'meal'}).map(m=>m.id),['bundle:foundation','child','parent']);
});
test('meal readiness retains empty, missing, draft and cyclic states and nested results',()=>{
 const invalid=[{...child,id:'empty',recipes:[]},{...child,id:'draft',recipes:[':draft']},{...child,id:'missing',recipes:[':missing']},{...child,id:'cycle',recipes:[],meals:['cycle']}];
 const entries=mealEntries({...data,user_sets:[...data.user_sets,...invalid]});
 assert.ok(entries.filter(m=>invalid.some(i=>i.id===m.id)).every(m=>!m.runnable));
 assert.ok(entries.find(m=>m.id==='parent').runnable);
});
test('meals ignore legacy categories and still propagate disabled members',()=>{
 const entries=mealEntries({...data,preferences:{assignments:{},meal_assignments:{child:['hardware']},disabled:{recipe:[':valid'],meal:[]}}});
 const outer=entries.find(m=>m.id==='parent');
 assert.equal(outer.category_ids,undefined);
 assert.equal(outer.runnable,true);
 assert.equal(outer.has_disabled_member,true);
 assert.doesNotMatch(renderMealDetail(outer,data,{e,profile:'main'}),/加入執行餐盤/);
});
test('meal detail exposes edit and delete only for custom meals',()=>{
 const meals=mealEntries(data),html=renderMealDetail(meals.find(m=>m.id==='child'),data,{e,profile:'qa&profile'});
 assert.match(html,/id="meal-edit"/);assert.match(html,/id="meal-delete"/);assert.match(html,/\/recipe-plate\?meal=child&amp;profile=qa%26profile/);
 assert.match(html,/meal=parent/);assert.match(html,/Child &lt;meal&gt;/);assert.doesNotMatch(html,/<meal>/);
 const bundle=renderMealDetail(meals[0],data,{e,profile:'main'});assert.doesNotMatch(bundle,/id="meal-(edit|delete)"/);
});
test('copy opens a prefilled new meal form without writing preferences',()=>{
 const recipe={...data.items[0],inventory_catalog:{jobs:{probe:{enabled:true}},properties:{fan:{job:'probe'}}}};
 const meal={...child,id:'bundle:fixture',selections:{':valid':{properties:['fan']}}};
 const form={querySelector(){return this;},querySelectorAll(){return [];},addEventListener(){}};
 const editor={querySelector:()=>form};
 const root={querySelector:selector=>selector==='#meal-editor'?editor:null};
 const api=()=>assert.fail('Opening a copy must not write preferences');
 mountMealDetail(root,{data:{...data,items:[recipe],sets:[meal]},id:'new',copy:meal.id,profile:'main',e,api});
 assert.match(editor.innerHTML,/Child &lt;meal&gt;（副本）/);
 assert.match(editor.innerHTML,/name="description"[^>]*>Synthetic/);
 assert.match(editor.innerHTML,/data-dish=":valid" checked/);
 assert.match(editor.innerHTML,/data-scope-property value="fan" checked/);
 mountMealDetail(root,{data:{...data,items:[recipe],sets:[meal]},id:meal.id,edit:true,profile:'main',e,api});
 assert.doesNotMatch(root.innerHTML,/id="meal-(edit|delete)"/);
});
test('meal editor uses the plate picker, without new nested members',()=>{
 const html=renderSetEditor(data,child,e,{heading:'修改套餐'});
 assert.ok(html.includes('<h1>修改套餐</h1>'));
 assert.ok(html.includes('<label for="recipe-plate-query">搜尋</label>'));
 assert.match(html,/data-dish=":valid" checked/);
 assert.doesNotMatch(html,/data-set-meal|id="recipe-plate-kind"/);
 assert.match(html,/id="recipe-plate-query"[^]*id="recipe-plate-category"[^]*data-dish=":draft"[^>]*disabled/);
 const compiled={reference:'system/inventory/overview',title:'Overview',runnable:true,is_meal:true};
 const preserved=renderSetEditor({...data,items:[...data.items,compiled]},{...child,recipes:[compiled.reference]},e);
 assert.match(preserved,/data-dish="system\/inventory\/overview" checked/);
});
test('meal form emits only definition and selected scopes, never host/privilege state',()=>{
 const previous=globalThis.FormData;
 globalThis.FormData=class{get(name){return name==='title'?'  Updated meal  ':'Description';}};
 const form={querySelectorAll:s=>s==='[data-dish]:checked'?[{dataset:{dish:':valid'}}]:[]};
 try{assert.deepEqual(readMealForm(form,['bundle:foundation']),{title:'Updated meal',description:'Description',recipes:[':valid'],meals:['bundle:foundation'],selections:{}});}finally{globalThis.FormData=previous;}
});
test('login preserves exact meal management and plate destinations',()=>{
 for(const next of ['/recipes?meal=new','/recipes?meal=new&copy=bundle%3Afoundation','/recipes?meal=child&edit=1','/recipes?meal=bundle%3Afoundation','/recipes?kind=meal','/recipe-plate?meal=child'])assert.equal(loginDestination('?next='+encodeURIComponent(next)),next);
});

test('nested agent meals retain static readiness but offer recipe prompts rather than Web execution',()=>{
 const catalog={...data,items:[{...data.items[0],launch:{mode:'agent',prompt:'Synthetic task.'}},data.items[1]]};
 const meal=mealEntries(catalog).find(m=>m.id==='parent');assert.equal(meal.runnable,true);
 const html=renderMealDetail(meal,catalog,{e,profile:'main'});
 assert.match(html,/複製建議 prompt/);assert.match(html,/recipe=%3Avalid/);assert.doesNotMatch(html,/加入執行餐盤/);
});

test('meal deletion invokes the mutation only on explicit confirmation',async()=>{
 const nodes=new Map();
 const content={querySelector(selector){
  if(!nodes.has(selector))nodes.set(selector,{addEventListener(_,handler){this.click=handler;}});
  return nodes.get(selector);
 }};
 const dialog={showModal(){this.open=true;},close(){this.open=false;}};
 let deletions=0;
 const open=()=>confirmMealDeletion(dialog,content,child,data,e,async()=>{deletions++;});
 open();
 assert.equal(deletions,0);
 content.querySelector('[data-editor-cancel]').click();
 assert.equal(dialog.open,false);
 assert.equal(deletions,0);
 open();
 await content.querySelector('#menu-delete-confirm').click();
 assert.equal(dialog.open,false);
 assert.equal(deletions,1);
});
