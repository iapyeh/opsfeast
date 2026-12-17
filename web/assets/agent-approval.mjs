const base = '/api/v1/agent/consoles';
export const reviewList = '/docs?guide=agent&tab=review';
const reviewUrl = id => '/docs?guide=agent&request=' + encodeURIComponent(id);

export function reviewPlan(data, c, e) {
  const {plan, target, state, reader_url} = data;
  const pending = state === 'pending';
  const live = ['approved','connecting','ready','running'].includes(state);
  const button = op => `<button ${op === 'approve' ? 'disabled' : ''} class="button" data-decision="${op}">${e(c[op])}</button>`;
  return `<h2>${e(c.review)}</h2>
    <p>${e(c.state)} <strong>${e(c.states[state] || state)}</strong> · ${e(data.id)}</p>
    <p>${e(c.claim)} <bdi>${e(plan.client)}</bdi> · <bdi>${e(plan.purpose)}</bdi></p>
    <p>${target ? e(target.profile+' / '+plan.host+' · '+target.login+'@'+target.hostname) : e(c.unavailable)}
      → <strong>${e(plan.account === 'root' ? 'root' : c.login)}</strong></p>
    <ol>${plan.commands.map(cmd=>`<li><code dir="ltr">${e(cmd)}</code></li>`).join('')}</ol>
    ${pending ? `<p class="detail-note">${e(c.warning)}</p>` : ''}
    ${pending && target ? `<label><input type="checkbox" data-confirm> ${e(c.confirm)}</label>` : ''}
    <div class="agent-actions">
      ${reader_url ? `<a class="button primary" href="${e(reader_url)}" target="_blank" rel="noopener">${e(c.open)}</a>` : ''}
      ${pending ? button('deny') + (target ? button('approve') : '') : live ? button('revoke') : ''}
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
        ${data.requests.length ? data.requests.map(row=>`<p><a href="${reviewUrl(row.id)}">${e(c.states[row.state])} · <bdi>${e(row.client)}</bdi> · ${e(row.id)}</a></p>`).join('') : `<p class="detail-note">${e(c.empty)}</p>`}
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
          body: JSON.stringify(op==='approve' ? {op, revision:data.target.revision} : {op})});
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
