import test from 'node:test';
import assert from 'node:assert/strict';
import {hostSelection,selectionMark,mountMenuLayout} from '../web/assets/recipe-menu-layout.mjs';
import {categoriesFor,filterRecipes,mealEntries,recipeDomains} from '../web/assets/recipe-discovery.mjs';
import {renderLayout,renderPlate,renderCategoryGuide} from '../web/assets/locales/recipe-menu-zh-TW.mjs';
const e=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const data={status:'success',hosts:[{host_id:'a',title:'Host A',enabled:true,login_user:'NEVER_SHOW_LOGIN'},{host_id:'b',title:'Host B',enabled:true},{host_id:'c',title:'Disabled C',enabled:false}],groups:[{id:'web',title:'Web',host_ids:['a','b','c']},{id:'overlap',title:'Overlap',host_ids:['a']}],sets:[{id:'base',title:'套餐',description:'desc',references:['inventory']}],items:[{reference:'inventory',source:'repository',title:'系統盤點',purpose:'<purpose>',runnable:true,domain:'hardware',capabilities:['hardware.cpu','network.interfaces']},{reference:':system/network/check/local',source:'profile',title:'<local>',purpose:'Local',runnable:true,domain:'custom'},{reference:'team:system/storage/check/disk',source:'team',title:'External',runnable:true,domain:'custom'},{reference:':uncategorized',source:'profile',title:'Other',runnable:false,domain:'custom'}],blueprint:{capabilities:[{id:'hardware.identity',title:'identity',domain:'hardware',observation_kind:'inventory',integration:'partial',scope_note:'<scope>'},{id:'network.connections',title:'Connections',domain:'network',observation_kind:'events',integration:'not_integrated',scope_note:'No event source'}]}};
const profiles={profiles:[{name:'main'}]};
test('category filtering applies only to recipes',()=>{
 const nested={id:'nested',recipes:[],meals:['base']};
 const entries=[...data.items,...mealEntries({...data,user_sets:[nested]})];
 assert.deepEqual(recipeDomains(data.items[0]),['hardware','network']);
 assert.deepEqual(filterRecipes(entries,{category:['hardware']}).map(item=>item.reference),['inventory']);
 assert.deepEqual(filterRecipes(entries,{category:['network'],q:'desc'}).map(item=>item.reference),[]);
 assert.deepEqual(filterRecipes(entries,{category:['storage']}).map(item=>item.reference),['team:system/storage/check/disk']);
});
test('plate shows a single compact list before hosts and the plate summary',()=>{
 const html=renderLayout(data,[...data.items,...mealEntries(data)],categoriesFor(),'main',e);
 for(const [before,after] of [['recipe-choices','recipe-hosts'],['recipe-hosts','recipe-plate']])assert.ok(html.indexOf(`id="${before}"`)<html.indexOf(`id="${after}"`));
 assert.equal((html.match(/data-dish="inventory"/g)||[]).length,1);
 assert.match(html,/data-set="base"/);assert.match(html,/type="search"/);assert.match(html,/全部分類/);
 assert.ok(html.includes('<label for="recipe-plate-query">搜尋</label>'));
 assert.match(html,/<select id="recipe-plate-kind"><option value="meal">套餐<\/option><option value="recipe">Recipe<\/option><option value="">全部<\/option>/);
 assert.match(html,/data-group="web"/);assert.match(html,/data-all-hosts/);
 assert.doesNotMatch(html,/menu-capabilities|menu-categories|recipe-timeout|NEVER_SHOW_LOGIN|<purpose>|<local>/);
});
test('all and group choices resolve enabled hosts, overlap deduplicates, individuals remain explicit',()=>{
 let selected=hostSelection(data,new Set(),'group','web',true);
 assert.deepEqual([...selected],['a','b']);
 selected=hostSelection(data,selected,'group','overlap',true);assert.equal(selected.size,2);
 selected=hostSelection(data,selected,'host','c',true);assert.equal(selected.size,3);
 selected=hostSelection(data,selected,'all',null,false);assert.deepEqual([...selected],['c']);
 selected=hostSelection(data,selected,'host','missing',true);assert.equal(selected.size,1);
 assert.deepEqual(selectionMark(['a','b'],new Set(['a'])),{checked:false,indeterminate:true});
});
test('plate has separate columns and deduplicates multi-domain recipes and hosts',()=>{
 const html=renderPlate(data,new Set(['a','b','a']),new Set(['inventory','inventory']),e);
 assert.match(html,/主機 <span>2/);assert.match(html,/Recipes <span>1/);
 assert.equal((html.match(/系統盤點/g)||[]).length,1);assert.doesNotMatch(html,/NEVER_SHOW_LOGIN/);
});
test('interactive choices synchronize duplicate recipe rows and update the plate without requests',()=>{
 class Input {constructor(dataset={}){this.dataset=dataset;this.checked=false;this.events={};}addEventListener(n,f){this.events[n]=f;}closest(){return {classList:{toggle(){}}};}hasAttribute(n){return n==='data-group'?'group'in this.dataset:n==='data-all-hosts'?'allHosts'in this.dataset:false;}}
 const dishes=[new Input({dish:'inventory'}),new Input({dish:'inventory'})],host=new Input({host:'a'}),group=new Input({group:'web'}),all=new Input({allHosts:''}),set=new Input({set:'base'}),plate={innerHTML:''};
 const kind=Object.assign(new Input(),{value:'meal'}),choices=[{},...data.items.map(()=>({}))];
 const root={innerHTML:'',querySelector:s=>({'#recipe-plate-content':plate,'[data-all-hosts]':all,'#recipe-plate-kind':kind}[s]||null),querySelectorAll:s=>({'[data-choice]':choices,'[data-dish]':dishes,'[data-host]':[host],'[data-group]':[group],'[data-set]':[set],'[data-host], [data-group], [data-all-hosts]':[host,group,all]}[s]||[])};
 mountMenuLayout(root,{data,profiles,profile:'main',e,onProfile(){}});
 const references=[...root.innerHTML.matchAll(/data-(dish|set)="([^"]+)"/g)].map(match=>match[2]);
 assert.deepEqual(references,[...references].sort((a,b)=>a.localeCompare(b)));
 assert.match(root.innerHTML,/<code>inventory<\/code>/);
 assert.deepEqual(choices.map(row=>row.hidden),references.map(ref=>ref!=='base'));
 kind.value='recipe';kind.events.change();
 assert.deepEqual(choices.map(row=>row.hidden),references.map(ref=>ref==='base'));
 kind.value='';kind.events.change();assert.ok(choices.every(row=>!row.hidden));
 dishes[1].checked=true;dishes[1].events.change();assert.ok(dishes.every(i=>i.checked));
 group.checked=true;group.events.change();assert.match(plate.innerHTML,/主機 <span>2/);
 dishes[0].checked=false;dishes[0].events.change();assert.ok(dishes.every(i=>!i.checked));
 set.checked=true;set.events.change();assert.match(plate.innerHTML,/Recipes <span>0/);assert.match(plate.innerHTML,/套餐 <span>1/);assert.match(plate.innerHTML,/<summary><strong>套餐/);
 set.checked=false;set.events.change();assert.match(plate.innerHTML,/套餐 <span>0/);
});

test('category guide preserves detailed scopes and escapes custom descriptions',()=>{
 const html=renderCategoryGuide(categoriesFor([{id:'owner',title:'<Owner>',description:'<Custom>'}]),data.blueprint,e,(id)=>`<p>Fixture ${id}</p>`,new Set());
 assert.match(html,/data-domain="hardware" open/);assert.match(html,/硬體與環境/);
 assert.match(html,/主機識別與製造資訊/);assert.doesNotMatch(html,/部分供應|尚未整合/);
 assert.match(html,/<p class="menu-capability-scope">&lt;scope&gt;<\/p>/);
 assert.match(html,/No event source/);assert.match(html,/&lt;Custom&gt;/);
 assert.match(html,/Fixture owner/);
 assert.doesNotMatch(html,/data-browse-category|<Owner>|<Custom>/);
});

test('an unchanged Profile and browser origin retain the plate across product checkout updates',()=>{
 const values=new Map(),key='opsfeast-menu-draft-v2:same-profile-root';
 values.set(key,JSON.stringify({recipes:['inventory'],hosts:['a'],meals:['base'],scopes:{}}));
 const storage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)};
 const initial=JSON.parse(values.get(key));
 const makeRoot=()=>{
  const plate={innerHTML:''},all={};
  return {plate,innerHTML:'',querySelector:s=>s==='#recipe-plate-content'?plate:s==='[data-all-hosts]'?all:null,querySelectorAll:()=>[]};
 };
 for(const productVersion of ['old-checkout','new-checkout']){
  const root=makeRoot();
  mountMenuLayout(root,{data:{...data,preferences:{scope_id:'same-profile-root'},items:data.items.map(item=>({...item,version:productVersion}))},profiles,profile:'main',e,storage,onProfile(){}});
  assert.match(root.plate.innerHTML,/主機 <span>1/);assert.match(root.plate.innerHTML,/Recipes <span>1/);assert.match(root.plate.innerHTML,/套餐 <span>1/);
  assert.deepEqual(JSON.parse(values.get(key)),initial);
 }
});

test('reset clears restored choices and field scopes, persists an empty plate and isolates Profiles',()=>{
 const key='opsfeast-menu-draft-v2:current',otherKey='opsfeast-menu-draft-v2:other';
 const values=new Map([
  [key,JSON.stringify({recipes:['inventory'],hosts:['a'],meals:['base'],scopes:{inventory:{properties:['system.hostname']}}})],
  [otherKey,'other profile draft']
 ]);
 const storage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)};
 const makeRoot=()=>{
  const input=dataset=>({dataset,checked:false,indeterminate:false,events:{},addEventListener(n,f){this.events[n]=f;},closest(){return {classList:{toggle(){}}};}});
  const dishes=[input({dish:'inventory'}),input({dish:'inventory'})],host=input({host:'a'}),group=input({group:'web'}),all=input({}),reset=input({}),preview=input({}),plate={innerHTML:''};
  return {innerHTML:'',dishes,host,group,all,reset,preview,plate,
   querySelector:s=>({'#recipe-plate-content':plate,'[data-all-hosts]':all,'#menu-reset-plate':reset,'#recipe-preview':preview}[s]||null),
   querySelectorAll:s=>({'[data-dish]':dishes,'[data-host]':[host],'[data-group]':[group],'[data-host], [data-group], [data-all-hosts]':[host,group,all]}[s]||[])
  };
 };
 let selection;
 const options={data:{...data,preferences:{scope_id:'current'}},profiles,profile:'main',e,storage,onExecute:s=>{selection=s;}};
 const root=makeRoot();
 mountMenuLayout(root,options);
 assert.ok(root.dishes.every(i=>i.checked));assert.equal(root.host.checked,true);assert.equal(root.group.indeterminate,true);
 root.reset.events.click();
 assert.ok(root.dishes.every(i=>!i.checked));
 for(const input of [root.host,root.group,root.all]){assert.equal(input.checked,false);assert.equal(input.indeterminate,false);}
 assert.match(root.plate.innerHTML,/主機 <span>0/);assert.match(root.plate.innerHTML,/Recipes <span>0/);
 assert.deepEqual(JSON.parse(values.get(key)),{recipes:[],hosts:[],meals:[],scopes:{}});
 assert.equal(values.get(otherKey),'other profile draft');
 root.reset.events.click(); // Empty reset is harmless.
 const reloaded=makeRoot();mountMenuLayout(reloaded,options);
 assert.match(reloaded.plate.innerHTML,/主機 <span>0/);assert.ok(reloaded.dishes.every(i=>!i.checked));
 reloaded.dishes[0].checked=true;reloaded.dishes[0].events.change();reloaded.preview.events.click();
 assert.deepEqual(selection,{hosts:[],meals:[],recipes:[{reference:'inventory',vars:{},inputs:[]}]});
});

test('reset is available without Profile settings or browser storage',()=>{
 const html=renderLayout(data,data.items,categoriesFor(),null,e);
 assert.match(html,/<button class="button" type="button" id="menu-reset-plate">Reset · 清空餐盤<\/button>/);
 const reset={addEventListener(n,f){this[n]=f;}},plate={innerHTML:''};
 const root={innerHTML:'',querySelector:s=>s==='#menu-reset-plate'?reset:s==='#recipe-plate-content'?plate:null,querySelectorAll:()=>[]};
 const storage={getItem(){throw new Error('unavailable');},setItem(){throw new Error('unavailable');}};
 mountMenuLayout(root,{data,profiles,e,storage,initialRecipe:'inventory'});
 assert.match(plate.innerHTML,/Recipes <span>1/);
 reset.click();
 assert.match(plate.innerHTML,/Recipes <span>0/);
});
