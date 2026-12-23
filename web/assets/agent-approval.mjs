const base = '/api/v1/agent/consoles';
export const reviewList = '/docs?guide=agent&tab=review';
const reviewUrl = id => '/docs?guide=agent&request=' + encodeURIComponent(id);

function requester(data, client, c, e) {
  const who = data.requester;
  return `<strong>${e(c.claim)}</strong> <bdi>${e(who?.agent || client)}</bdi>
    ${who?.project ? ` · ${e(c.project)} <bdi>${e(who.project)}</bdi>` : ''}
    · ${e(c.sourceIp)} <bdi>${e(who?.source_ip || c.unrecorded)}</bdi>`;
}

function reviewReason(data, c, e) {
  const message = {missing_task_credential:c.missingTask, file_review_required:c.manualFile}[data.review_reason];
  return message ? `<br><strong>${e(message)}</strong>` : '';
}

export function reviewPlan(data, c, e) {
  const {plan, target, state, reader_url} = data;
  const issue = {external_task_busy:c.sessionBusy, external_task_unavailable:c.sessionUnavailable,
    river_unavailable:c.error}[data.review_issue] || c.unavailable;
  const durations = [[1800,c.halfHour], ...[1,4,8,24].map(h => [h*3600, h+c.hours])];
  const file = plan.transfer;
  const pending = state === 'pending';
  const live = ['approved','connecting','ready','running'].includes(state);
  const note = data.note_state && data.note_state !== 'none' ? data.note_state : null;
  const button = op => `<button ${op === 'approve' ? 'disabled' : ''} class="button" data-decision="${op}">${e(op === 'revoke' && data.broad_active ? c.revokeBroad : c[op])}</button>`;
  return `<h2>${e(c.review)}</h2>
    <p>${e(c.state)} <strong>${e(c.states[state] || state)}</strong> · ${e(data.id)}${reviewReason(data,c,e)}</p>
    ${data.session_id ? `<p>${e(plan.session_id ? c.resumeSession : c.newSession)} · <code>${e(data.session_id)}</code>
      ${plan.session_id && target ? `<a href="/console/${encodeURIComponent(data.session_id)}/history" target="_blank" rel="noopener">${e(c.checkHistory)}</a>` : ''}</p>` : ''}
    ${data.auto_approved ? `<p><strong>${e(c.automatic)}</strong> · ${e(data.broad_source)}</p>` : ''}
    ${data.broad_active ? `<p><strong>${e(c.broadActive)}</strong> · ${e(c.remaining)} ${e(data.broad_seconds_left)} ${e(c.seconds)}</p>` : ''}
    ${data.lease_seconds && !data.auto_approved ? `<p>${e(c.duration)} · ${e(new Map(durations).get(data.lease_seconds))}</p>` : ''}
    ${data.expired_by ? `<p>${e(c.expiry[data.expired_by])}</p>` : ''}
    <p>${requester(data, plan.client, c, e)}</p>
    <p><strong>${e(c.purpose)}</strong> <bdi>${e(plan.purpose)}</bdi></p>
    <p>${target ? e(target.profile+' / '+plan.host+' · '+target.login+'@'+target.hostname) : e(issue)}
      → <strong>${e(plan.account === 'root' ? 'root' : c.login)}</strong></p>
    ${file ? `<h3>${e(c[file.direction])}</h3>
      <p><code dir="ltr" class="agent-file-value">${e(file.path)}</code></p>
      <p>${e(file.direction === 'upload' ? c.fileSize : c.fileLimit)} ${e(file.size ?? file.max_bytes)} bytes</p>
      ${file.sha256 ? `<p>SHA-256 <code class="agent-file-value">${e(file.sha256)}</code></p>` : ''}
      <p class="detail-note">${e(c.fileWarning)}</p>` :
      `<ol>${plan.commands.map(cmd=>`<li><code dir="ltr">${e(cmd)}</code></li>`).join('')}</ol>`}
    ${pending && !file ? `<p class="detail-note">${e(c.warning)}</p>` : ''}
    ${pending && target ? `<label>${e(c.duration)}
      <select data-lease>${durations.map(([seconds,label]) =>
        `<option value="${seconds}"${seconds === 28800 ? ' selected' : ''}>${e(label)}</option>`).join('')}</select>
      </label><p>${e(c.idle)}</p>
      ${file ? '' : `<label><input type="checkbox" data-broad> <strong>${e(c.broad)}</strong></label>
      <p class="detail-note">${e(c.broadWarning)}</p>`}
      <label><input type="checkbox" data-direct-note> <strong>${e(c.directNote)}</strong></label>
      <p class="detail-note">${e(c.directNoteHelp)}</p>
      <label><input type="checkbox" data-confirm> ${e(file ? c.fileConfirm : c.confirm)}</label>` : ''}
    ${!pending && data.direct_note ? `<p><strong>${e(c.directNote)}</strong> · ${e(c.thisPlan)}</p>` : ''}
    ${note ? `<h3>${e(c.notes[note])}</h3>` : ''}
    ${data.note_uuid ? `<p><a href="/hosts?profile=${encodeURIComponent(target.profile)}&amp;host=${encodeURIComponent(plan.host)}&amp;view=notes">${e(c.viewNotes)}</a> · ${e(data.note_uuid)}</p>` : ''}
    ${data.draft ? `<section class="agent-note">
      <p>${e(c.draftHelp)}</p>
      <label>${e(c.noteTitle)}<input data-note-title maxlength="200" required></label>
      <label>${e(c.noteContent)}<textarea data-note-content rows="10" required></textarea></label>
      <div class="agent-actions">${button('reject_note')}${button('save_note')}</div>
    </section>` : ''}
    <div class="agent-actions">
      ${reader_url ? `<a class="button primary" href="${e(reader_url)}" target="_blank" rel="noopener">${e(c.open)}</a>` : ''}
      ${pending ? button('deny') + (target ? button('approve') : '') : (live || data.broad_active || data.can_submit_note) ? button('revoke') : ''}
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
        ${data.requests.length ? data.requests.map(row=>`<p><a href="${reviewUrl(row.id)}">${row.note_state === 'pending' ? e(c.notes.pending)+' · ' : ''}${row.broad_active ? e(c.broadActive)+" · " : ""}${e(c.states[row.state])} · ${e(row.id)}</a>${reviewReason(row,c,e)}<br>${requester(row, row.client, c, e)}
          ${row.purpose ? `<br><strong>${e(c.purpose)}</strong> <bdi>${e(row.purpose)}</bdi>` : ''}
          ${row.session_id ? `<br>${e(c.session)} <code>${e(row.session_id)}</code>` : ''}</p>`).join('') : `<p class="detail-note">${e(c.empty)}</p>`}
        <button class="button" data-refresh>${e(c.refresh)}</button><p>${e(c.history)}</p>`;
      node.querySelector('[data-refresh]').onclick = reload;
      return;
    }
    node.innerHTML = reviewPlan(data, c, e);
    node.querySelector('[data-refresh]').onclick = reload;
    if (data.draft) {
      node.querySelector('[data-note-title]').value = data.draft.title;
      node.querySelector('[data-note-content]').value = data.draft.content;
    }
    const approve = node.querySelector('[data-decision="approve"]');
    if (approve) {
      approve.disabled = true;
      node.querySelector('[data-confirm]').onchange = event => { approve.disabled = !event.target.checked; };
    }
    const buttons = node.querySelectorAll('[data-decision]');
    for (const button of buttons) button.onclick = async () => {
      const op = button.dataset.decision;
      const body = {op};
      if (op === 'approve') {
        body.revision = data.target.revision;
        body.broad = node.querySelector('[data-broad]')?.checked ?? false;
        body.direct_note = node.querySelector('[data-direct-note]').checked;
        body.lease_seconds = Number(node.querySelector('[data-lease]').value);
      } else if (op === 'save_note') {
        body.title = node.querySelector('[data-note-title]').value;
        body.content = node.querySelector('[data-note-content]').value;
        if (!body.title.trim() || !body.content.trim()) {
          node.querySelector('[role="status"]').textContent = c.noteRequired;
          return;
        }
      }
      buttons.forEach(item => item.disabled = true);
      try {
        const res = await fetch(path, {method:'POST',
          headers:{'Content-Type':'application/json','X-OpsFeast-Review':'1'},
          body: JSON.stringify(body)});
        if (!res.ok) {
          if (op === 'save_note' && res.status === 422) {
            buttons.forEach(item => item.disabled = false);
            node.querySelector('[role="status"]').textContent = c.noteRequired;
            return;
          }
          throw Error();
        }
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
