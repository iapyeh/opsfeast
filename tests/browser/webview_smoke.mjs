import {existsSync} from 'node:fs';
import {runBrowser} from './synthetic_chrome.mjs';
import assert from 'node:assert/strict';
await runBrowser(async ({fixture,send,sessionId,evaluate,wait,navigate})=>{
  await send('Page.navigate',{url:fixture.url},sessionId);
  await wait('location.pathname==="/login" && document.readyState==="complete"');
  assert.equal(await evaluate(`fetch('/api/v1/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'test-owner',password:'synthetic-browser-test'})}).then(r=>r.status)`),200);
  await navigate(fixture.url);
  await wait('document.querySelector("#approve")?.offsetWidth');
  assert.equal(await evaluate('!!document.querySelector("iframe")'),false);
  assert.equal(await evaluate('document.querySelector("#source").textContent.includes("<script>")'),true);
  for(const width of [1280,360]){
    await send('Emulation.setDeviceMetricsOverride',{width,height:750,deviceScaleFactor:1,mobile:false},sessionId);
    assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);
  }
  await evaluate('document.querySelector("#approve").click()');
  if(fixture.revoke) await wait('document.querySelector("iframe") && document.querySelector("#revoke").offsetWidth');
  assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);
  if (fixture.revoke) {
    for (let i=0; i<100 && !existsSync(fixture.reply); i++) await new Promise(resolve=>setTimeout(resolve,100));
    assert.ok(existsSync(fixture.reply));
    await evaluate('document.querySelector("#revoke").click()');
    await wait('document.querySelector("#status").textContent.includes("已撤銷")');
  } else {
    await wait('document.querySelector("#status").textContent.includes("已確認收件")');
  }
  await wait('!document.querySelector("iframe")');
  console.log(fixture.revoke ? 'Revocation passed.' : 'Review, isolation, duplex delivery and final ACK passed.');
});
