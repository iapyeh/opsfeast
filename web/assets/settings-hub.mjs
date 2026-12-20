import {workspaceUrl} from './workspace.mjs';

export function renderParameterGuide({profile,root,m,e}) {
  const c=m.settings;
  return `<section class="panel parameter-guide"><h2>${e(c.parametersWhere)}</h2><p>${e(c.parametersOwnership)}</p>${profile?'':`<p>${e(m.profiles.none)} <a href="/settings/profiles">${e(c.parametersChooseProfile)} →</a></p>`}<p>${e(c.parametersFile)} <code>${e(root?root+'/hosts.yaml':c.parametersGenericPath)}</code></p><p class="detail-note">${e(c.parametersNoEditor)}</p><ol>${c.parametersSteps.map(text=>`<li>${e(text)}</li>`).join('')}</ol><h3>${e(c.parametersExample)}</h3><pre class="log-content">${e(c.parametersYaml)}</pre><p>${e(c.parametersPrecedence)}</p><a class="button" href="/docs?doc=docs/recipe-sources.md">${e(c.parametersGuide)} →</a></section>`;
}

export function profileChildren(profile,{m,e,catalog,defaultProfile=profile}) {
  return `<div class="profile-settings-children">${catalog.categories.filter(category=>category.parent==='profiles'&&(category.id!=='hosts'||profile===defaultProfile)).map(category=>`<a class="profile-setting-child" href="${e(workspaceUrl(category.route,profile))}"><strong>${e(m.settings.categories[category.id].title)}</strong><span>${e(m.settings.categories[category.id].text)}</span><small>${e(category.id==='parameters'?m.settings.parametersHelpLabel:category.status==='planned'?m.settings.planned:category.id==='recipes'?m.settings.readOnly:m.settings.available)}</small></a>`).join('')}</div>`;
}

export function renderSettingsTree(catalog,profiles,{m,e}) {
  const profile=profiles?.default_profile;
  const {categories,hub}=m.settings;
  const roots=catalog.categories.filter(item=>item.parent===null);
  const manager=roots.find(item=>item.id==='profiles');
  function row(item){
    const owned=item.parent==='profiles';
    const href=owned?workspaceUrl(item.route,profile):item.route;
    const text=categories[item.id];
    const action=item.id==='parameters'?hub.guide:item.status==='planned'?hub.planned:
      ['recipes','bundle-recipes'].includes(item.id)?hub.read:hub.open;
    return `<li><a class="setting-row" href="${e(href)}">
      <span><strong>${e(text.title)}</strong><span class="setting-description">${e(hub.descriptions[item.id]||text.text)}</span></span>
      <span class="setting-action">${e(action)}<span aria-hidden="true"> →</span></span>
    </a></li>`;
  }
  const shared=roots.filter(item=>item!==manager);
  const children=catalog.categories.filter(item=>item.parent==='profiles');
  return `<section aria-labelledby="shared-settings">
    <h2 id="shared-settings">${e(hub.installation)}</h2><p>${e(hub.installationHint)}</p>
    <ul class="setting-rows">${shared.map(row).join('')}</ul>
  </section>
  ${manager?`<section aria-labelledby="owned-settings">
    <div class="setting-heading"><h2 id="owned-settings">${e(hub.profile)}</h2>
      <a href="${e(manager.route)}">${e(hub.manage)}</a></div>
    ${profile?`<p>${e(m.profiles.current)}：<strong>${e(profile)}</strong></p>
      <ul class="setting-rows">${children.map(row).join('')}</ul>`
      :`<p role="status">${e(profiles?m.profiles.empty:m.profiles.loginRequired)}</p>`}
  </section>`:''}`;
}

export function mountSettingsHub(root,{m,e,catalog,profiles}) {
  root.innerHTML=renderSettingsTree(catalog,profiles,{m,e});
}
