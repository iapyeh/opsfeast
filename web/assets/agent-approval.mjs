const base = '/api/v1/agent/consoles';
export const reviewList = '/docs?guide=agent&tab=review';
const reviewUrl = id => '/docs?guide=agent&request=' + encodeURIComponent(id);

export function reviewPlan(data, c, e) {
  const {plan, target, state, reader_url} = data;
  const issue = {external_task_busy:c.sessionBusy, external_task_unavailable:c.sessionUnavailable,
    river_unavailable:c.error}[data.review_issue] || c.unavailable;
  const durations = [[1800,c.halfHour], ...[1,4,8,24].map(h => [h*3600, h+c.hours])];
  const pending = state === 'pending';
  const live = ['approved','connecting','ready','running'].includes(state);
  const button = op => `<button ${op === 'approve' ? 'disabled' : ''} class="button" data-decision="${op}">${e(op === 'revoke' && data.broad_active ? c.revokeBroad : c[op])}</button>`;
  return `<h2>${e(c.review)}</h2>
    <p>${e(c.state)} <strong>${e(c.states[state] || state)}</strong> · ${e(data.id)}</p>
    ${data.session_id ? `<p>${e(plan.session_id ? c.resumeSession : c.newSession)} · <code>${e(data.session_id)}</code>
      ${plan.session_id && target ? `<a href="/console/${encodeURIComponent(data.session_id)}/history" target="_blank" rel="noopener">${e(c.checkHistory)}</a>` : ''}</p>` : ''}
    ${data.auto_approved ? `<p><strong>${e(c.automatic)}</strong> · ${e(data.broad_source)}</p>` : ''}
    ${data.broad_active ? `<p><strong>${e(c.broadActive)}</strong> · ${e(c.remaining)} ${e(data.broad_seconds_left)} ${e(c.seconds)}</p>` : ''}
    ${data.lease_seconds && !data.auto_approved ? `<p>${e(c.duration)} · ${e(new Map(durations).get(data.lease_seconds))}</p>` : ''}
    ${data.expired_by ? `<p>${e(c.expiry[data.expired_by])}</p>` : ''}
    <p>${e(c.claim)} <bdi>${e(plan.client)}</bdi> · <bdi>${e(plan.purpose)}</bdi></p>
    <p>${target ? e(target.profile+' / '+plan.host+' · '+target.login+'@'+target.hostname) : e(issue)}
      → <strong>${e(plan.account === 'root' ? 'root' : c.login)}</strong></p>
    <ol>${plan.commands.map(cmd=>`<li><code dir="ltr">${e(cmd)}</code></li>`).join('')}</ol>
    ${pending ? `<p class="detail-note">${e(c.warning)}</p>` : ''}
    ${pending && target ? `<label>${e(c.duration)}
      <select data-lease>${durations.map(([seconds,label]) =>
        `<option value="${seconds}"${seconds === 28800 ? ' selected' : ''}>${e(label)}</option>`).join('')}</select>
      </label><p>${e(c.idle)}</p>
      <label><input type="checkbox" data-broad> <strong>${e(c.broad)}</strong></label>
      <p class="detail-note">${e(c.broadWarning)}</p><label><input type="checkbox" data-confirm> ${e(c.confirm)}</label>` : ''}
    <div class="agent-actions">
      ${reader_url ? `<a class="button primary" href="${e(reader_url)}" target="_blank" rel="noopener">${e(c.open)}</a>` : ''}
      ${pending ? button('deny') + (target ? button('approve') : '') : (live || data.broad_active) ? button('revoke') : ''}
      <button class="button" data-refresh>${e(c.refresh)}</button>
      <a href="${e(reviewList)}">${e(c.back)}</a>
    </div><p role="status"></p>`;
}

export async function mountApproval(node, {copy:c, e, authenticated, search}) {
  const id = new URLSearchParams(search).get('request');
  if (id && !/^[a-f0-9-]{36}$/.test(id)) {
    node.textContent = c.error;
    return;
  }
  if (!authenticated) {
    const next = id ? reviewUrl(id) : reviewList;
    node.innerHTML = `<h2>${e(c.requests)}</h2><p>${e(c.requestsHelp)}</p><a class="button" href="/login?next=${encodeURIComponent(next)}">${e(c.signIn)}</a>`;
    return;
  }
  const path = id ? base+'/'+id+'/review' : base;
  async function load() {
    const response = await fetch(path);
    if (!response.ok) throw Error();
    const data = await response.json();
    if (!id) {
      node.innerHTML = `<h2>${e(c.requests)}</h2><p>${e(c.requestsHelp)}</p>
        ${data.requests.length ? data.requests.map(row=>`<p><a href="${reviewUrl(row.id)}">${row.broad_active ? e(c.broadActive)+" · " : ""}${e(c.states[row.state])} · <bdi>${e(row.client)}</bdi> · ${e(row.id)}</a>${row.session_id ? ` · ${e(c.session)} <code>${e(row.session_id)}</code>` : ''}</p>`).join('') : `<p class="detail-note">${e(c.empty)}</p>`}
        <button class="button" data-refresh>${e(c.refresh)}</button><p>${e(c.history)}</p>`;
      node.querySelector('[data-refresh]').onclick = reload;
      return;
    }
    node.innerHTML = reviewPlan(data, c, e);
    node.querySelector('[data-refresh]').onclick = reload;
    const approve = node.querySelector('[data-decision="approve"]');
    if (approve) {
      approve.disabled = true;
      node.querySelector('[data-confirm]').onchange = event => { approve.disabled = !event.target.checked; };
    }
    const buttons = node.querySelectorAll('[data-decision]');
    for (const button of buttons) button.onclick = async () => {
      buttons.forEach(item => item.disabled = true);
      const op = button.dataset.decision;
      try {
        const res = await fetch(path, {method:'POST',
          headers:{'Content-Type':'application/json','X-OpsFeast-Review':'1'},
          body: JSON.stringify(op==='approve' ? {op, revision:data.target.revision, broad:node.querySelector('[data-broad]').checked, lease_seconds:Number(node.querySelector('[data-lease]').value)} : {op})});
        if (!res.ok) throw Error();
        await load();
      } catch {
        node.querySelector('[role="status"]').textContent = c.error;
      }
    };
  }
  async function reload() {
    try { await load(); } catch { node.textContent = c.error; }
  }
  await reload();
}
