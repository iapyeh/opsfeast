import test from 'node:test';
import assert from 'node:assert/strict';
import {profilingUrl, recipeTree, retentionRows} from '../web/assets/profiling.mjs';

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
