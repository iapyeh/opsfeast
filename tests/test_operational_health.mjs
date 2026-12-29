import test from 'node:test';
import assert from 'node:assert/strict';
import {healthPlan} from '../web/assets/operational-health.mjs';
import {renderReport} from '../web/assets/report-viewer.mjs';

test('operational health uses controller-only execution with explicit retained filters',()=>{
  const vars={hosts:['host-1'],groups:[],recipes:['system/inventory/storage-capacity'],as_of:'2026-07-01T00:00:00Z'};
  const plan=healthPlan('qa',vars);
  assert.deepEqual(plan.hosts,[]);
  assert.deepEqual(plan.recipes,[{reference:'feast/report/operational-health',inputs:[],vars}]);
});
test('saved health artifact uses the report integrity endpoint',()=>{
  const html=renderReport({artifacts:[{path:'operational-health.sarif',media_type:'application/sarif+json'}],
    result_id:'reports/test/result.json',status:'success'},{e:String,profile:'main'});
  assert.match(html,/name=operational-health.sarif&mode=download/);
  assert.doesNotMatch(html,/package-security/);
});

import {renderRecords} from '../web/assets/recipe-detail.mjs';
test('only eligible observations link to an exact offline report',()=>{
  const row={host_id:'node',status:'success',record_id:'source:a&b',observed_at:'2026-07-01T00:00:00Z'};
  const render=reference=>renderRecords({status:'success',items:[row]},String,'main',reference);
  assert.match(render('system/inventory/storage-capacity'),/record=source%3Aa%26b/);
  assert.doesNotMatch(render('user:system/inventory/storage-capacity'),/用這筆資料產生 SARIF/);
});
