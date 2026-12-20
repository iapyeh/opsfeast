export function emptyNetworkScope({stack, family, property}) {
  const subject=property==='network.listening_endpoints'?'監聽與綁定端點':family?'IPv'+family.slice(3)+' 路由':'DNS 伺服器';
  return `已查詢 ${stack} 的 ${subject}，結果為空。`;
}

export function deviceCoverageText(row) {
  const scope = row.device_coverage;
  return scope ? `部分裝置缺值（${scope.collected} 個已取得，${scope.missing} 個缺值）` : '';
}

export default {
  activityStages:{collection:'套件採集',advisories:'廠商公告',report:'弱點報告'},
  activityReasons:{advisory_cache_wait_deadline:'等待其他工作釋放公告快取逾時',vendor_download_deadline:'下載廠商公告逾時',package_security_pipeline_incomplete:'部分處理階段未完成；請查看階段摘要',os_package_inventory_incomplete:'套件或平台資訊未完整取得',vendor_distribution_unsupported_or_unidentified:'當次紀錄未辨識出可比對的廠商來源',package_security_report_incomplete:'缺少足夠證據完成弱點判讀',package_database_changed_during_collection:'採集前後快照不一致，無法確認完整性',esxi_image_profile_unavailable:'未取得可用的 ESXi image profile',esxi_version_unavailable:'未取得可用的 ESXi 版本',esxi_xml_unparseable:'ESXi 回傳的 XML 無法解析',vendor_acquisition_failed:'未能取得廠商公告',esxi_advisory_index_unavailable:'無法讀取 Broadcom 公告清單',inventory_incomplete:'套件採集資料不完整',vendor_advisory_document_acquisition_failed:'部分廠商公告下載失敗'},
  parametersLocation:'執行參數由各 Profile 分別設定。', parametersAction:'查看參數設定方式',
  bundleRecipes:'Bundle Recipes', userRecipes:'使用者 Recipes', bundleNote:'隨 OpsFeast 提供的內建 Recipes，獨立於各 Profile。各 Profile 的啟用與參數仍由該 Profile 管理。', userNote:'此 Profile 的使用者 Recipes 與已註冊外部來源；不包含 Bundle Recipes。此處可唯讀檢閱目錄與中繼資料。',
  resultCauses:'主機結果與未完成項目', diagnosis:'結果診斷', ipv6Empty:'已查詢 VMkernel IPv6，未回報位址。', collectedValues:'本次採集結果', collectedColumns:['欄位','取得的值','採樣時間'], previousResults:'上一頁採集結果', nextResults:'下一頁採集結果', diagnosisClear:'沒有未完整取得的欄位，也沒有執行或保存問題。', diagnosisNoDetails:'沒有可顯示的診斷細節，請參考上方執行狀態。', missingFields:'未完整取得的欄位', commandIssues:'執行／保存問題', boundedDiagnosis:'此頁先顯示部分診斷項目；可載入更多（最多 50 組）。', gapColumns:['採集工作','未完成欄位','原因','來源時間'], reasons:{esxi_processor_capacity_not_applicable:'忽略（N/A）· Processor 裝置不適用容量欄位',esxi_virtualization_bare_metal:'忽略（N/A）· ESXi 裸機',esxi_virtualization_unconfirmed:'未確認 · ESXi 的執行環境證據不足',network_not_collected:'本次未採集',esxi_linux_load_not_applicable:'忽略（N/A）· ESXi 採用 metrics.esxi.cpu_load_ratio_* 欄位',esxi_load_normalized:'已查詢 ESXi 負載比值，單位與工作數不同',macos_metric_no_equivalent_source:'目前的 macOS 探測未提供可對應的指標',esxi_memory_semantics_differ:'ESXi 未提供同義的可用記憶體或 PSI 指標',esxi_inodes_not_collected:'本次未執行 ESXi inode 查詢',esxi_swap_pool_not_collected:'未採集 ESXi swap 容量（無已確認的同義來源）',storage_scope_incomplete:'部分儲存來源未能採集',unsupported_platform_or_probe:'此平台未支援或尚未提供此採集項目',ipv6_not_collected:'本次未採集 IPv6',value_not_reported:'來源未回報所需值',invalid_property_value:'回報值的格式或型別不正確',command_failed:'查詢命令失敗',parse_failed:'來源輸出解析失敗',permission_denied:'權限不足',timeout:'查詢逾時'},
  nav: {home:'總覽', hosts:'主機與群組', recipes:'Recipes', 'recipe-plate':'執行餐盤', work:'工作與通知', logs:'活動與紀錄', skills:'Skills 檢閱'},
  titles: {'/workspace':'工作空間總覽','/recipes':'Recipes','/recipe-plate':'執行餐盤','/recipes/data':'資料與成果','/retention':'資料與成果','/work':'工作與通知','/logs':'活動與紀錄','/skills':'Skills 檢閱','/learn':'教材與案例','/docs':'文件與契約','/operations':'操作工作台','/apps':'應用與呈現'},
  intros: {'/workspace':'查看目前管理環境與需要處理的工作。','/recipes':'瀏覽、搜尋與審閱 Recipes 及套餐。','/recipe-plate':'選擇主機、Recipes 與參數，檢閱計畫後執行。','/recipes/data':'查閱已保存的觀測摘要、來源與採樣時間。','/retention':'查閱已保存的觀測摘要、來源與採樣時間。','/work':'查閱此 Profile 已保存的待辦與通知。','/logs':'查閱 Recipe 執行與 Console 歷史紀錄。','/skills':'閱讀隨產品提供的完整 Skill 原文。列出來源不代表 Agent 已載入或使用。','/learn':'閱讀本機教材與案例原文。','/docs':'閱讀本機使用指南與資料契約原文。','/operations':'實際操作由你與 Agent 在對話中指定目標與授權，再開啟 Console。','/apps':'目前提供的內容應用與擴充方式。'},
  loading:'正在讀取…', failed:'資料讀取失敗，請重新載入。未將讀取失敗視為沒有資料。', unauthorized:'請先登入管理帳號。', login:'登入', empty:'目前沒有資料。', notFound:'找不到指定的項目。', partial:'部分來源未能讀取，以下僅列出可用資料。', type:'類型', everything:'全部', apply:'搜尋',
  profile:'Profile', noProfile:'尚未設定預設 Profile，請先選擇或建立管理環境。', profiles:'管理 Profiles', hostCount:'設定主機數', readAt:'讀取時間', observedAt:'觀測時間', timezone:'時間：Asia/Taipei（UTC+08:00）',
  shortcuts:'常用功能', hostGuide:'管理主機、群組、連線帳號與密碼。',
  notifications:'通知', todos:'待辦工作', summaryNote:'主機數為設定筆數，不表示主機目前在線。此頁僅讀取已保存資料。', more:'載入更多', all:'查看全部', search:'搜尋…', source:'來源', status:'狀態', unknown:'未知', reference:'Recipe 參照', version:'版本',
  catalogNote:'靜態契約檢查成功不代表主機適用、依賴已備妥或已授權執行。', recipeDetails:'中繼資料與驗證證據', sources:'Recipe 來源狀態',
  logsNote:'顯示此 Profile 的餐盤、獨立 Recipe 執行和 Console 歷史。', history:'開啟 Console 歷史', details:'檢閱資料', back:'回到清單', retentionNote:'此處顯示保存索引摘要。完整資料可由 CLI／Core Retention 介面查詢。',
  serviceNote:'此頁提供唯讀檢閱；更新待辦或通知可請 Agent 使用既有 Services 介面。問題追蹤服務尚未提供。',
  workColumns:['類型','標題','狀態','主機','更新時間'], retentionColumns:['觀測時間','主機','Recipe','類型','狀態'], logColumns:['時間','類型','摘要'], recipeColumns:['Recipe','版本','來源','檢查結果'],
  activityDateKinds:{all:'全部',plate:'餐盤',recipe:'Recipe',console:'Console'},
  states:{completed:'完成',completed_with_gaps:'完成但有缺漏',stopping:'停止中',stopped:'已停止',interrupted:'已中斷',streaming:'接收中',waiting:'等待回覆',answered:'已回覆',success:'成功',partial:'部分完成',failed:'失敗',skipped:'略過',unsupported:'不支援',unknown:'未知',running:'進行中',open:'待處理',in_progress:'處理中',blocked:'受阻',done:'完成',cancelled:'已取消',active:'有效',resolved:'已解除',notification:'通知',todo:'待辦',repository:'產品內建',profile:'Profile 自訂',console:'Console',recipe:'Recipe',available:'可用',absent:'尚未建立',disabled:'已停用',unavailable:'無法取得',info:'資訊',warning:'注意',error:'錯誤',critical:'嚴重',observation:'觀測',operation:'操作'},
  versions:'目前安裝版本', updateNote:'自動檢查新版與升級尚未提供。', notInstalled:'未安裝', libraryNote:'本機原文 · 唯讀', operationsNote:'此頁不會建立連線或執行命令。既有紀錄可從主機的 Console 紀錄或活動頁檢閱。',
  appsNote:'Vault 是目前內建的內容應用。由既有 Consumer 產生的文件保存在各 Profile 的 Vault；此頁不會重建內容。自訂 Web 應用註冊尚未提供。',
  links:{hosts:'主機與群組',recipes:'Recipes','recipe-plate':'執行餐盤',retention:'資料與成果',logs:'活動與紀錄',services:'通知與待辦服務指南',console:'互動 Console 指南',vault:'Vault 使用指南',appGuide:'內容與 Retention 指南'},
};
