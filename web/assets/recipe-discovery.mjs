import {domains} from './locales/recipe-menu-zh-TW.mjs';

const pathDomains={hardware:'hardware',storage:'storage',software:'software',network:'network',account:'identity',access:'identity',logging:'observability',time:'workloads',process:'workloads',service:'workloads',services:'workloads',database:'workloads',observability:'observability',analysis:'analysis'};
export function recipeDomains(item) {
  if(entryKind(item)==='meal')return [];
  if(Object.hasOwn(item,'category_ids'))return item.category_ids.length?[...item.category_ids]:['custom'];
  if(item.kind==='report')return ['reports'];
  const found=new Set((item.capabilities||[]).map(id=>id.split('.')[0]).filter(id=>Object.hasOwn(domains,id)));
  if(item.domain&&item.domain!=='custom'&&Object.hasOwn(domains,item.domain))found.add(item.domain);
  if(!found.size){
    const path=item.reference.slice(item.reference.indexOf(':')+1).split('/');
    const inferred=pathDomains[path[0]]||(path[0]==='system'?pathDomains[path[1]]:null);
    if(inferred)found.add(inferred);
  }
  return found.size?[...found]:['custom'];
}
export const entryKind=item=>item.entry_kind||(item.is_meal?'meal':'recipe');

export function categoriesFor(custom=[]){
 return [...Object.entries(domains).map(([id,title])=>({id,title})),...custom];
}

export function recipeEntries(data) {
 const preferences=data.preferences;
 const disabled=new Set(preferences?.disabled?.recipe);
 return data.items.map(item=>{
  if(!preferences?.assignments&&!preferences?.disabled)return item;
  const {category_ids,...automatic}=item;
  const assigned=preferences.assignments?preferences.assignments[item.reference]:category_ids;
  return {...automatic,plate_enabled:!disabled.has(item.reference),
   ...(assigned!==undefined?{category_ids:assigned}:{})};
 });
}

export function filterRecipes(items,{q='',source='',category=[],kind='',asset=[],action=[],topic=[]}={}) {
 const needle=q.trim().toLocaleLowerCase();
 return items.filter(item=>(!source||item.source===source)&&(!kind||entryKind(item)===kind)&&
  (!category.length||recipeDomains(item).some(id=>category.includes(id)))&&
  (!asset.length||asset.some(id=>item.tags?.asset?.includes(id)))&&
  (!action.length||action.some(id=>item.tags?.action?.includes(id)))&&
  (!topic.length||topic.some(id=>item.tags?.topic?.includes(id)))&&
  (!needle||[item.title,item.reference,item.purpose,item.version].some(value=>String(value||'').toLocaleLowerCase().includes(needle))));
}

export function mealEntries(data,recipes=recipeEntries(data)) {
 const meals=[...(data.sets||[]),...(data.user_sets||[])],byId=new Map(meals.map(m=>[m.id,m]));
 const items=new Map(recipes.map(i=>[i.reference,i]));
 const disabled=new Set(data.preferences?.disabled?.meal);
 const cache=new Map();
 const hasDisabledMember=(meal,seen=new Set())=>{
  if(seen.has(meal.id))return false;
  seen.add(meal.id);
  return (meal.recipes||meal.references||[]).some(ref=>items.get(ref)?.plate_enabled===false)||
   (meal.meals||[]).some(id=>disabled.has(id)||byId.has(id)&&hasDisabledMember(byId.get(id),seen));
 };
 const ready=(id,path=new Set())=>{
  if(cache.has(id))return cache.get(id);
  const meal=byId.get(id);if(!meal||path.has(id))return false;
  const refs=meal.recipes||meal.references||[],children=meal.meals||[];
  const result=!!(refs.length+children.length)&&refs.every(ref=>items.get(ref)?.runnable)&&children.every(child=>ready(child,new Set([...path,id])));
  cache.set(id,result);return result;
 };
 return meals.map(m=>({...m,reference:m.id,entry_kind:'meal',purpose:m.description,
  plate_enabled:!disabled.has(m.id),has_disabled_member:hasDisabledMember(m),
  source:m.id.startsWith('bundle:')?'repository':'profile',status:'success',runnable:ready(m.id)}));
}
