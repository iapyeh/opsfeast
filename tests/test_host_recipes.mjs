import test from 'node:test';
import assert from 'node:assert/strict';
import {renderHostRecipes,scopedPrompt,hostSelectionForRecipe,mountHostRecipes} from '../web/assets/host-recipes.mjs';
import {mountRecipeCatalog} from '../web/assets/recipe-catalog.mjs';
import {renderContent} from '../web/assets/recipe-content.mjs';
import {mountMenuLayout,applyUserSet} from '../web/assets/recipe-menu-layout.mjs';
import {renderMealDetail} from '../web/assets/recipe-meals.mjs';
import {renderReview,setEditorRecipes} from '../web/assets/locales/recipe-menu-zh-TW.mjs';

const e=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const direct={reference:':custom/task',title:'Private task',purpose:'Synthetic',runnable:true,targets:{hosts:['a','b']},inputs:{variables:{count:{type:'integer'}}}};
const agent={...direct,reference:':custom/review',title:'Agent review',launch:{mode:'agent',prompt:'Check {{host_id}} in {{profile}} <review>'}};
const general={reference:'generic',title:'General',runnable:true};
const meal={id:'old',recipes:[direct.reference],meals:[],title:'Old meal'};
const parent={id:'parent',recipes:[],meals:['old'],title:'Parent meal',runnable:true};
const data={status:'success',items:[direct,agent,general],hosts:['a','b','c'].map(host_id=>({host_id,title:host_id})),groups:[],sets:[],user_sets:[meal,parent],preferences:{categories:[]},blueprint:{capabilities:[]}};
class Element{
 innerHTML='';textContent='';value='';nodes={};events={};
 querySelector(s){return this.nodes[s]??=new Element();}
 querySelectorAll(){return [];}
 addEventListener(n,f){this.events[n]=f;}
}
const profile='qa';
test('restricted operations have a searchable section, links and no ordinary category rows',async()=>{
 const root=new Element();
 await mountRecipeCatalog(root,{e,profiles:{default_profile:profile},fetchImpl:async()=>({ok:true,json:async()=>data})});
 const section=root.querySelector('#restricted-recipes');
 assert.equal(section.hidden,false);
 assert.match(section.innerHTML,/主機限定 Recipe.*Private task/s);
 for(const id of ['a','b'])assert.match(section.innerHTML,new RegExp('/hosts\\?host='+id+'&amp;view=recipes'));
 assert.doesNotMatch(root.querySelector('#recipe-category-guide').innerHTML,/Private task|Agent review/);
 const query=root.querySelector('#recipe-catalog-query');
 query.value='General';query.events.input();assert.ok(section.hidden);
});
test('restricted recipes, nested meals and restored drafts never populate the plate',()=>{
 const saved={recipes:[direct.reference,agent.reference],hosts:['a'],meals:['old','parent']};
 const root=new Element();
 mountMenuLayout(root,{data,profile,e,initialRecipe:direct.reference,initialMeal:parent.id,storage:{getItem:()=>JSON.stringify(saved)}});
 assert.doesNotMatch(root.innerHTML,/Private task|Agent review|Old meal|Parent meal/);
 assert.match(root.innerHTML,/General/);
 const restored=applyUserSet(data,saved);
 assert.equal(restored.recipes.size+restored.meals.size,0);
 assert.deepEqual(setEditorRecipes(data,{recipes:[]}),[general]);
 assert.doesNotMatch(renderMealDetail(parent,data,{e,profile}),/加入執行餐盤/);
 for(const item of [direct,agent]){
  const view=renderContent({...item,profile,definition:item},e,{section:'readiness'});
  assert.match(view,/view=recipes/);
  assert.doesNotMatch(view,/加入執行餐盤|data-copy-agent-prompt/);
 }
});
test('each matching host has its own actions and prompt, disabled hosts only show details',()=>{
 for(const host of data.hosts.slice(0,2)){
  const html=renderHostRecipes(data.items,{profile,host,e});
  assert.equal(html.match(/href=/g).length,2);
  assert.match(html,/檢視詳情 · Private task/);
  assert.match(html,/data-run-host-recipe/);
  assert.match(html,/複製 Agent Prompt/);
  assert.match(html,new RegExp('Check '+host.host_id+' in qa &lt;review&gt;'));
  assert.doesNotMatch(html,/General/);
  const disabled=renderHostRecipes(data.items,{profile,host:{...host,enabled:false},e});
  assert.doesNotMatch(disabled,/data-run-host-recipe|data-copy-host-prompt/);
 }
 assert.doesNotMatch(renderHostRecipes(data.items,{profile,host:data.hosts[2],e}),/Private task|Agent review/);
 assert.match(scopedPrompt(agent,profile,'a'),/主機 a/);
});
test('host-scoped review fixes one target and keeps typed overrides',()=>{
 const form=new FormData();form.set('count','3');form.set('host','b');
 const selection=hostSelectionForRecipe(direct,'a',form);
 assert.deepEqual(selection,{host_recipe:true,hosts:['a'],recipes:[{reference:direct.reference,vars:{count:3},inputs:[]}]});
 assert.match(renderReview({host_recipe:true,pairs:[{reference:direct.reference,host_id:'a',identity:{},variable_names:['count']}]},e,data),/返回參數設定/);
 form.set('count','bad');assert.throws(()=>hostSelectionForRecipe(direct,'a',form));
});
test('opening host Recipes reads only the menu and preserves existing references',async()=>{
 const root=new Element(),calls=[];
 await mountHostRecipes(root,{profile,host:{...data.hosts[0],recipe_references:['existing']},e,l:{recipesNote:'Note'},request:async path=>{calls.push(path);return data;}});
 assert.deepEqual(calls,['/api/v1/recipe-menu?profile=qa']);
 assert.match(root.innerHTML,/existing/);
 assert.match(root.querySelector('[data-host-recipes]').innerHTML,/Private task/);
});

test('direct launch opens inputs first and waits for confirmation after the preview',async t=>{
 const root=new Element(),slot=root.querySelector('[data-host-recipes]'),card=new Element();
 const calls=[];
 card.dataset={hostRecipe:direct.reference};
 slot.querySelectorAll=()=>[card];
 slot.replaceChildren=node=>{slot.restored=node;};
 const NativeForm=globalThis.FormData;
 globalThis.FormData=class extends NativeForm {constructor(){super();this.set('count','4');}};
 t.after(()=>{globalThis.FormData=NativeForm;});
 const request=async(path,options)=>{
  calls.push([path,options]);
  if(path.endsWith('/settings'))return {threads:1};
  if(path.endsWith('/preview'))return {preview_id:'review',timeout:30,pairs:[{host_id:'b',reference:direct.reference,identity:{},variable_names:['count']}]};
  return data;
 };
 await mountHostRecipes(root,{profile,host:{...data.hosts[1],recipe_references:[]},e,l:{recipesNote:'Note'},request});
 card.querySelector('[data-run-host-recipe]').events.click();
 assert.match(slot.innerHTML,/name="count"/);
 assert.equal(calls.length,1);
 const form=slot.querySelector('form');
 form.onsubmit({preventDefault(){}});
 await new Promise(resolve=>setImmediate(resolve));
 const posts=calls.filter(([,o])=>o.method==='POST');
 assert.equal(posts.length,1);
 assert.equal(posts[0][0],'/api/v1/recipe-runs/preview');
 assert.deepEqual(JSON.parse(posts[0][1].body),{profile,host_recipe:true,hosts:['b'],timeout:30,recipes:[{reference:direct.reference,vars:{count:4},inputs:[]}]});
 assert.equal(slot.querySelector('#recipe-start').disabled,true);
 slot.querySelector('#recipe-edit').events.click();
 assert.equal(slot.restored,form);
});

test('copying scoped instructions never sends a launch request and supports manual copy',async t=>{
 const root=new Element(),slot=root.querySelector('[data-host-recipes]'),card=new Element(),calls=[];
 card.dataset={hostRecipe:agent.reference};
 slot.querySelectorAll=()=>[card];
 const text=card.querySelector('textarea');
 text.value=scopedPrompt(agent,profile,'a');
 let copied,selected=false;
 text.focus=()=>{};text.select=()=>{selected=true;};
 const old=Object.getOwnPropertyDescriptor(globalThis,'navigator');
 const clipboard={writeText:async value=>{copied=value;}};
 Object.defineProperty(globalThis,'navigator',{value:{clipboard},configurable:true});
 t.after(()=>{if(old)Object.defineProperty(globalThis,'navigator',old);else delete globalThis.navigator;});
 await mountHostRecipes(root,{profile,host:{...data.hosts[0],recipe_references:[]},e,l:{recipesNote:'Note'},request:async path=>{calls.push(path);return data;}});
 const click=card.querySelector('[data-copy-host-prompt]').events.click;
 await click();
 assert.equal(copied,text.value);
 clipboard.writeText=async()=>{throw Error('denied');};
 await click();
 assert.ok(card.querySelector('details').open&&selected);
 assert.deepEqual(calls,['/api/v1/recipe-menu?profile=qa']);
});
