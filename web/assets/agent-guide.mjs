import {mountApproval, reviewList} from './agent-approval.mjs';

export function mountAgentGuide(container, {copy, e, origin, authenticated, search}) {

  const query = new URLSearchParams(search);
  const tab = query.has('request') || query.get('tab') === 'review' ? 'review'
    : query.get('tab') === 'use' ? 'use' : 'overview';
  const links = {overview:'/docs?guide=agent', use:'/docs?guide=agent&tab=use', review:reviewList};
  container.innerHTML = `
    <div class="page-heading"><div>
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
      <a class="button primary" href="${e(links.use)}">${e(copy.begin)} →</a>
      <ul class="agent-services">${copy.steps.map(([title, example, text]) =>
        `<li><h3>${e(title)}</h3><p>${e(example)}</p><p>${e(text)}</p></li>`).join('')}</ul>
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
  const url = new URL('/api/v1/library/content?path=skills/opsfeast-external-agent/SKILL.md', origin).href;
  const consoleGuide = new URL('/assets/agent.md', origin).href;
  const webviewGuide = new URL('/assets/webview.md', origin).href;
  const samples = {
    url, setup:copy.setupPrompt.replace('{url}', url), prompt:copy.prompt.replace('{url}', url),
    example:copy.example.replace('{url}', consoleGuide), note:copy.noteExample.replace('{url}', consoleGuide),
    upload:copy.uploadExample.replace('{url}', consoleGuide), download:copy.downloadExample.replace('{url}', consoleGuide),
    webview:copy.webviewExample.replace('{url}', webviewGuide)
  };
  const copyButton = (key, label, primary = false) =>
    `<button class="button${primary ? ' primary' : ''}" type="button" data-copy="${key}">${e(label)}</button>`;
  const exampleKeys = ['example','note','upload','download','webview','prompt'];
  container.innerHTML = `
      <section class="panel">
        <h2>${e(copy.setupTitle)}</h2><p>${e(copy.setupHelp)}</p>
        <div class="agent-actions">
          ${copyButton('setup', copy.setupAction, true)}
          ${copyButton('url', copy.skillUrl)}
          <span role="status"></span>
        </div>
        <blockquote class="agent-prompt" data-sample="setup">${e(samples.setup).replace(e(url), `<a data-sample="url" href="${e(url)}">${e(url)}</a>`)}</blockquote>
        <p>${e(copy.setupResult)}</p>
      </section>
      <section class="panel">
        <h2>${e(copy.next)}</h2><p>${e(copy.scope)}</p>
        ${exampleKeys.map(key => {
          const check = key === 'prompt';
          const title = check ? copy.send : key === 'example' ? copy.console : copy[key];
          return `<details><summary>${e(title)}</summary>
            ${check ? `<p>${e(copy.check)}</p>` : ''}
            <blockquote data-sample="${key}">${e(samples[key])}</blockquote>
            <div class="agent-actions">
              ${copyButton(key, check ? copy.action : copy.copyExample)}
              <span role="status"></span>
            </div>
            ${check ? `<p>${e(copy.result)}</p>` : ''}
          </details>`;
        }).join('')}
        <details><summary>${e(copy.trouble)}</summary><p>${e(copy.recovery)}</p></details>
        <p>${e(copy.limit)}</p>
        <a class="button" href="${e(reviewList)}">${e(copy.tabs.review)} →</a>
      </section>`;
  for (const button of container.querySelectorAll('[data-copy]')) {
    button.addEventListener('click', async () => {
      const isUrl = button.dataset.copy === 'url';
      const key = button.dataset.copy;
      const status = button.parentElement.querySelector('[role="status"]');
      try {
        await navigator.clipboard.writeText(samples[key]);
        status.textContent = isUrl ? copy.urlDone : copy.done;
      } catch {
        status.textContent = copy.manual;
        const range = document.createRange();
        range.selectNodeContents(container.querySelector(`[data-sample="${key}"]`));
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      }
    });
  }
}
