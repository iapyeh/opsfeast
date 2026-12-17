import {renderReview} from './locales/recipe-menu-zh-TW.mjs';

export function draftReview(profile,selection,catalog) {
 const items=new Map((catalog?.items||[]).map(item=>[item.reference,item]));
 const meals=new Map([...(catalog?.sets||[]),...(catalog?.user_sets||[])].map(meal=>[meal.id,meal]));
 const references=new Set((selection.recipes||[]).map(choice=>choice.reference)),visited=new Set();
 const visit=id=>{
  if(visited.has(id))return;visited.add(id);
  const meal=meals.get(id);if(!meal)return;
  for(const ref of meal.recipes||meal.references||[])references.add(ref);
  for(const child of meal.meals||[])visit(child);
 };
 for(const id of selection.meals||[])visit(id);
 const pairs=[];
 for(const reference of references){
  const item=items.get(reference)||{};
  for(const host_id of item.kind==='report'?[null]:selection.hosts||[]){
   pairs.push({reference,host_id,kind:item.kind,access_mode:item.access_mode,identity:{}});
  }
 }
 return {profile,pairs,timeout:30,pending:true};
}

export async function reviewPlate(root,{profile,selection,e,api,onEdit,onStarted,catalog=null,setIntervalFn=setInterval,clearIntervalFn=clearInterval,clock=Date.now}) {
 const request=Symbol('recipe-review');root.recipeReviewRequest=request;
 let runtimeThreads=8,typedThreads=false,timer=null;
 const began=clock(),stopTimer=()=>{if(timer!==null){clearIntervalFn(timer);timer=null;}};
 const waiting=()=>`正在驗證主機設定、菜色參數與檔案指紋，已等候 ${Math.max(0,Math.floor((clock()-began)/1000))} 秒。完成後才能勾選；尚未連線或執行。`;
 const draw=plan=>{
  root.innerHTML=renderReview({...plan,host_recipe:selection.host_recipe,threads:runtimeThreads},e,catalog);
  const confirm=root.querySelector('#recipe-confirm'),start=root.querySelector('#recipe-start'),threads=root.querySelector('#recipe-threads');
  const edit=root.querySelector('#recipe-edit');
  const status=root.querySelector('#recipe-start-status');
  const statusText=root.querySelector('#recipe-start-status-text');
  const previewStatus=root.querySelector('#recipe-preview-status');
  const errorNotice=root.querySelector('#recipe-execution-error');
  const startLabel=start.textContent;
  const reviewed='驗證完成，現在可以勾選確認後執行。';
  let starting=false;
  const valid=()=>Number.isSafeInteger(Number(runtimeThreads))&&Number(runtimeThreads)>0;
  const updateStart=()=>{start.disabled=starting||!!plan.pending||!confirm.checked||!valid();};
  confirm.checked=false;confirm.disabled=!!plan.pending;start.disabled=true;
  previewStatus.textContent=plan.pending?waiting():reviewed;
  threads.addEventListener('input',()=>{
   runtimeThreads=threads.value;typedThreads=true;
   updateStart();
   root.querySelector('#recipe-threads-notice').textContent=valid()?'僅用於這次執行，不會儲存到餐盤或套餐。':'請輸入大於零的整數。';
  });
  confirm.addEventListener('change',updateStart);
  edit.addEventListener('click',()=>{
   if(starting)return;
   stopTimer();root.recipeReviewRequest=null;onEdit();
  });
  start.addEventListener('click',async()=>{
   if(starting||plan.pending||!valid()||!confirm.checked||root.recipeReviewRequest!==request)return;
   starting=true;
   updateStart();
   confirm.disabled=threads.disabled=edit.disabled=true;
   errorNotice.textContent='';
   previewStatus.textContent='';
   start.textContent='正在啟動…';
   status.hidden=false;
   statusText.textContent='正在重新核對這次的工作並建立執行紀錄，完成後會開啟執行河道。';
   try {
    const run=await api('/api/v1/recipe-runs',{preview_id:plan.preview_id,confirmed:true,threads:Number(runtimeThreads)});
    if(root.recipeReviewRequest===request&&root.isConnected!==false)onStarted(run);
   } catch(error) {
    if(root.recipeReviewRequest!==request||root.isConnected===false)return;
    starting=false;
    confirm.disabled=threads.disabled=edit.disabled=false;
    start.textContent=startLabel;
    status.hidden=true;
    statusText.textContent='';
    previewStatus.textContent=reviewed;
    errorNotice.textContent=error.message;
    updateStart();
   }
  });
 };
 draw(draftReview(profile,selection,catalog));
 timer=setIntervalFn(()=>{
  if(root.recipeReviewRequest!==request||root.isConnected===false){stopTimer();return;}
  root.querySelector('#recipe-preview-status').textContent=waiting();
 },1000);
 Promise.resolve().then(()=>api('/api/v1/recipe-execution/settings')).then(defaults=>{
  if(root.recipeReviewRequest!==request||typedThreads||root.querySelector('#recipe-confirm').checked)return;
  if(Number.isSafeInteger(defaults.threads)&&defaults.threads>0){
   runtimeThreads=defaults.threads;root.querySelector('#recipe-threads').value=runtimeThreads;
   root.querySelector('#recipe-threads-notice').textContent=`設定預設值：${runtimeThreads}。`;
  }
 }).catch(()=>{ /* The displayed system default remains a one-time execution choice. */ });
 try {
  const plan=await api('/api/v1/recipe-runs/preview',{profile,...selection,timeout:30});
  if(root.recipeReviewRequest===request)draw(plan);
 }catch(error){
  if(root.recipeReviewRequest!==request)return;
  root.querySelector('#recipe-preview-status').textContent='驗證未完成，不能執行。請查看上方錯誤說明。';
  root.querySelector('#recipe-execution-error').textContent=error.message;
 }finally{stopTimer();}
}
