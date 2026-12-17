import {workspaceUrl} from './workspace-url.mjs';
// Launch guidance is independent of static runner readiness.
export const directRecipe=item=>!!item?.runnable&&item.launch?.mode!=='agent';
export const plateEnabled=item=>item.plate_enabled!==false&&!item.has_disabled_member;
export const hostOnly=item=>Array.isArray(item?.targets?.hosts);
export const agentMeal=(set,data)=>contains(set,data,item=>item?.launch?.mode==='agent');
export const hostMeal=(set,data)=>contains(set,data,hostOnly);
function contains(set,data,matches,path=new Set()) {
 if(path.has(set.id))return false;
 const items=new Map((data.items||[]).map(item=>[item.reference,item]));
 const meals=new Map([...(data.sets||[]),...(data.user_sets||[])].map(meal=>[meal.id,meal]));
 const next=new Set([...path,set.id]);
 return (set.recipes||set.references||[]).some(ref=>matches(items.get(ref)))||
  (set.meals||[]).some(id=>meals.has(id)&&contains(meals.get(id),data,matches,next));
}

export function hostLinks(ids,profile,e,hosts) {
 return ids.map(host=>{
  const record=hosts?.find(h=>h.host_id===host);
  if(hosts&&!record)return e(host)+'（未設定）';
  return `<a href="${e(workspaceUrl('/hosts',profile,{host,view:'recipes'}))}">${e(host)}</a>${record?.enabled===false?'（已停用）':''}`;
 }).join('、')||'主機限制無效';
}
