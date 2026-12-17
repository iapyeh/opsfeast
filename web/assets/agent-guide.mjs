import {mountApproval, reviewList} from './agent-approval.mjs';

export function mountAgentGuide(container, {copy, e, origin, authenticated, search}) {

  const query = new URLSearchParams(search);
  const tab = query.has('request') || query.get('tab') === 'review' ? 'review'
    : query.get('tab') === 'use' ? 'use' : 'overview';
  const links = {overview:'/docs?guide=agent', use:'/docs?guide=agent&tab=use', review:reviewList};
  container.innerHTML = `
    <div class="page-heading"><div><p class="eyebrow">${e(copy.kicker)}</p>
      <h1>${e(copy.title)}</h1></div></div>
    <nav class="agent-tabs" aria-label="${e(copy.title)}">
      ${Object.entries(links).map(([key, href]) =>
        `<a href="${e(href)}"${tab === key ? ' aria-current="page"' : ''}>${e(copy.tabs[key])}</a>`).join('')}
    </nav>
    <div class="agent-guide"></div>`;
  const panel = container.querySelector('.agent-guide');
  if (tab === 'overview') {
    panel.innerHTML = `<section class="panel">
      <h2>${e(copy.overview)}</h2><p>${e(copy.intro)}</p>
      <ol class="agent-steps">${copy.steps.map(([title, text]) =>
        `<li><strong>${e(title)}</strong><p>${e(text)}</p></li>`).join('')}</ol>
      <a class="button primary" href="${e(links.use)}">${e(copy.begin)} →</a>
    </section>`;
    return;
  }
  if (tab === 'review') {
    panel.innerHTML = '<section class="panel agent-approval"></section>';
    return mountApproval(panel.querySelector('.agent-approval'), {copy,e,authenticated,search});
  }
  mountInstructions(panel, {copy, e, origin});
}

function mountInstructions(container, {copy, e, origin}) {
  const url = new URL('/assets/agent.md', origin).href;
  const prompt = copy.prompt.replace('{url}', url);
  const example = copy.example.replace('{url}', url);
  container.innerHTML = `
      <section class="panel">
        <h2>${e(copy.next)}</h2><p>${e(copy.scope)}</p>
        <blockquote class="agent-example agent-prompt">${e(example).replace(e(url), `<a href="${e(url)}">${e(url)}</a>`)}</blockquote>
        <div class="agent-actions">
          <button class="button primary" type="button" data-copy="example">${e(copy.copyExample)}</button>
          <button class="button" type="button" data-copy="url">${e(copy.url)}</button>
          <span role="status"></span>
        </div>
        <p>${e(copy.limit)}</p>
        <a class="button" href="${e(reviewList)}">${e(copy.tabs.review)} →</a>
      </section>
      <section class="panel">
        <details><summary>${e(copy.send)}</summary>
          <p>${e(copy.check)}</p>
          <blockquote class="agent-check">${e(prompt)}</blockquote>
          <div class="agent-actions">
            <button class="button" type="button" data-copy="prompt">${e(copy.action)}</button>
            <span role="status"></span>
          </div>
          <p>${e(copy.result)}</p>
        </details>
        <details><summary>${e(copy.trouble)}</summary><p>${e(copy.recovery)}</p></details>
      </section>`;
  for (const button of container.querySelectorAll('[data-copy]')) {
    button.addEventListener('click', async () => {
      const isUrl = button.dataset.copy === 'url';
      const isExample = button.dataset.copy === 'example';
      const status = button.parentElement.querySelector('[role="status"]');
      try {
        await navigator.clipboard.writeText(isUrl ? url : isExample ? example : prompt);
        status.textContent = isUrl ? copy.urlDone : copy.done;
      } catch {
        status.textContent = copy.manual;
        const range = document.createRange();
        range.selectNodeContents(container.querySelector(isUrl ? '.agent-prompt a' : isExample ? '.agent-example' : '.agent-check'));
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      }
    });
  }
}
