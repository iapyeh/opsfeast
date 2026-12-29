import {artifactUrl} from './report-viewer.mjs';

const reference='feast/report/operational-health';
const sources=[
  ['database/mysql/check/replication','MySQL／MariaDB 複寫'],
  ['system/storage/inventory/disks-raid','實體磁碟與 RAID'],
  ['system/inventory/storage-capacity','檔案系統容量'],
  ['system/inventory/resource-metrics','CPU、記憶體與負載']
];

export function healthRecordUrl(profile,recipe,row){
  if(!sources.some(([ref])=>ref===recipe))return null;
  return '/sarif?'+new URLSearchParams({profile,recipe,host:row.host_id,record:row.record_id});
}

export function healthPlan(profile,vars){
  return {profile,hosts:[],recipes:[{reference,inputs:[],vars}],timeout:30};
}

async function request(path,body){
  const response=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  if(!response.ok)throw new Error(response.status===401?'請重新登入。':'請確認 Profile、保存資料與報告配方是否可用。');
  return response.json();
}

export function mountHealth(section,profile,search){
  const params=new URLSearchParams(search);
  const pinned=params.has('record'),record=params.get('record'),host=params.get('host');
  const source=sources.find(([ref])=>ref===params.get('recipe'));
  section.innerHTML=`<h2>維運健康報告 <small>Operational Health</small></h2>
    <p>從已保存的觀測資料分析 4 類維運問題。報告只在本機產生，不會連線或重新採集。</p>
    <form><fieldset><legend>${pinned?'指定的保存紀錄':'分析項目'}</legend>
    <div id="health-record" hidden><p></p><a href="/sarif">改選其他資料</a></div>
    <div id="health-filters">
    <div class="health-choices">${sources.map(([ref,title])=>`<label><input type="checkbox" name="recipe" value="${ref}" checked>${title}</label>`).join('')}</div>
    <label for="health-scope">主機範圍</label>
    <select id="health-scope"><option value="all">所有有保存資料的主機</option><option value="hosts">選取主機</option><option value="groups">選取群組</option></select>
    <div id="health-targets" class="health-choices"></div>
    <label for="health-cutoff">資料截止時間（本機時間，可留白）</label>
    <input id="health-cutoff" type="datetime-local" step="1">
    <p class="field-hint">每台主機依資料來源取截止時間前的最後一筆，留白取最新紀錄。容量與效能採用保存的門檻。資料不足會標示待確認。</p></div>
    <button class="button primary" type="submit">產生維運健康報告</button>
    </fieldset></form>
    <p role="alert"></p><p role="status"></p><div class="recipe-actions"></div>`;
  const q=s=>section.querySelector(s),scope=q('select'),targets=q('#health-targets');
  const status=q('[role=status]'),error=q('[role=alert]'),links=q('.recipe-actions'),fields=q('fieldset');
  const addLink=(href,title,download=false)=>{
    const link=document.createElement('a');
    link.href=href;link.textContent=title;link.className='button';
    if(download)link.download='';
    links.append(link);
  };
  if(!profile){fields.disabled=true;error.textContent='請先設定預設 Profile。';return;}
  if(pinned){
    q('#health-filters').hidden=true;
    q('#health-record').hidden=false;
    if(!source||!record||!host){
      fields.disabled=true;error.textContent='保存紀錄連結不完整，請重新選取資料。';return;
    }
    q('#health-record p').textContent=host+' · '+source[1]+' · '+record;
  }
  const query=new URLSearchParams({profile});
  let snapshot;
  scope.onchange=async()=>{
    error.textContent='';
    targets.replaceChildren();
    if(scope.value==='all')return;
    scope.disabled=q('button').disabled=true;
    try{
      snapshot??=await request('/api/v1/hosts?'+query);
      for(const item of snapshot[scope.value]){
        const label=document.createElement('label'),input=document.createElement('input');
        input.type='checkbox';input.name='target';input.value=item.host_id??item.id;
        label.append(input,item.label?item.label+' · '+input.value:input.value);
        targets.append(label);
      }
      if(!targets.children.length)error.textContent='此範圍沒有可選項目。';
    }catch(err){error.textContent=err.message;}
    finally{scope.disabled=q('button').disabled=false;}
  };
  q('form').onsubmit=async event=>{
    event.preventDefault();
    if(fields.disabled||scope.disabled)return;
    const form=new FormData(event.currentTarget),recipes=pinned?[source[0]]:form.getAll('recipe'),selection=form.getAll('target');
    const cutoff=pinned?'':q('#health-cutoff').value;
    const vars={recipes,hosts:pinned?[host]:[],groups:[],record_ids:pinned?[record]:[],as_of:cutoff?new Date(cutoff).toISOString():''};
    if(scope.value!=='all')vars[scope.value]=selection;
    if(!recipes.length||scope.value!=='all'&&!selection.length){error.textContent='請選擇分析項目和主機範圍。';return;}
    const topic=sources.filter(([ref])=>recipes.includes(ref)).map(([,name])=>name).join('、');
    const range=pinned?host:scope.value==='all'?'所有有保存資料的主機':(scope.value==='groups'?'群組 ':'主機 ')+selection.join('、');
    if(!confirm(`${profile} · ${range}\n${topic}\n${pinned?'指定紀錄 '+record:cutoff||'最新觀測'} · 將新增一份本機報告和執行紀錄，保留原始資料。確定產生？`))return;
    fields.disabled=true;links.replaceChildren();error.textContent='';status.textContent='正在核對報告範圍…';
    try{
      const plan=await request('/api/v1/recipe-runs/preview',healthPlan(profile,vars));
      if(plan.pairs.length!==1||plan.pairs[0].reference!==reference||plan.pairs[0].host_id!==null)throw new Error('報告範圍不符。');
      let run=await request('/api/v1/recipe-runs',{preview_id:plan.preview_id,confirmed:true});
      addLink('/recipe-plate?'+new URLSearchParams({profile,run:run.id}),'查看執行紀錄');
      status.textContent='正在分析保存資料…';
      while(['running','stopping'].includes(run.state)){
        await new Promise(resolve=>setTimeout(resolve,900));
        if(!section.isConnected)return;
        run=await request('/api/v1/recipe-runs/'+encodeURIComponent(run.id)+'?'+query);
      }
      const task=run.tasks[0],id=task?.result?.result_id;
      if(!id||task.state!=='success')throw new Error('報告未完成，請檢查保存資料及執行紀錄。');
      addLink('/recipe-plate?'+new URLSearchParams({profile,report:id}),'開啟完整報告');
      for(const [ext,label] of [['sarif','下載 SARIF'],['findings.json','下載 Findings JSON']]){
        addLink(artifactUrl(profile,id,'operational-health.'+ext,'download'),label,true);
      }
      const artifact=await request(artifactUrl(profile,id,'operational-health.json'));
      const {counts,incomplete,sources:records}=JSON.parse(artifact.content);
      status.textContent=`${range} · ${records.length} 筆觀測 · 異常 ${counts.fail} · 通過 ${counts.pass} · 待確認 ${counts.unknown} · 錯誤 ${counts.error} · 不適用 ${counts.not_applicable}。`+
        (incomplete?'評估不完整，請開啟報告查看資料缺口。':'');
    }catch(err){
      status.textContent='';error.textContent=err.message+' 請先核對執行紀錄，避免重複產生。';
    }finally{fields.disabled=false;}
  };
}
