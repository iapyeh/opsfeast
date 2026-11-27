import test from 'node:test';
import assert from 'node:assert/strict';
import {endpointTableRows, listPreview, mountHostCollection, profilingUrl, recipeTree, renderHostProperties, retentionRows, routeTableRows} from '../web/assets/profiling.mjs';

test('collection selector scopes the default and historical views and preserves the tab links', async () => {
  const records = [{collection_id:'new',observed_at:'2026-11-26T03:20:00Z'},
    {collection_id:'old',observed_at:'2026-10-21T03:29:00Z'}];
  for (const [selectedId,expected] of [[null,'new'],['old','old']]) {
    const select = {addEventListener(){}};
    const properties = {}, raw = {};
    const values = {querySelectorAll(){return [];}};
    const content = {querySelector(){return values;}};
    const controls = {'select':select,'#host-profiling-view':content,'[data-properties-tab]':properties,'[data-raw-tab]':raw};
    const root = {querySelector:key=>controls[key]};
    const requests = [];
    await mountHostCollection(root,{profile:'main',host_id:'node',e:String,raw:false,selectedId,
      base:'/hosts?view=profiling',request:async path=>{
        requests.push(new URL(path,'http://localhost'));
        return requests.length===1 ? {items:records} : {items:[],domains:[],next_offset:null};
      }});
    assert.equal(select.value,expected);
    assert.equal(requests[1].searchParams.get('collection_id'),expected);
    assert.equal(properties.href,'/hosts?view=profiling&collection_id='+expected);
    assert.equal(raw.href,'/hosts?view=profiling&data=raw&collection_id='+expected);
  }
});

test('host properties show saved values from the newest attempt and omit process metadata', () => {
  const source = {namespace:'example',recipe_reference:'system/inventory/hardware',
    state:'complete',observed_at:'2026-11-25T00:00:00Z',
    samples:[{status:'success',value_preview:'"Example <CPU>"'}],
    connection_evidence:{execution_errors:['internal']},probes:[{command:'internal'}]};
  const domains = [{id:'hardware',title:'Hardware'}];
  const items = [
    {property_id:'hardware.cpu_model',provider_id:'system-inventory',domain:'hardware',unit:'',evidence:[
      {...source,recipe_reference:'system/inventory/overview',
        samples:[{status:'success',value_preview:'"Stale CPU"'}],observed_at:'2026-11-24T00:00:00Z'},
      source,
    ]},
    {property_id:'hardware.serial',domain:'hardware',unit:'',evidence:[]},
  ];
  const escape = text=>String(text).replaceAll('<','&lt;').replaceAll('>','&gt;');
  const html = renderHostProperties(domains,items,escape);
  assert.match(html,/Example &lt;CPU&gt;/);
  assert.doesNotMatch(html,/system\/inventory\/hardware|2026\/11\/25|採樣時間|Stale CPU|hardware\.serial|internal|connection_evidence|probes/);
  items[0].evidence.push({...source,state:'unavailable',samples:[],observed_at:'2026-11-26T00:00:00Z'});
  const unavailable = renderHostProperties(domains,items,escape);
  assert.match(unavailable,/未取得/);
  assert.doesNotMatch(unavailable,/Example|Stale CPU/);
});

test('structured property previews preserve indentation, clipped text and exact numbers', () => {
  const raw = String.raw`[{"text":"a, \"[<b>]\"","count":9007199254740993,"empty":[]}, {"text":"clipp`;
  const samples = [
    {status:'success',value_preview:raw,value_truncated:true},
    {status:'success',value_preview:'{"values":[1,2]}'},
  ];
  const html = renderHostProperties([{id:'network',title:'Network'}],[
    {domain:'network',property_id:'network.listening_endpoints',evidence:[{state:'complete',samples}]},
  ],text=>String(text).replaceAll('<','&lt;').replaceAll('>','&gt;'));
  const blocks = [...html.matchAll(/<pre[^>]*><code>([\s\S]*?)<\/code><\/pre>/g)].map(match=>match[1]);
  assert.equal(blocks[0],[
    '[','  {',String.raw`    "text": "a, \"[&lt;b&gt;]\"",`,
    '    "count": 9007199254740993,','    "empty": []','  },','  {','    "text": "clipp',
  ].join('\n'));
  assert.equal(blocks[1],'{\n  "values": [\n    1,\n    2\n  ]\n}');
  assert.match(html,/保存值（預覽）[\s\S]*預覽已截斷/);
  assert.match(html,/class="host-list-grid"/);
  assert.deepEqual(listPreview(raw),[{text:'a, "[<b>]"',count:'9007199254740993',empty:'[]'}]);
  assert.deepEqual(listPreview('["first",{"recid":0,"key:colon":{"array":[2,3]}},null]'),
    [{value:'first'},{recid:'0','key:colon':'{"array":[2,3]}'},{value:null}]);
  assert.deepEqual(listPreview('[{"name":"incomplete'),[]);
});

test('host overview formats times and capacity with original metadata in tooltips', () => {
  const items = [
    ['system.uptime_seconds','seconds','2340644'],
    ['system.boot_time','','"2026-10-30T01:09:20.811975+00:00"'],
    ['hardware.memory_total_bytes','bytes','9007199254740993'],
    ['metrics.load_1m','tasks','2.68'],
    ['metrics.esxi.cpu_load_ratio_1m','ratio','0.42'],
    ['metrics.cpu_utilization_percent','percent','28.49'],
    ['metrics.memory_available_bytes','bytes','1073741824'],
    ['metrics.memory_pressure','','[{"avg10":0}]'],
    ['sensors.temperatures','','[{"value":40,"unit":"celsius"}]'],
    ['sensors.fans','','[{"value":1000,"unit":"rpm"}]'],
    ['processes.snapshot','','{"pid":123,"name":"backup-process"}'],
  ].map(([property_id,unit,value_preview])=>({property_id,unit,domain:'workloads',evidence:[{
    samples:[{status:'success',value_preview}],
  }]}));
  const html = renderHostProperties([{id:'workloads',title:'Workloads'}],items,String);
  assert.match(html,/data-profile-tip-text="system\.uptime_seconds · seconds"[^>]*>系統運作時間<\/span>/);
  assert.match(html,/data-profile-tip-text="2340644 seconds"[^>]*>27 天 2 小時 10 分 44 秒<\/span>/);
  assert.match(html,/data-profile-tip-text="2026-10-30T01:09:20\.811975\+00:00"[^>]*>2026\/10\/30 09:09:20<\/span>/);
  assert.match(html,/data-profile-tip-text="9007199254740993 bytes"[^>]*>[\d.]+ PB<\/span>/);
  assert.doesNotMatch(html,/<br><small>seconds|>system\.uptime_seconds</);
  assert.doesNotMatch(html,/metrics\.|sensors\./);
  assert.doesNotMatch(html,/processes\.snapshot|backup-process/);
});

test('route rows omit netstat headings and preserve columns across platforms', () => {
  const rows = routeTableRows(listPreview(JSON.stringify([
    {entry:'Routing tables'}, {entry:'Internet:'}, {entry:'Destination Gateway Flags Netif Expire'},
    {entry:'default 192.0.2.1 UGScg en0'},
    {entry:'Internet6:'}, {entry:'Destination Gateway Flags Netif Expire'},
    {entry:'fe80::%lo0/64 fe80::1%lo0 UcI lo0 30'},
    {dst:'198.51.100.0/24',gateway:'192.0.2.2',dev:'eth0',metric:20},
    {stack:'defaultTcpipStack',family:'ipv4',entries:[{network:'203.0.113.0',netmask:'255.255.255.0',gateway:'192.0.2.3',interface:'vmk0'}]},
  ])));
  assert.equal(rows.length,4);
  assert.deepEqual(rows[0],{destination:'default',gateway:'192.0.2.1',flags:'UGScg',interface:'en0',family:'IPv4'});
  assert.deepEqual(rows[1],{destination:'fe80::%lo0/64',gateway:'fe80::1%lo0',flags:'UcI',interface:'lo0',expire:'30',family:'IPv6'});
  assert.equal(rows[2].destination,'198.51.100.0/24');
  assert.equal(rows[2].interface,'eth0');
  assert.equal(rows[2].metric,'20');
  assert.equal(rows[3].stack,'defaultTcpipStack');
  assert.equal(rows[3].netmask,'255.255.255.0');
  assert.deepEqual(routeTableRows([{entry:'local 192.0.2.4 dev lo proto kernel scope host'}]),[
    {destination:'192.0.2.4',type:'local',interface:'lo',protocol:'kernel',scope:'host'},
  ]);
});

test('endpoint rows omit queue and state data and retain stack scope', () => {
  const rows = endpointTableRows(listPreview(JSON.stringify([
    {address:'192.0.2.2',port:80,protocol:'tcp',recv_queue:0,send_queue:0,state:'LISTEN'},
    {stack:'defaultTcpipStack',entries:[{protocol:'udp',local:'192.0.2.3:53',state:'BOUND'}]},
    {stack:'vmotion',entries:[]},
  ])));
  assert.deepEqual(rows,[
    {address:'192.0.2.2',port:'80',protocol:'tcp'},
    {protocol:'udp',local:'192.0.2.3:53',stack:'defaultTcpipStack'},
  ]);
});

test('uses saved recipe paths for the widget tree and escapes recipe names', () => {
  const first = {recipe_reference:'system/inventory/storage',title:'A <recipe>'};
  const second = {recipe_reference:'system/inventory/hardware',title:'Hardware'};
  const {nodes, recipes} = recipeTree([first, second], text=>text.replace('<','&lt;').replace('>','&gt;'));
  const inventory = nodes[0].nodes[0];
  assert.equal(nodes[0].text,'system');
  assert.equal(inventory.text,'inventory');
  assert.deepEqual(inventory.nodes.map(node=>node.text),['A &lt;recipe&gt;','Hardware']);
  assert.equal(recipes.get(inventory.nodes[1].id),second);
  assert.equal(profilingUrl('p&x','host one',8),'/api/v1/hosts/retained-observations?profile=p%26x&host_id=host+one&offset=8');
});

test('host properties group device fields by identity and keep unscoped observations visible', () => {
  const domains = [{id:'storage',title:'Storage'},{id:'network',title:'Network'}];
  function property(domain,property_id,recipe,samples) {
    return {domain,property_id,provider_id:'system-inventory',evidence:[{
      namespace:'test',recipe_reference:'system/inventory/'+recipe,observed_at:'2026-11-25T00:00:00Z',
      state:samples.some(sample=>sample.status==='unavailable')?'unavailable':'complete',samples,
    }]};
  }
  const saved = (keys,value)=>({keys,status:'success',value_preview:JSON.stringify(value)});
  const items = [
    property('storage','storage.block_devices.model','storage-layout',[saved({name:'disk0'},'Model A')]),
    property('storage','storage.block_devices.size','storage-layout',[saved({name:'disk0'},0),
      {keys:{name:'processor0'},status:'unavailable',reason_code:'esxi_processor_capacity_not_applicable'}]),
    property('storage','storage.filesystems.total_bytes','storage-capacity',[saved({mountpoint:'/',source:'/dev/test'},1000)]),
    property('storage','storage.filesystems.total_megabytes','storage-capacity',[saved({name:'/'},0),saved({name:'/only-mb'},12)]),
    property('storage','storage.inodes.total','storage-capacity',[saved({name:'/'},900)]),
    property('network','network.interfaces.mac','network-configuration',[saved({name:'en0'},'aa:01')]),
    property('network','network.ipv4.address','network-configuration',[
      saved({name:'en0',address:'192.0.2.1'},'192.0.2.1'),saved({name:'en0',address:'192.0.2.2'},'192.0.2.2')]),
    property('network','network.interfaces.address','network-configuration',[saved({name:'en0'},'192.0.2.1')]),
    property('network','network.ipv4.prefix_length','network-configuration',[saved({name:'en0',address:'192.0.2.2'},0)]),
    property('network','network.ipv6.prefix_length','network-configuration',[saved({name:'en0',address:'2001:db8::1'},64)]),
    property('network','network.interfaces.state','network-state',[saved({name:'en0'},'up'),saved({name:'en1'},'down')]),
    property('network','network.interfaces.mtu','network-configuration',[{keys:{},status:'unavailable'}]),
    property('network','network.dns_servers','network-configuration',[
      saved({},[{address:'192.0.2.53'},{address:'2001:db8::53'}]),
      saved({},[{stack:'vmotion',entries:[]},{stack:'defaultTcpipStack',entries:['198.51.100.53']}]),
    ]),
    property('storage','metrics.disk_counters','resource-metrics',[saved({},[{device:'DISK-COUNTER'}])]),
    property('network','metrics.interface_counters','resource-metrics',[saved({},[{name:'NIC-COUNTER'}])]),
    property('network','metrics.interfaces.in_octets','resource-metrics',[saved({name:'counter-only'},42)]),
    property('network','metrics.interfaces.out_discards','resource-metrics',[{keys:{},status:'unavailable'}]),
  ];
  const html = renderHostProperties(domains,items,String);
  const rows = [...html.matchAll(/<tr><th scope="row"><code>(.*?)<\/code><\/th>([\s\S]*?)<\/tr>/g)];
  const storageRows = new Map(rows.map(([,name,cells])=>[name,cells]));
  assert.deepEqual([...storageRows.keys()],['disk0','processor0','/','/only-mb','en0','en1']);
  assert.match(storageRows.get('disk0'),/data-profile-tip-text="0 bytes"[^>]*>0 B<\/span>[\s\S]*Model A/);
  assert.match(storageRows.get('processor0'),/忽略（N\/A）/);
  assert.match(storageRows.get('/'),/\/dev\/test[\s\S]*>1 KB<[\s\S]*>900</);
  assert.doesNotMatch(storageRows.get('/'),/MB/);
  assert.match(storageRows.get('/only-mb'),/>12 MB<\/span>/);
  assert.doesNotMatch(html,/>storage\.(block_devices|filesystems|inodes)\./);
  assert.match(storageRows.get('en0'),/aa:01[\s\S]*>up<[\s\S]*<td><div><code>192\.0\.2\.1<\/code><\/div><div><code>192\.0\.2\.2\/0<\/code><\/div><div><code>2001:db8::1\/64<\/code><\/div><\/td>/);
  assert.doesNotMatch(storageRows.get('en0'),/system\/inventory\/|2026\/11\/25|down/);
  assert.match(storageRows.get('en1'),/>down</);
  assert.doesNotMatch(html,/>network\.(interfaces|ipv4|ipv6)\./);
  assert.match(html,/IP 位址 <button[^>]*data-profile-tooltip="address"/);
  assert.match(html,/>MTU<\/span><\/th>\s*<td><small class="field-hint">未取得/);
  assert.match(html,/>DNS 伺服器<\/span><\/th>\s*<td><div><code>192\.0\.2\.53<\/code>、<code>2001:db8::53<\/code><\/div>/);
  assert.match(html,/<small>vmotion<\/small> 無 DNS 伺服器[\s\S]*<small>defaultTcpipStack<\/small> <code>198\.51\.100\.53<\/code>/);
  assert.doesNotMatch(html,/metrics\.(disk_counters|interface_counters|interfaces\.)|流量計數|DISK-COUNTER|NIC-COUNTER|host-json-preview/);
});

test('passes arbitrary saved fields and nested children to the grid', () => {
  const rows = retentionRows({new_field:0,details:[{available:false,reason:null}]});
  assert.equal(rows[0].key,'new_field');
  assert.equal(rows[0].value,'0');
  const children = rows[1].w2ui.children[0].w2ui.children;
  assert.deepEqual(children.map(({key,value})=>[key,value]),[['available','false'],['reason','null']]);
});

test('retention filtering matches both keys and values and keeps complete direct parents', () => {
  const data = {
    ssh_enabled:false,
    services:[{name:'SSHD',port:22},{name:'HTTP',port:80}],
    other:0,
  };
  const results = retentionRows(data,' SSH ');
  assert.deepEqual(results.map(row=>row.key),['ssh_enabled','services']);
  const services = results[1].w2ui.children;
  assert.deepEqual(services.map(row=>row.key),['0']);
  assert.deepEqual(services[0].w2ui.children.map(row=>row.value),['"SSHD"','22']);
  assert.deepEqual(retentionRows(data,'false').map(row=>row.key),['ssh_enabled']);
  assert.deepEqual(retentionRows(data,'80')[0].w2ui.children[0].w2ui.children.map(row=>row.key),['name','port']);
  assert.equal(retentionRows(data,'not-found').length,0);
  assert.equal(retentionRows(data,'').length,3);
});

test('search-result IDs are separate across recipes and context stays expandable', () => {
  const data = {group:{key:'needle',context:{first:1,second:2}},other:false};
  const first = retentionRows(data,'needle','result-0');
  const second = retentionRows(data,'needle','result-1');
  assert.notEqual(first[0].recid,second[0].recid);
  const context = first[0].w2ui.children[1];
  assert.equal(context.matched,false);
  assert.deepEqual(context.w2ui.children.map(row=>row.key),['first','second']);
});
