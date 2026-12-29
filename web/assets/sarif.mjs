import {mountHealth} from './operational-health.mjs';
import {artifactUrl} from './report-viewer.mjs';

export function mountSarif(root,{profile,search}) {
  const id = new URLSearchParams(search).get('report');
  root.innerHTML = `<article class="sarif">
    <header>
      <p class="sarif-format">PACKAGE SECURITY　/　OPERATIONAL HEALTH　/　SARIF 2.1.0</p>
      <h1>SARIF 弱點與維運報告</h1>
      <p>用同一種格式追蹤套件弱點與維運異常。可從保存資料產生健康報告，也能離線轉換既有檔案。</p>
    </header>
    <section id="health"></section>
    <section>
      <h2>轉換既有報告</h2>
      <p>只在本機 OpsFeast 服務處理，不重新掃描主機、不更新公告，也不覆寫原報告。檔案含主機識別與套件版本，分享前請先檢查。</p>
      <div id="sarif-source" hidden><p></p><button class="button primary" type="button">轉換這份報告並下載</button></div>
      <label for="sarif-file">選取 package-security.json 或 *.findings.json</label>
      <p id="sarif-hint">支援 Package Security 0.3.0 或 Findings 0.1.0，最大 16 MiB。更大的檔案請用下方離線指令。</p>
      <input id="sarif-file" type="file" accept=".json,application/json" aria-describedby="sarif-hint sarif-error">
      <button class="button primary" type="button" id="sarif-export" disabled>轉換並下載 .sarif</button>
      <p id="sarif-error" role="alert"></p><p id="sarif-status" role="status"></p>
    </section>
    <section>
      <h2>什麼是 SARIF？</h2>
      <p>SARIF 是 OASIS 制定的靜態分析結果交換格式（Static Analysis Results Interchange Format）。它用 JSON 記錄分析工具、判斷規則與發現的問題，方便支援這個標準的工具匯入、分類和追蹤。</p>
      <h3>一筆弱點如何記錄？</h3>
      <p>假設廠商公告指出，主機 web-01 上的範例套件 demo-lib 1.2 受影響，修補版本為 1.3。</p>
      <dl>
        <dt>規則 ruleId</dt><dd>廠商公告編號，用來歸類同一則公告影響的套件。</dd>
        <dt>位置 locations</dt><dd>web-01 上的 demo-lib。這是邏輯位置，沒有對應的原始碼行號，GitHub Code Scanning 可能無法顯示。</dd>
        <dt>證據 properties</dt><dd>保留已安裝版本 1.2、修補版本 1.3、公告提供的 CVE 與版本比較依據。</dd>
      </dl>
      <p><strong>零筆結果代表安全嗎？</strong> 只有確定違反規則的項目會列為結果。例如磁碟使用率達到設定門檻會產生一筆異常，缺少讀值則會標為待確認。待確認、已達修補版本與不受影響的項目只保留統計。請一起檢查資料缺口與省略筆數，並保留原始 JSON 供查證。</p>
      <details><summary>使用命令列離線轉換</summary><p>在 OpsFeast 專案目錄使用已設定的 Python 環境，指定輸入檔與尚不存在的輸出檔。</p>
      <pre>python -B -m opsfeast.package_security sarif --input package-security.json --output package-security.sarif
python -B -m opsfeast.sarif --input operational-health.findings.json --output health.sarif</pre></details>
    </section>
  </article>`;
  mountHealth(root.querySelector('#health'),profile,search);
  const file = root.querySelector('#sarif-file');
  const local = root.querySelector('#sarif-export');
  const source = root.querySelector('#sarif-source');
  const saved = source.querySelector('button');
  const error = root.querySelector('#sarif-error');
  const status = root.querySelector('#sarif-status');
  if(id && profile){
    source.hidden = false;
    source.querySelector('p').textContent = `已儲存的報告 · ${profile} / ${id}`;
  } else if(id) error.textContent = '找不到預設 Profile，請確認設定或改選本機檔案。';
  file.onchange = () => {
    local.disabled = !file.files.length;
    status.textContent = error.textContent = '';
  };
  async function download(useSaved){
    error.textContent = '';
    status.textContent = '正在轉換報告…';
    local.disabled = saved.disabled = file.disabled = true;
    try {
      let body = file.files[0];
      if(useSaved){
        const response = await fetch(artifactUrl(profile,id,'package-security.json','download'));
        if(!response.ok) throw new Error('無法讀取原報告，請確認登入狀態、Profile、檔案大小與完整性。');
        body = await response.blob();
      }
      if(body.size > 16*1024*1024) throw new Error('檔案超過 16 MiB，請使用離線指令。');
      const response = await fetch('/api/v1/reports/sarif',{method:'POST',headers:{'Content-Type':'application/json'},body});
      if(response.status===401) throw new Error('請重新登入後再轉換。');
      if(response.status===422) throw new Error('無法辨識報告。請選擇完整的 package-security.json（0.3.0）或 *.findings.json（0.1.0），不要使用套件清單或執行摘要。');
      if(!response.ok) throw new Error('轉換失敗，請確認本機服務與登入狀態。');
      const link = document.createElement('a');
      link.href = URL.createObjectURL(await response.blob());
      link.download = response.headers.get('X-Sarif-Source')==='findings'?'findings.sarif':'package-security.sarif';
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),30000);
      const count = key => response.headers.get('X-Sarif-'+key);
      status.textContent = `已產生 SARIF，已要求瀏覽器下載。共 ${count('Runs')} 份評估，其中 ${count('Incomplete')} 份不完整。異常 ${count('Affected')} 筆，待確認 ${count('Unknown')} 筆，錯誤 ${count('Errors')||0} 筆，另省略 ${count('Omitted')} 筆。`;
    } catch (failure) {
      status.textContent = '';
      error.textContent = failure instanceof TypeError ? '無法連線，請確認本機服務。' : failure.message;
    } finally {
      file.disabled = saved.disabled = false;
      local.disabled = !file.files.length;
    }
  }
  local.onclick = ()=>download(false);
  saved.onclick = ()=>download(true);
}
