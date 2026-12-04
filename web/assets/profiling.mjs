import c from './locales/profiling-zh-TW.mjs';
import {formatDateTime,formatNumber} from './i18n.mjs';

export function profilingUrl(profile, host_id, offset=0, collectionId=null) {
  return '/api/v1/hosts/retained-observations?'+new URLSearchParams({profile,host_id,offset:String(offset),
    ...(collectionId?{collection_id:collectionId}:{}),
  });
}

function collectionViewUrl(base,raw,collectionId) {
  return base+(raw?'&data=raw':'')+(collectionId?'&'+new URLSearchParams({collection_id:collectionId}):'');
}

export async function mountHostCollection(root,{profile,host_id,e,request,base,raw,selectedId}) {
  root.innerHTML = `<nav class="draft-tabs host-tabs" aria-label="${e(c.viewTabs)}">
    <label class="host-collection-selector">${e(c.collectionTime)}
      <select disabled><option>${e(c.loading)}</option></select>
    </label>
    <a href="${e(collectionViewUrl(base,false,selectedId))}"${raw?'':' aria-current="page"'} data-properties-tab>${e(c.propertiesTab)}</a>
    <a href="${e(collectionViewUrl(base,true,selectedId))}"${raw?' aria-current="page"':''} data-raw-tab>${e(c.rawTitle)}</a>
    <button type="button" class="button" data-clear-collections hidden>${e(c.clearCollections)}</button>
  </nav><p role="status" class="host-collection-status" data-collection-action-status></p>
  <div id="host-profiling-view"><p role="status">${e(c.loading)}</p></div>`;
  const select = root.querySelector('select');
  const content = root.querySelector('#host-profiling-view');
  try {
    const {items} = await request('/api/v1/profiling/collections?'+new URLSearchParams({profile,host_id}));
    const collectionId = selectedId || items[0]?.collection_id || null;
    const clear = root.querySelector('[data-clear-collections]');
    if (items.length && clear) {
      clear.hidden = false;
      clear.addEventListener('click',async()=>{
        clear.disabled = true;
        try {
          await openCollectionDeletion(root.ownerDocument,{profile,host_id,e,request,base,raw,items});
        } catch {
          root.querySelector('[data-collection-action-status]').textContent = c.unavailable;
        } finally {
          clear.disabled = false;
        }
      });
    }
    select.innerHTML = items.length ? items.map((item,index)=>
      `<option value="${e(item.collection_id)}">${e(formatDateTime(item.observed_at))}${index===0?` · ${e(c.latestCollection)}`:''}</option>`).join('')
      : `<option>${e(c.noCollections)}</option>`;
    select.disabled = !items.length;
    select.addEventListener('change',()=>window.location.assign(collectionViewUrl(base,raw,select.value)));
    if (selectedId && !items.some(item=>item.collection_id===selectedId)) {
      select.insertAdjacentHTML('afterbegin',`<option disabled selected>${e(c.collectionUnavailable)}</option>`);
      content.innerHTML = `<p role="status">${e(c.collectionUnavailable)}</p>`;
      return;
    }
    if (!collectionId) {
      content.innerHTML = `<p role="status">${e(c.noCollections)}</p>`;
      return;
    }
    select.value = collectionId;
    root.querySelector('[data-properties-tab]').href = collectionViewUrl(base,false,collectionId);
    root.querySelector('[data-raw-tab]').href = collectionViewUrl(base,true,collectionId);
    const mount = raw ? mountProfiling : mountHostProperties;
    await mount(content,{profile,host_id,e,request,collectionId});
  } catch (error) {
    content.innerHTML = `<p role="status">${e(error.status===401?c.login:c.unavailable)}</p>`;
  }
}

async function openCollectionDeletion(document,{profile,host_id,e,request,base,raw,items}) {
  const {w2popup} = await loadWidgets(document);
  const collectionLabel = item=>`${formatDateTime(item.observed_at)} · ${c.collectionRecordCount.replace('{count}',item.record_ids.length)}`;
  const list = items.map((item,index)=>`<label><input type="checkbox" value="${index}"> ${e(collectionLabel(item))}</label>`).join('');
  const buttons = (primary,secondary)=>`<div class="host-collection-actions">
    <button type="button" class="button" data-back>${e(secondary)}</button>
    <button type="button" class="button" data-continue>${e(primary)}</button>
  </div>`;
  w2popup.open({
    title:e(c.clearCollections),width:560,height:450,modal:true,showClose:false,keyboard:false,
    body:'<section class="host-collection-delete"></section>',
  }).then(()=>{
    const body = document.querySelector('.host-collection-delete');
    if (!body) return;
    const checked = new Set();
    function choose() {
      body.innerHTML = `<p>${e(c.selectCollections)}</p><div class="host-collection-checklist">${list}</div>`
        +buttons(c.reviewDelete,c.cancelDelete);
      const next = body.querySelector('[data-continue]');
      for (const input of body.querySelectorAll('input')) {
        input.checked = checked.has(Number(input.value));
        input.addEventListener('change',()=>{
          const index = Number(input.value);
          if (input.checked) checked.add(index);
          else checked.delete(index);
          next.disabled = !checked.size;
        });
      }
      next.disabled = !checked.size;
      next.onclick = confirmSelection;
      body.querySelector('[data-back]').onclick = ()=>w2popup.close();
      body.querySelector('input')?.focus();
    }
    function confirmSelection() {
      const selected = items.filter((item,index)=>checked.has(index));
      body.innerHTML = `<p>${e(c.confirmDeletion)}</p><ul class="host-collection-checklist">${selected.map(item=>
        `<li>${e(collectionLabel(item))}</li>`).join('')}</ul><p role="status"></p>`
        +buttons(c.confirmDelete,c.backToSelection);
      const next = body.querySelector('[data-continue]');
      const back = body.querySelector('[data-back]');
      const status = body.querySelector('[role="status"]');
      back.onclick = choose;
      back.focus();
      next.onclick = async()=>{
        next.disabled = back.disabled = true;
        status.textContent = c.deletingCollections;
        try {
          const selection = Object.fromEntries(selected.map(item=>[item.collection_id,item.record_ids]));
          const result = await request('/api/v1/profiling/collections/delete?'+new URLSearchParams({profile,host_id}),{
            method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({confirmed:true,collections:selection}),
          });
          if (result.status==='deleted' && !result.projection_repair_needed && !result.content_update_failed) {
            window.location.assign(collectionViewUrl(base,raw,null));
            return;
          }
          status.textContent = result.status==='failed' ? c.deleteFailed
            : c.deleteIncomplete.replace('{count}',result.records.length);
        } catch (error) {
          status.textContent = c.deleteErrors[error.code] || c.deleteUnverified;
        }
        back.textContent = c.reloadCollections;
        back.disabled = false;
        back.onclick = ()=>window.location.assign(collectionViewUrl(base,raw,null));
      };
    }
    choose();
  });
}

function latestBySource(evidence, provider) {
  const latest = new Map();
  for (const source of evidence) {
    // Overview and its split inventory recipes describe the same catalog properties.
    const reference = provider === 'system-inventory' ? null : source.recipe_reference;
    const key = JSON.stringify([source.namespace,reference,source.instance]);
    const previous = latest.get(key);
    const time = Date.parse(source.observed_at);
    const priorTime = Date.parse(previous?.observed_at);
    if (!previous || time > priorTime || (!Number.isFinite(priorTime) && Number.isFinite(time))
        || (time === priorTime && source.observed_at > previous.observed_at)) {
      latest.set(key,source);
    }
  }
  return [...latest.values()];
}

const deviceGroups = [
  {id:'block',prefixes:['storage.block_devices.']},
  {id:'mount',prefixes:['storage.filesystems.','storage.inodes.']},
  {id:'interface',prefixes:['network.interfaces.','network.ipv4.','network.ipv6.']},
];

const jsonTokens = /"(?:\\[\s\S]|[^"\\])*"?|[{}\[\],:]|[^\s{}\[\],:"]+/g;

function indentJsonPreview(raw) {
  // Work on tokens so a clipped value and integers beyond JS precision keep their original text.
  const tokens = raw.match(jsonTokens) || [];
  let depth = 0;
  let previous = '';
  let formatted = '';
  for (const token of tokens) {
    const closing = token === '}' || token === ']';
    const afterOpening = previous === '{' || previous === '[';
    if (closing) depth = Math.max(0,depth-1);
    if (previous === ',' || (closing && !afterOpening) || (afterOpening && !closing)) {
      formatted += '\n' + '  '.repeat(depth);
    } else if (previous === ':') {
      formatted += ' ';
    }
    formatted += token;
    if (token === '{' || token === '[') depth += 1;
    previous = token;
  }
  return formatted;
}

function jsonMembers(raw) {
  const members = [];
  let depth = 0;
  let start = 0;
  for (const {0:token,index} of raw.matchAll(jsonTokens)) {
    if (token==='{' || token==='[') {
      if (++depth===1) start = index+1;
    } else if (depth===1 && [',','}',']'].includes(token)) {
      const member = raw.slice(start,index).trim();
      if (member) members.push(member);
      if (token!==',') break;
      start = index+1;
    } else if (token==='}' || token===']') {
      depth--;
    }
  }
  return members;
}

export function listPreview(raw) {
  function cell(raw) {
    if (raw==='null') return null;
    return raw.startsWith('"') ? JSON.parse(raw) : raw;
  }
  return jsonMembers(raw).map(member=>{
    if (!member.startsWith('{') || member==='{}') return {value:cell(member)};
    return Object.fromEntries(jsonMembers(member).map(field=>{
      const keyEnd = field.match(jsonTokens)[0].length;
      const key = JSON.parse(field.slice(0,keyEnd));
      const value = field.slice(field.indexOf(':',keyEnd)+1).trim();
      return [key,cell(value)];
    }));
  });
}

const routeColumns = {
  destination:'目的地', gateway:'閘道', flags:'旗標', interface:'介面', netmask:'網路遮罩',
  family:'位址類型', stack:'TCP/IP stack', expire:'到期', protocol:'協定', scope:'範圍',
  source:'來源', metric:'優先值', table:'路由表', refs:'參照數', use:'使用次數', mtu:'MTU',
  type:'類型', entry:'其他路由資料',
};

export function routeTableRows(rows) {
  const result = [];
  let family;
  let bsdColumns;
  const linuxKeys = {via:'gateway',dev:'interface',proto:'protocol',scope:'scope',src:'source',metric:'metric',table:'table'};
  for (const row of rows) {
    if (typeof row.entries==='string' && row.stack) {
      result.push(...routeTableRows(listPreview(row.entries)).map(entry=>({...entry,stack:row.stack,family:row.family})));
      continue;
    }
    if (typeof row.entry !== 'string') {
      const {network,dst,dev,prefsrc,protocol,...rest} = row;
      result.push({...rest,destination:network ?? dst ?? row.destination ?? 'default',
        interface:dev ?? row.interface,source:prefsrc ?? row.source,protocol});
      continue;
    }
    const line = row.entry.trim();
    if (!line || line==='Routing tables') continue;
    if (line==='Internet:' || line==='Internet6:') {
      family = line==='Internet:' ? 'IPv4' : 'IPv6';
      bsdColumns = undefined;
      continue;
    }
    const tokens = line.split(/\s+/);
    if (tokens[0]==='Destination' && tokens[1]==='Gateway') {
      bsdColumns = tokens.map(token=>token==='Netif'?'interface':token.toLowerCase());
      continue;
    }
    if (bsdColumns && tokens.length>=3 && tokens.length<=bsdColumns.length) {
      const route = Object.fromEntries(tokens.map((value,index)=>[bsdColumns[index],value]));
      result.push(family ? {...route,family} : route);
      continue;
    }
    if (!tokens.includes('nexthop') && tokens.some(token=>Object.hasOwn(linuxKeys,token))) {
      // Linux text routes can start with a type such as local or broadcast.
      const route = {destination:tokens[0]};
      if (['local','broadcast','unicast','multicast','anycast','unreachable','blackhole','prohibit','throw','nat']
          .includes(tokens[0])) Object.assign(route,{type:tokens[0],destination:tokens[1]});
      for (const [index,token] of tokens.entries()) {
        if (Object.hasOwn(linuxKeys,token) && tokens[index+1]) route[linuxKeys[token]] = tokens[index+1];
      }
      result.push(route);
      continue;
    }
    result.push({entry:line});
  }
  return result;
}

export function endpointTableRows(rows) {
  return rows.flatMap(({recv_queue,send_queue,state,entries,...endpoint})=>{
    if (typeof entries==='string' && endpoint.stack) {
      return endpointTableRows(listPreview(entries)).map(row=>({...row,stack:endpoint.stack}));
    }
    return Object.keys(endpoint).length ? [endpoint] : [];
  });
}

function renderValue(sample,e,savedList) {
  const raw = sample.value_preview;
  if (/^\s*[\[{]/.test(raw)) {
    const summary = sample.value_truncated ? c.valuePreview : c.value;
    const list = /^\s*\[/.test(raw) && (savedList || ((sample.value_truncated || raw.length>100) && listPreview(raw).length));
    const saved = savedList ? ` data-saved-list="${e(JSON.stringify(savedList))}"` : '';
    const grid = list ? `<div class="host-list-grid" data-list-preview="${e(raw)}"${saved} aria-label="${e(c.listPreview)}" hidden></div>` : '';
    return `<details><summary>${e(summary)}</summary>${grid}<pre class="result-sample-value host-json-preview"><code>${e(indentJsonPreview(raw))}</code></pre>
      ${sample.value_truncated?`<small class="field-hint" data-clipped-preview>${e(c.previewTruncated)}</small>`:''}</details>`;
  }
  if (sample.value_truncated || raw.length > 100) {
    return `<details><summary>${e(c.value)}${sample.value_truncated?'（預覽）':''}</summary><code class="result-sample-value">${e(raw)}${sample.value_truncated?'…':''}</code></details>`;
  }
  const value = raw.startsWith('"') && raw !== '""' ? JSON.parse(raw) : raw;
  return `<code class="result-sample-value">${e(value)}</code>`;
}

function renderDnsServers(sample,e) {
  const raw = sample.value_preview;
  if (!/^\s*\[/.test(raw)) return renderValue(sample,e);
  const entries = jsonMembers(raw).map(member=>JSON.parse(member));
  const addresses = servers=>servers.map(server=>typeof server==='string'?server:server?.address)
    .filter(address=>typeof address==='string' && address)
    .map(address=>`<code>${e(address)}</code>`).join('、');
  const direct = addresses(entries);
  const scoped = entries.filter(entry=>typeof entry?.stack==='string' && Array.isArray(entry.entries))
    .map(({stack,entries})=>`<div><small>${e(stack)}</small> ${addresses(entries)||e(c.noDnsServers)}</div>`).join('');
  if (sample.value_truncated) {
    return direct+scoped+`<div><small class="field-hint">${e(c.previewTruncated)}</small></div>`;
  }
  return direct+scoped || e(c.noDnsServers);
}

function metadataTooltip(label,description,e) {
  const text = e(description);
  return `<span class="host-property-hint" tabindex="0" data-profile-tooltip="metadata" data-profile-tip-text="${text}" aria-description="${text}" title="${text}">${e(label)}</span>`;
}

function propertyLabel(item,e) {
  const path = item.property_id;
  const label = Object.hasOwn(c.propertyLabels,path) ? c.propertyLabels[path] : path.split('.').at(-1).replaceAll('_',' ');
  return metadataTooltip(label,item.unit?`${path} · ${item.unit}`:path,e);
}

function readableValue(sample,unit,path,e) {
  const raw = sample.value_preview;
  if (sample.value_truncated) return '';
  if (path==='system.boot_time' && raw.startsWith('"')) {
    const stamp = JSON.parse(raw);
    if (Number.isFinite(Date.parse(stamp))) return metadataTooltip(formatDateTime(stamp),stamp,e);
  }
  if (!/^-?\d+(?:\.\d+)?(?:e[+-]?\d+)?$/i.test(raw)) return '';
  const number = Number(raw);
  if (!Number.isFinite(number)) return '';
  let label;
  if (unit==='seconds' && number>=0) {
    let remaining = Math.floor(number);
    const parts = c.durationUnits.map(([size,suffix])=>{
      const count = Math.floor(remaining/size);
      remaining %= size;
      return count || size===1 ? `${formatNumber(count)} ${suffix}` : '';
    });
    label = parts.filter(Boolean).join(' ');
  } else if (unit==='bytes' || unit==='megabytes') {
    let size = number;
    let index = unit==='bytes'?0:2;
    const units = ['B','KB','MB','GB','TB','PB','EB'];
    while (Math.abs(size)>=1000 && index<units.length-1) {
      size /= 1000;
      index++;
    }
    label = `${formatNumber(size,undefined,{maximumFractionDigits:2})} ${units[index]}`;
  } else if (unit==='percent' || unit==='%') {
    label = `${raw}%`;
  }
  return label ? metadataTooltip(label,`${raw} ${unit}`,e) : '';
}

function groupDeviceSamples(entries) {
  const mountSources = new Map();
  for (const {group,source,sample} of entries) {
    const {mountpoint,source:device} = sample.keys || {};
    if (group.id !== 'mount' || !mountpoint || !device) continue;
    const key = JSON.stringify([source.namespace,mountpoint]);
    if (!mountSources.has(key)) mountSources.set(key,new Set());
    mountSources.get(key).add(device);
  }

  const devices = new Map();
  for (const {group,item,source,sample} of entries) {
    const keys = sample.keys || {};
    const name = group.id==='mount' ? keys.mountpoint || keys.name : keys.name;
    if (!name) continue;
    const sources = mountSources.get(JSON.stringify([source.namespace,name]));
    const deviceSource = keys.source || (sources?.size===1 ? [...sources][0] : '');
    const id = JSON.stringify([group.id,source.namespace,name,deviceSource]);
    if (!devices.has(id)) devices.set(id,{group:group.id,name,deviceSource,namespace:source.namespace,fields:new Map()});
    const fields = devices.get(id).fields;
    if (!fields.has(item.property_id)) fields.set(item.property_id,{values:new Map()});
    const address = item.property_id.endsWith('.prefix_length') ? keys.address : '';
    const key = JSON.stringify([address,sample.status,sample.reason_code,sample.value_preview,sample.value_truncated]);
    fields.get(item.property_id).values.set(key,{address,sample});
  }
  return [...devices.values()].sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));
}

function renderDeviceValues(field,e,unit='') {
  return [...field.values.values()].map(({address,sample})=>{
    const unavailable = sample.reason_code==='esxi_processor_capacity_not_applicable'
      ? c.processorCapacityNA : c.propertyStates.unavailable;
    const value = sample.status==='success'
      ? readableValue(sample,unit,null,e) || renderValue(sample,e)+(unit?` <small>${e(unit)}</small>`:'')
      : e(unavailable);
    return `<div>${address?`<small>${e(address)} · </small>`:''}${value}</div>`;
  }).join('');
}

const storageColumns = {
  block:[
    ['storage.block_devices.type'],['storage.block_devices.size','bytes'],['storage.block_devices.fstype'],
    ['storage.block_devices.model'],['storage.block_devices.mountpoint'],
  ],
  mount:[
    ['storage.filesystems.source'],
    ['storage.filesystems.total_bytes','bytes','storage.filesystems.total_megabytes'],
    ['storage.filesystems.used_bytes','bytes','storage.filesystems.used_megabytes'],
    ['storage.filesystems.available_bytes','bytes','storage.filesystems.available_megabytes'],
    ['storage.filesystems.used_percent','percent'],
    ['storage.inodes.total'],['storage.inodes.used'],['storage.inodes.available'],
  ],
};

function renderStorageTable(group,devices,e) {
  const columns = storageColumns[group.id].filter(([path,,alternate])=>
    path==='storage.filesystems.source' || devices.some(({fields})=>fields.has(path) || fields.has(alternate)));
  const rowLabel = group.id==='mount' ? 'storage.filesystems.mountpoint' : 'storage.block_devices.name';
  const namespaces = new Set(devices.map(device=>device.namespace));
  const numericClass = (path,unit)=>unit || path.startsWith('storage.inodes.') ? ' class="host-storage-number"' : '';
  const headers = columns.map(([path,unit,alternate])=>{
    const metadata = [path,unit,alternate,alternate?'megabytes':null].filter(Boolean).join(' · ');
    return `<th scope="col"${numericClass(path,unit)}>${metadataTooltip(c.propertyLabels[path],metadata,e)}</th>`;
  }).join('');
  const rows = devices.map(({name,deviceSource,namespace,fields})=>{
    const cells = columns.map(([path,unit,alternate])=>{
      const field = fields.get(path);
      const alternative = fields.get(alternate);
      const useAlternate = alternative && ![...(field?.values.values()||[])].some(({sample})=>sample.status==='success');
      let value = '—';
      if (path==='storage.filesystems.source' && deviceSource) value = `<code>${e(deviceSource)}</code>`;
      else if (useAlternate) value = renderDeviceValues(alternative,e,'megabytes');
      else if (field) value = renderDeviceValues(field,e,unit);
      return `<td${numericClass(path,unit)}>${value}</td>`;
    }).join('');
    return `<tr><th scope="row"><code>${e(name)}</code>${namespaces.size>1?`<br><small>${e(namespace)}</small>`:''}</th>${cells}</tr>`;
  }).join('');
  return renderDeviceTable(c.deviceGroups[group.id],c.propertyLabels[rowLabel],headers,rows,e);
}

function renderDeviceTable(title,rowLabel,headers,rows,e) {
  return `<div class="host-device-scroll" role="region" aria-label="${e(title)}" tabindex="0"><table class="host-device-table" aria-label="${e(title)}">
    <thead><tr><th scope="col">${e(rowLabel)}</th>${headers}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

function renderAddresses(fields,e) {
  const addresses = new Map();
  for (const family of ['network.ipv4','network.ipv6','network.interfaces']) {
    for (const {sample} of fields.get(family+'.address')?.values.values() || []) {
      if (sample.status !== 'success' || sample.value_truncated) continue;
      const ip = JSON.parse(sample.value_preview);
      if (ip && !addresses.has(ip)) addresses.set(ip,undefined);
    }
    for (const {address,sample} of fields.get(family+'.prefix_length')?.values.values() || []) {
      if (!address || sample.status !== 'success' || addresses.get(address) !== undefined) continue;
      // A keyed prefix is itself evidence of the address. Family-specific data takes precedence.
      addresses.set(address,JSON.parse(sample.value_preview));
    }
  }
  return [...addresses].map(([address,prefix])=>
    `<div><code>${e(prefix===undefined?address:`${address}/${prefix}`)}</code></div>`).join('') || '—';
}

function tooltipButton(key,e) {
  const description = e(c.interfaceTooltips[key]);
  return ` <button type="button" class="host-tooltip-button" data-profile-tooltip="${key}" aria-label="${description}" title="${description}">?</button>`;
}

function renderInterfaceTable(group,devices,e) {
  const columns = ['mac','state','mtu','kind'];
  const headings = columns.map(key=>
    `<th scope="col">${e(c.propertyLabels['network.interfaces.'+key])}${key==='mtu'?tooltipButton(key,e):''}</th>`).join('');
  const headers = headings+`<th scope="col">${e(c.ipAddresses)}${tooltipButton('address',e)}</th>`;
  const namespaces = new Set(devices.map(device=>device.namespace));
  const rows = devices.map(({name,namespace,fields})=>{
    const values = columns.map(key=>{
      const field = fields.get('network.interfaces.'+key);
      return `<td>${field?renderDeviceValues(field,e,key==='mtu'?'B':''):'—'}</td>`;
    }).join('');
    return `<tr><th scope="row"><code>${e(name)}</code>${namespaces.size>1?`<br><small>${e(namespace)}</small>`:''}</th>
      ${values}<td>${renderAddresses(fields,e)}</td></tr>`;
  }).join('');
  return renderDeviceTable(c.deviceGroups[group.id],c.propertyLabels['network.interfaces.name'],headers,rows,e);
}

function renderDevices(group,devices,truncated,e) {
  const heading = `<h3>${e(c.deviceGroups[group.id])}</h3>${truncated?`<p class="field-hint">${e(c.moreSamples)}</p>`:''}`;
  return heading+(group.id==='interface'?renderInterfaceTable(group,devices,e):renderStorageTable(group,devices,e));
}

export function renderHostProperties(domains,items,e) {
  const byDomain = new Map(domains.map(domain=>[domain.id,[]]));
  for (const item of items) {
    if (item.property_id==='processes.snapshot' || item.property_id.startsWith('metrics.')
        || item.property_id.startsWith('sensors.')) continue;
    if (item.evidence.length) byDomain.get(item.domain)?.push(item);
  }
  const sections = [];
  for (const domain of domains) {
    const properties = byDomain.get(domain.id);
    if (!properties.length) continue;
    const deviceEntries = [];
    const truncatedGroups = new Set();
    const rows = properties.map(item=>{
      const sources = latestBySource(item.evidence,item.provider_id);
      const group = deviceGroups.find(group=>group.prefixes.some(prefix=>item.property_id.startsWith(prefix)));
      return sources.map(source=>{
        let samples = source.samples;
        if (group) {
          const keyed = samples.filter(sample=>sample.keys?.name || (group.id==='mount' && sample.keys?.mountpoint));
          for (const sample of keyed) deviceEntries.push({group,item,source,sample});
          if (keyed.length && source.samples_truncated) truncatedGroups.add(group.id);
          samples = samples.filter(sample=>!keyed.includes(sample));
          if (keyed.length && !samples.length) return '';
        }
        samples = samples.filter(sample=>sample.status==='success');
        const values = samples.map(sample=>{
          const keys = Object.entries(sample.keys||{}).map(([key,value])=>`${key}=${value}`).join(' · ');
          const savedList = ['software.packages','network.routes','network.listening_endpoints','services.services'].includes(item.property_id) && {
            property:item.property_id,recordId:source.record_id,recipe:source.recipe_reference,
            sourceId:sample.source_id,observedAt:sample.observed_at,
          };
          const value = item.property_id==='network.dns_servers' ? renderDnsServers(sample,e)
            : readableValue(sample,item.unit,item.property_id,e) || renderValue(sample,e,savedList);
          return `<div>${keys?`<small>${e(keys)}</small> `:''}${value}</div>`;
        }).join('');
        const state = c.propertyStates[source.state];
        const name = sources.length>1 && source.instance?`<br><small>${e(source.instance)}</small>`:'';
        return `<tr><th scope="row">${propertyLabel(item,e)}${name}</th>
          <td>${values}${state?`<small class="field-hint">${e(state)}</small>`:''}${source.samples_truncated?`<small class="field-hint"> ${e(c.moreSamples)}</small>`:''}</td></tr>`;
      }).join('');
    }).join('');
    const devices = groupDeviceSamples(deviceEntries);
    const groups = deviceGroups.map(group=>{
      const members = devices.filter(device=>device.group===group.id);
      return members.length ? renderDevices(group,members,truncatedGroups.has(group.id),e) : '';
    }).join('');
    sections.push(`<details class="panel host-property-group"${sections.length?'':' open'}>
      <summary>${e(c.propertyDomains[domain.id]||domain.title)}</summary>
      ${groups}${rows?`<table class="host-table"><thead><tr><th scope="col">${e(c.field)}</th><th scope="col">${e(c.value)}</th></tr></thead><tbody>${rows}</tbody></table>`:''}
    </details>`);
  }
  return sections.join('')||`<p role="status">${e(c.emptyProperties)}</p>`;
}

export async function mountHostProperties(root,{profile,host_id,e,request,collectionId}) {
  root.innerHTML=`<h2>${e(c.title)}</h2><p>${e(c.propertiesIntro)}</p><div data-host-properties><p role="status">${e(c.loading)}</p></div>`;
  const content = root.querySelector('[data-host-properties]');
  try {
    let offset = 0;
    const items = [];
    let domains;
    while (offset!==null) {
      const page = await request('/api/v1/profiling/host?'+new URLSearchParams({
        profile,host_id,limit:'250',offset:String(offset),all_samples:'true',
        ...(collectionId?{collection_id:collectionId}:{}),
      }));
      domains ??= page.domains;
      items.push(...page.items);
      offset = page.next_offset;
    }
    content.innerHTML = renderHostProperties(domains,items,e);
    mountPropertyTooltips(content,e).catch(()=>{}); // Native title remains available if W2UI fails to load.
    mountListPreviews(content,{e,request,profile,host_id,collectionId});
  } catch (error) {
    content.innerHTML = `<p role="status">${e(error.status===401?c.login:c.unavailable)}</p>`;
  }
}

export function recipeTree(items, escape) {
  const nodes = [], recipes = new Map(), folders = new Map();
  for (const [index, item] of items.entries()) {
    const directories = item.recipe_reference.split('/').slice(0,-1);
    let children = nodes, path = '';
    for (const directory of directories) {
      path += directory + '/';
      if (!folders.has(path)) {
        const folder = {id:'folder-'+folders.size,text:escape(directory),
          icon:'w2ui-icon icon-folder',expanded:true,nodes:[]};
        folders.set(path,folder);
        children.push(folder);
      }
      children = folders.get(path).nodes;
    }
    const id = 'recipe-'+index;
    children.push({id,text:escape(item.title),
      icon:'w2ui-icon icon-page w2ui-icon-check'});
    recipes.set(id,item);
  }
  return {nodes,recipes};
}

export function retentionRows(data, keyword='', prefix='') {
  const query = keyword.trim().toLowerCase();
  let sequence = 0;
  function rows(entries, keepContext, topLevel=false) {
    const fields = entries.map(([key, field])=>{
      const container = field !== null && typeof field === 'object';
      const hit = Boolean(query) && (key.toLowerCase().includes(query) ||
        (!container && String(field).toLowerCase().includes(query)));
      return {key,field,container,hit};
    });
    const keepSiblings = keepContext || (!topLevel && fields.some(field=>field.hit && !field.container));
    const result = [];
    for (const {key,field,container,hit} of fields) {
      const index = ++sequence;
      const recid = prefix ? prefix+'-'+index : index;
      const nested = container ? Object.entries(field) : [];
      const children = container ? rows(nested,keepSiblings || hit) : [];
      const matched = hit || children.some(child=>child.matched);
      const value = container
        ? (Array.isArray(field) ? `[${nested.length}]` : `{${nested.length}}`)
        : JSON.stringify(field);
      if (!query || keepSiblings || matched) {
        result.push({recid,key,value,container,matched,w2ui:{children}});
      }
    }
    return result;
  }
  return rows(Object.entries(data),false,true);
}

function observationText(item) {
  return `${c.observedAt} ${formatDateTime(item.observed_at)} · ${c.record} ${item.record_id}`;
}

async function afterPaint() {
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
}

const widgetLoads = new WeakMap();

export function loadWidgets(document) {
  if (!widgetLoads.has(document)) {
    widgetLoads.set(document,importWidgets(document).catch(error=>{
      widgetLoads.delete(document);
      throw error;
    }));
  }
  return widgetLoads.get(document);
}

async function importWidgets(document) {
  const stylesheet = document.createElement('link');
  stylesheet.rel = 'stylesheet';
  stylesheet.href = new URL('./profiling.css',import.meta.url);
  const ready = new Promise((resolve,reject) => {
    stylesheet.onload = resolve;
    stylesheet.onerror = reject;
  });
  document.head.append(stylesheet);
  try {
    const [widgets] = await Promise.all([import('./vendor/w2ui/w2ui-2.0.es6.min.mjs'),ready]);
    return widgets;
  } catch (error) {
    stylesheet.remove();
    throw error;
  }
}

let listGridSequence = 0;

async function readSavedList(request,profile,host_id,reference,collectionId) {
  let offset = 0;
  while (offset!==null) {
    const page = await request(profilingUrl(profile,host_id,offset,collectionId));
    const record = page.items.find(item=>item.recipe_reference===reference.recipe);
    if (record) {
      if (record.record_id!==reference.recordId) return null;
      const sample = record.data.groups?.flatMap(group=>group.samples).find(sample=>
        sample.property===reference.property && sample.status==='success'
        && sample.source_id===reference.sourceId && sample.observed_at===reference.observedAt);
      return Array.isArray(sample?.value) ? sample.value : null;
    }
    offset = page.next_offset;
  }
  return null;
}

function mountListPreviews(content,{e,request,profile,host_id,collectionId}) {
  for (const box of content.querySelectorAll('[data-list-preview]')) {
    const details = box.closest('details');
    const fallback = box.nextElementSibling;
    let grid;
    let loading = false;
    details.addEventListener('toggle',async()=>{
      if (!details.open || loading) return;
      if (grid) {
        grid.resize();
        return;
      }
      loading = true;
      try {
        const {w2grid} = await loadWidgets(content.ownerDocument);
        if (!details.open || !box.isConnected) return;
        const saved = box.dataset.savedList && JSON.parse(box.dataset.savedList);
        const clipped = details.querySelector('[data-clipped-preview]');
        const full = saved?.recordId && clipped && await readSavedList(request,profile,host_id,saved,collectionId).catch(()=>null);
        if (!details.open || !box.isConnected) return;
        const isRoutes = saved?.property==='network.routes';
        const isPackages = saved?.property==='software.packages';
        const isEndpoints = saved?.property==='network.listening_endpoints';
        const isServices = saved?.property==='services.services';
        const entries = listPreview(full ? JSON.stringify(full) : box.dataset.listPreview);
        const rows = isRoutes ? routeTableRows(entries) : isEndpoints ? endpointTableRows(entries) : entries;
        if (!rows.length) {
          if ((isRoutes || isEndpoints || isServices) && (full || !clipped)) {
            fallback.textContent = isRoutes ? c.noRoutes : isEndpoints ? c.noEndpoints : c.noServices;
            if (clipped) clipped.hidden = true;
            details.querySelector('summary').textContent = c.savedListCount.replace('{count}','0');
          }
          return;
        }
        const receiptList = isPackages && (!clipped || full) && rows.every(row=>row.kind==='installer-receipt');
        const fields = isRoutes
          ? Object.keys(routeColumns).filter(key=>rows.some(row=>row[key]!=null))
          : [...new Set(rows.flatMap(row=>Object.keys(row)))].filter(key=>!receiptList || key!=='kind');
        if ((isPackages || isServices) && fields.includes('name')) fields.unshift(...fields.splice(fields.indexOf('name'),1));
        const columns = fields.map((key,index)=>{
          const field = 'column'+index;
          const label = (isRoutes ? routeColumns[key] : Object.hasOwn(c.listColumns,key) && c.listColumns[key]) || key;
          const size = (isPackages || isServices) && fields.includes('name') && fields.length>1 && fields.length<=3
            ? (key==='name'?'60%':`${40/(fields.length-1)}%`) : `${100/fields.length}%`;
          return {field,text:e(label),size,min:104,sortable:true,sortMode:'natural',
            render:row=>{
              const raw = row[field];
              const value = e(isPackages && key==='kind' && raw==='installer-receipt'
                ? c.installerReceipt : raw ?? '—');
              return `<span title="${value}">${value}</span>`;
            }};
        });
        const records = rows.map((row,index)=>Object.fromEntries([
          ['recid',index+1],...fields.map((key,column)=>['column'+column,Object.hasOwn(row,key)?row[key]:null]),
        ]));
        grid = new w2grid({name:'hostPropertyList'+ ++listGridSequence,fixedBody:true,columns,records});
        fallback.hidden = true;
        box.hidden = false;
        grid.render(box);
        if (receiptList) {
          const label = content.ownerDocument.createElement('p');
          label.className = 'field-hint';
          label.textContent = c.installerReceiptList;
          box.before(label);
        }
        if (full) {
          clipped.hidden = true;
          details.querySelector('summary').textContent = c.savedListCount.replace('{count}',String(rows.length));
        }
      } catch {
        grid?.destroy();
        grid = undefined;
        box.hidden = true;
        fallback.hidden = false;
      } finally {
        loading = false;
      }
    });
  }
}

async function mountPropertyTooltips(content,e) {
  const buttons = content.querySelectorAll('[data-profile-tooltip]');
  if (!buttons.length) return;
  const {w2tooltip} = await loadWidgets(content.ownerDocument);
  for (const [index,button] of buttons.entries()) {
    const key = button.dataset.profileTooltip;
    const name = 'host-property-'+index;
    const description = button.dataset.profileTipText ?? c.interfaceTooltips[key];
    const show = ()=>w2tooltip.show({
      name,anchor:button,html:e(description),position:'bottom|top',
      maxWidth:280,hideOn:['doc-click','focus-change'],
    });
    const hide = ()=>w2tooltip.hide(name);
    button.addEventListener('mouseenter',show);
    button.addEventListener('focus',show);
    button.addEventListener('mouseleave',()=>{ if (button.ownerDocument.activeElement!==button) hide(); });
    button.addEventListener('blur',hide);
    button.addEventListener('click',event=>{event.stopPropagation(); show();});
    button.addEventListener('keydown',event=>{if (event.key==='Escape') hide();});
    button.removeAttribute('title');
  }
}

export async function mountProfiling(root,{profile,host_id,e,request,collectionId}) {
  root.innerHTML=`<h2>${e(c.rawTitle)}</h2><p>${e(c.intro)}</p>
    <form id="profiling-search-form" class="profiling-filter">
      <label>${e(c.filter)}
        <input id="profiling-filter" type="search" placeholder="${e(c.filterPlaceholder)}"
          aria-controls="profiling-content" autocomplete="off" disabled>
      </label>
      <button id="profiling-search" type="submit" class="button" disabled>${e(c.search)}</button>
    </form>
    <p id="profiling-status" role="status"></p>
    <div id="profiling-content" class="profiling-browser" hidden>
      <section class="profiling-tree-pane" aria-label="${e(c.recipes)}">
        <div id="profiling-tree" class="profiling-tree"></div>
        <button id="profiling-more" type="button" class="button" hidden>${e(c.more)}</button>
      </section>
      <section class="profiling-record">
        <div id="profiling-grid" class="profiling-grid" aria-label="${e(c.fields)}"></div>
        <p id="profiling-no-matches" class="field-hint" role="status" hidden>${e(c.noMatches)}</p>
        <p id="profiling-observation" class="profiling-observation field-hint"></p>
        <pre id="profiling-value" class="log-content profiling-value" hidden></pre>
      </section>
    </div>
    <button id="profiling-retry" type="button" class="button" hidden>${e(c.retry)}</button>`;
  const content=root.querySelector('#profiling-content'), status=root.querySelector('#profiling-status');
  const more=root.querySelector('#profiling-more'), retry=root.querySelector('#profiling-retry');
  const filter=root.querySelector('#profiling-filter'), treeBox=root.querySelector('#profiling-tree');
  const gridBox=root.querySelector('#profiling-grid');
  const searchButton=root.querySelector('#profiling-search');
  const noMatches=root.querySelector('#profiling-no-matches');
  const observation=root.querySelector('#profiling-observation'), fullValue=root.querySelector('#profiling-value');

  let items=[], nextOffset=0, busy=false, sidebar, grid, widgets, recipes, selectedItem, rootRows=[], query='';
  let results = new Map(), allRowsExpanded = false;

  function showRows(rows) {
    fullValue.hidden = true;
    rootRows = rows;
    grid.clear(true);
    grid.add(rootRows);
    if (rootRows.length && (allRowsExpanded || query)) {
      expandRows(rootRows,!allRowsExpanded);
      grid.refresh();
    }
  }

  function selectRecipe(id) {
    const item = recipes.get(id);
    if (query) {
      const {recid} = results.get(item);
      grid.selectNone();
      grid.select(recid);
      gridBox.querySelector(`tr[recid="${recid}"]`)?.scrollIntoView({block:'nearest'});
      return;
    }
    selectedItem = item;
    observation.textContent = observationText(item);
    showRows(retentionRows(item.data));
  }

  function expandRows(rows, matchesOnly=false) {
    for (const row of rows) {
      if (!row.w2ui.children.length || (matchesOnly && !row.matched)) continue;
      grid.expand(row.recid,true);
      expandRows(row.w2ui.children,matchesOnly);
    }
  }

  function updateWidgets(nextItems, refreshSelection=false) {
    results = new Map();
    if (query) {
      for (const [index,item] of nextItems.entries()) {
        const recid = 'result-'+index;
        const children = retentionRows(item.data,query,recid);
        if (children.length) {
          results.set(item,{recid,key:item.recipe_reference,value:observationText(item),
            matched:true,w2ui:{children}});
        }
      }
    }
    const visibleItems = query ? [...results.keys()] : nextItems;
    const tree = recipeTree(visibleItems,e);
    recipes = tree.recipes;
    const selected = [...recipes].find(([,item])=>item===selectedItem)?.[0] ?? recipes.keys().next().value;
    if (sidebar) {
      sidebar.unselect(sidebar.selected);
      sidebar.remove(...sidebar.nodes.map(node=>node.id));
      sidebar.add(tree.nodes);
    } else {
      content.hidden = false;
      grid = new widgets.w2grid({
        name:'hostRetentionFields', msgNoRecords:c.emptyRecord,
        fixedBody:false,
        show:{toolbar:true,toolbarReload:false,toolbarSearch:false},
        toolbar:{items:[
          {id:'expand-all',type:'button',text:c.expandAll},
          {id:'collapse-all',type:'button',text:c.collapseAll},
        ]},
        columns:[
          {field:'key',text:c.field,size:'42%',render:row=>`<span title="${e(row.key)}">${e(row.key)}</span>`},
          {field:'value',text:c.value,size:'58%',render:row=>e(row.value)},
        ],
        onToolbar(event) {
          if (event.target === 'expand-all') {
            allRowsExpanded = true;
            expandRows(rootRows);
          }
          else if (event.target === 'collapse-all') {
            allRowsExpanded = false;
            for (const row of rootRows) grid.collapse(row.recid,true);
            fullValue.hidden = true;
          }
          grid.refresh();
        },
        onCollapse() { allRowsExpanded = false; },
        onClick(event) {
          const row = this.get(event.detail.recid);
          fullValue.hidden = !row || row.container || row.value.length <= 100;
          fullValue.textContent = fullValue.hidden ? '' : row.value;
        },
      });
      grid.render(gridBox);
      sidebar = new widgets.w2sidebar({
        name:'hostRetentionRecipes', nodes:tree.nodes,
        onCollapse(event) { event.preventDefault(); },
        onClick(event) {
          if (recipes.has(event.target)) selectRecipe(event.target);
          else event.preventDefault();
        },
      });
      sidebar.render(treeBox);
    }
    treeBox.hidden = !selected;
    observation.hidden = Boolean(query);
    noMatches.hidden = Boolean(selected);
    if (query) {
      showRows([...results.values()]);
    } else if (selected) {
      sidebar.select(selected);
      if (refreshSelection || recipes.get(selected)!==selectedItem) selectRecipe(selected);
    }
  }

  async function readPages(all=false) {
    const nextItems = [...items];
    let offset = nextOffset;
    while (offset!==null) {
      const page = await request(profilingUrl(profile,host_id,offset,collectionId));
      nextItems.push(...page.items);
      offset = page.next_offset;
      if (!all) break;
    }
    return {nextItems,offset};
  }

  async function load() {
    if(busy || nextOffset===null)return;
    busy=true;more.disabled=true;retry.hidden=true;status.textContent=c.loading;
    try {
      const {nextItems,offset}=await readPages();
      if (nextItems.length) {
        widgets ??= await loadWidgets(root.ownerDocument);
        updateWidgets(nextItems);
        filter.disabled = false;
        searchButton.disabled = false;
      }
      items=nextItems;
      nextOffset=offset;
      status.textContent=items.length ? '' : c.empty;
      more.hidden=nextOffset===null;
    }catch(error){status.textContent=error.status===401?c.login:c.unavailable;retry.hidden=false;}
    finally{busy=false;more.disabled=false;}
  }
  root.querySelector('#profiling-search-form').addEventListener('submit',async event=>{
    event.preventDefault();
    if (busy || !sidebar) return;
    const keyword = filter.value.trim();
    busy = true;
    searchButton.disabled = more.disabled = true;
    retry.hidden = true;
    status.textContent = '';
    content.setAttribute('aria-busy','true');
    try {
      widgets.w2utils.lock(content,{msg:e(c.searching),spinner:true});
      const loadingVisible = new Promise(resolve=>setTimeout(resolve,240));
      await afterPaint();
      if (keyword) {
        const {nextItems,offset} = await readPages(true);
        items = nextItems;
        nextOffset = offset;
        more.hidden = nextOffset===null;
      }
      query = keyword;
      updateWidgets(items,true);
      await Promise.all([afterPaint(),loadingVisible]);
    } catch (error) {
      status.textContent = error.status===401 ? c.login : c.searchFailed;
    } finally {
      widgets.w2utils.unlock(content);
      content.removeAttribute('aria-busy');
      searchButton.disabled = more.disabled = false;
      busy = false;
    }
  });
  more.addEventListener('click',load);
  retry.addEventListener('click',load);
  await load();
}
