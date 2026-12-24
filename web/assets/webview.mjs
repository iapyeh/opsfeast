import {getMessages} from './i18n.mjs';

const el = id => document.getElementById(id);
const show = (id, text) => { el(id).textContent = text; };
const base = '/api/v1/agent/webviews/' + location.pathname.split('/').pop();
const headers = {'X-OpsFeast-Review':'1', 'Content-Type':'application/json'};
const states = {pending:'等待核准',active:'互動中',submitting:'已提交，等待收件確認',
  completed:'申請端已確認收件',rejected:'已拒絕',revoked:'已撤銷',closed:'申請者已結束',
  cancelled:'已取消',expired:'已逾時，未確認的交付結果未知'};
let frame, port, stopped = false, deadline, timer, submitting = false;
el('recover').href = location.pathname;

async function api(path, body, method = body ? 'POST' : 'GET') {
  const response = await fetch(base+path, {method, headers, body:JSON.stringify(body)});
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

function finish(state) {
  if (stopped) return;
  stopped = true;
  clearInterval(timer);
  port?.postMessage({type:'close',data:state});
  if (frame) {
    frame.hidden = true;
    if (state === 'completed' || state === 'closed') setTimeout(() => frame.remove(), 50);
    else frame.remove();
  }
  el('review')?.remove();
  el('revoke').hidden = true;
  document.body.classList.remove('live');
  show('heading', 'Agent WebView');
  show('remaining', '');
  show('status', states[state] || '連線中斷或申請已失效，交付結果未知。');
  el('recover').hidden = !!states[state];
}

function update(info) {
  if (!['active','submitting','pending'].includes(info.state)) return finish(info.state);
  if (stopped) return;
  submitting ||= info.state === 'submitting';
  show('status', states[submitting ? 'submitting' : info.state]);
  deadline = Date.now() + info.remaining * 1000;
  clearInterval(timer);
  const tick = () => {
    const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    show('remaining', '剩餘 '+Math.floor(seconds/60)+' 分 '+seconds%60+' 秒');
    if (!seconds) {
      clearInterval(timer);
      if (info.state === 'pending') {
        if (el('approve')) el('approve').disabled = el('reject').disabled = true;
        show('status', '申請已逾時');
      }
    }
  };
  timer = setInterval(tick, 1000);
  tick();
}

async function poll() {
  while (!stopped) {
    const info = await api('/events');
    if (stopped) return;
    update(info);
    if (info.event) {
      port.postMessage(info.event);
      update(await api('/ack', {id:info.event.id}));
    }
  }
}

function launch(info) {
  headers['X-WebView-Viewer'] = info.viewer;
  show('heading', el('client').textContent);
  el('review').replaceChildren();
  el('review').hidden = true;
  document.body.classList.add('live');
  frame = document.createElement('iframe');
  frame.title = 'Agent WebView';
  frame.sandbox = 'allow-scripts allow-forms';
  frame.referrerPolicy = 'no-referrer';
  frame.src = info.url;
  let commands = Promise.resolve();
  function connect(event) {
    if (event.source !== frame.contentWindow || event.origin !== 'null' ||
        event.data !== new URL(info.url).pathname || event.ports.length !== 1) return;
    window.removeEventListener('message', connect);
    port = event.ports[0];
    port.onmessage = ({data}) => {
      commands = commands.then(async () => {
        if (stopped || submitting) return;
        const message = JSON.parse(data);
        if (message.type === 'cancel') return update(await api('',undefined,'DELETE'));
        update(await api('/messages', message));
      }).catch(() => finish('unknown'));
    };
    poll().catch(() => finish('unknown'));
  }
  window.addEventListener('message', connect);
  document.querySelector('main').append(frame);
  setTimeout(() => { if (!port && !stopped) decide('revoke'); }, 15000);
}

async function decide(op) {
  if (el('approve')) el('approve').disabled = el('reject').disabled = true;
  if (op === 'revoke') frame?.remove();
  try {
    const info = await api('/review', {op});
    update(info);
    if (info.viewer) launch(info);
    el('revoke').hidden = !info.viewer || stopped;
  } catch { finish('unknown'); }
}

async function start() {
  const info = await api('/review');
  update(info);
  if (stopped) return;
  const [site, profiles] = await Promise.all(['/api/v1/site','/api/v1/profiles'].map(
    path => fetch(path).then(r => r.ok ? r.json() : {}).catch(() => ({}))));
  show('owner', site.site_name || getMessages().site.defaultName);
  show('profile','預設 Profile · '+(profiles.default_profile || '未設定'));
  for (const key of ['approve','reject','revoke']) el(key).onclick = () => decide(key);
  if (info.state !== 'pending') {
    show('heading', info.client);
    show('status', '已核准，請回原分頁操作。');
    el('revoke').hidden = false;
    return;
  }
  for (const key of ['client','peer','title','purpose']) show(key,info[key]);
  show('created', new Date(info.created).toLocaleString('zh-TW'));
  show('duration', info.timeout+' 秒');
  show('source', info.html);
  el('review').hidden = false;
}
start().catch(() => finish('unknown'));
