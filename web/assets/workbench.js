"use strict";
import {operationalSearch,pinnedFetch,profileMismatch} from "./default-profile.mjs";
import {uiIcon} from "./ui-icons.mjs";
import {getMessages, readLocale, saveLocale, supportedLocales, translate} from "./i18n.mjs";
import {mountSiteSettings} from "./site-settings.mjs";
import {mountProfiles} from "./profiles-settings.mjs";
import {mountWorkspace, workspacePaths, workspaceCopy, mountSidebarToggle, mountMobileMenu, renderShellWarnings} from "./workspace.mjs";
import {siteAssetUrl} from "./site-assets.mjs";
import {loginDestination} from "./login-navigation.mjs";
import {mountAgentGuide} from "./agent-guide.mjs";
import {mountFirstUse} from "./first-use.mjs";
import {mountVersions} from "./updates.mjs";
import {mountExecutionSettings} from "./execution-settings.mjs";
import {mountSettingsHub, renderParameterGuide} from "./settings-hub.mjs";
import {mountHostManager} from "./host-manager.mjs";

let storage;
try { storage = window.localStorage; } catch { /* Private/restricted browser storage. */ }
const locale = readLocale(storage, navigator.languages || [navigator.language]);
const m = getMessages(locale), s = m.shell, a = m.auth;
const t = (key, values) => translate(locale, key, values);
// Escape every translated string before inserting it into the authored templates.
const e = value => String(value).replace(/[&<>"']/g, char => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[char]));
let authState={configured:false,authenticated:false,unavailable:true};
try {
  const response=await fetch('/api/v1/auth/status');
  if(response.ok)authState=await response.json();
} catch { /* No fabricated login state when the server is unavailable. */ }
let profileState=null;
if(authState.authenticated){
  try{const response=await fetch('/api/v1/profiles');if(response.ok)profileState=await response.json();}catch{}
}
let site;
let siteLoadFailed = false;
try {
  const response = await fetch("/api/v1/site");
  if (!response.ok) throw new Error("site_unavailable");
  site = await response.json();
} catch {
  siteLoadFailed = true;
  site = {site_name:null, slogan:"", logo:null, avatar:null};
}
let siteName = site.site_name || m.site.defaultName;
let siteSlogan = site.slogan || m.site.defaultSlogan;
const logo = () => `<img class="site-logo" src="${siteAssetUrl(site, "logo")}" width="36" height="36" alt="${e(m.site.logoAlt)}">`;
const path = location.pathname;
if(path==='/settings'){
  const query=new URLSearchParams(location.search);
  if(query.has('profile')){query.delete('profile');history.replaceState(null,'',path+(query.size?'?'+query:'')+location.hash);}
}
let profileLinkReset=false;
if(!path.startsWith('/settings')&&profileState?.default_profile){
  const normalized=operationalSearch(path,location.search,profileState.default_profile);
  profileLinkReset=profileMismatch(location.search,profileState.default_profile);
  if(normalized!==location.search)history.replaceState(null,'',path+normalized+location.hash);
  window.fetch=pinnedFetch(window.fetch.bind(window),profileState.default_profile,{origin:location.origin,onChanged:()=>{
    if(document.querySelector('#profile-changed-warning'))return;
    document.querySelectorAll('button,input,select,textarea').forEach(node=>node.disabled=true);
    const warning=document.createElement('p');warning.id='profile-changed-warning';warning.role='alert';warning.className='notice';
    warning.textContent='預設 Profile 已變更。為避免操作到不同環境，請重新載入頁面；本次操作不會自動重試。 ';
    const reload=document.createElement('a');reload.href=path;reload.textContent='重新載入';warning.append(reload);
    document.querySelector('main')?.prepend(warning);
  }});
}

const agentGuide = path === "/docs" && new URLSearchParams(location.search).get("guide") === "agent";
const key = agentGuide ? "agent" : path === "/workspace" ? "home" : path === "/settings/site" ? "site" : path.slice(1);
const settingsPage = path === "/settings" || path.startsWith("/settings/");
const settingsCategory = path.startsWith("/settings/") ? path.split("/")[2] : null;
let settingsCatalog = null;
if (settingsPage) {
  try {
    const response = await fetch("/api/v1/settings/catalog");
    if (!response.ok) throw new Error("catalog_unavailable");
    settingsCatalog = await response.json();
  } catch { /* Show unavailability explicitly instead of inventing capabilities. */ }
}
const firstUsePage=path==="/setup" || (["/","/login"].includes(path)&&!authState.unavailable&&!authState.configured);
const publicPage = firstUsePage || path === "/" || path === "/login";
const title = path === "/sarif" ? "SARIF 弱點與維運報告" : agentGuide ? s.agent : workspacePaths.includes(path) ? workspaceCopy.titles[path] : path === "/" ? s.entry : path === "/login" ? a.loginTitle : settingsPage ? (m.settings.categories[settingsCategory]?.title || m.settings.title) : path === "/hosts" ? s.hosts : s.home;
document.documentElement.lang = locale;
document.title = `${siteName} · ${title}`;
document.querySelector('link[rel="icon"]').href = siteAssetUrl(site, "logo");

function brand(home = "/") {
  return `<a class="brand owner-brand" href="${home}">${logo()}<span class="site-brand-text">${e(siteName)}<span class="brand-sub">${e(siteSlogan)}</span></span></a>`;
}
function languageControl() {
  return `<label class="language-control" title="${e(s.languageHint)}"><span>${e(s.language)}</span><select id="language" aria-label="${e(s.language)}">${supportedLocales.map(code => `<option value="${e(code)}">${e(getMessages(code).languageName)}</option>`).join("")}</select></label>`;
}
function footer() {
  const modified = document.querySelector('meta[name="opsfeast-last-modified"]').content;
  return `<footer><span><img class="product-attribution" src="/assets/mark.svg" width="14" height="14" alt=""><span class="product-credit">${e(m.site.poweredBy)}</span> <span class="footer-dot">·</span> ${e(siteSlogan)}</span><span>${e(s.localPreview)} <span class="footer-dot">/</span> <time>${e(t("shell.modified", {time:modified}))}</time></span></footer>`;
}
const notice=()=>renderShellWarnings({profileLinkReset,siteLoadFailed,m,e});
function publicView() {
  const login = path === "/login";
  return `<div class="public-shell"><a class="skip" href="#main">${e(s.skip)}</a><header class="public-header">${brand()}<nav class="public-nav"><a href="/learn">${e(s.learn)}</a><a href="/docs">${e(s.docs)}</a><a href="/settings">${e(m.settings.title)}</a>${languageControl()}<span class="preview-pill">${e(s.guest)}</span></nav></header><main id="main" tabindex="-1">${notice()}<div class="public-content ${login ? "login-layout" : "welcome-layout"}"><section class="public-intro">${login ? `<img class="login-avatar" src="${siteAssetUrl(site, "avatar")}" alt="${e(m.site.avatarAlt)}">` : ""}<h1>${e(siteName)}</h1><p class="public-description">${e(siteSlogan)}</p>${login ? `<a class="public-back" href="/">← ${e(a.back)}</a>` : `<div class="public-actions"><a class="button primary" href="/login">${e(a.loginAction)} <span>↗</span></a></div>`}</section>${login ? loginCard() : welcomeCard()}<div class="public-features">${a.features.map(([name, text], i) => `<div><span>0${i+1}</span><strong>${e(name)}</strong><p>${e(text)}</p></div>`).join("")}</div></div><p class="public-boundary">${e(login ? a.accountNote : a.publicNote)}</p>${footer()}</main></div>`;
}
function welcomeCard() {
  return `<section class="welcome-card guardian-card"><div class="panel-heading"><span class="entry-kicker">${e(m.site.guardian)}</span><span class="welcome-symbol">◇</span></div><img class="site-avatar${site.avatar ? "" : " default-avatar"}" src="${siteAssetUrl(site, "avatar")}" alt="${e(m.site.avatarAlt)}">${site.avatar ? "" : `<p class="default-avatar-note">${e(m.site.avatarEmpty)}</p><a class="guardian-action" href="/settings/site">${e(m.site.avatarAction)} ↗</a>`}</section>`;
}
function loginCard() {
  const ready=authState.configured&&!authState.unavailable;
  return `<section class="login-card"><div class="login-card-heading">${logo()}<span class="subtle-tag">${e(ready?m.admin.signIn:m.admin.unconfigured)}</span></div><h2>${e(a.loginTitle)}</h2><p class="field-hint">${e(authState.unavailable?m.admin.unavailable:ready?m.admin.loginHint:m.admin.notReady)}</p><form id="login-form"><label for="account">${e(a.account)}</label><input id="account" type="text" autocomplete="username" required maxlength="64" ${ready?'':'disabled'}><label for="password">${e(a.password)}</label><input id="password" type="password" autocomplete="current-password" required ${ready?'':'disabled'}><button id="login-submit" class="button primary login-preview" type="submit" ${ready?'':'disabled'}>${e(m.admin.signIn)} ↗</button></form><p id="login-status" role="status" class="preview-hint"></p><details class="account-help"><summary>${e(m.admin.recoveryTitle)}</summary><p class="field-hint">${e(m.admin.recoveryHint)}</p></details></section>`;
}
function profileLabel() {
  if(!authState.authenticated)return s.noProfile;
  if(!profileState)return m.profiles.unknown;
  return profileState.default_profile||m.profiles.none;
}
function sidebarView() {
  const links = [["home", "/workspace", "home"], ["hosts", "/hosts", "hosts"], ["recipes", "/recipes", "recipes"], ["recipe-plate", "/recipe-plate", "plate"], ["logs", "/logs", "logs"], ["sarif", "/sarif", "sarif"], ["work", "/work", "work"], ["apps", "/apps", "apps"], ["settings", "/settings", "settings"]];
  function nav([id, href, icon]) {
    const label = id === "sarif" ? "SARIF 弱點與維運報告" : id === "settings" ? m.settings.title : (workspaceCopy.nav[id] || s[id]);
    const active = key === id || id === "recipes" && (path === "/recipes/data" || path === "/retention") || id === "settings" && settingsPage;
    return `<a href="${href}" title="${e(label)}"${active ? ' class="active" aria-current="page"' : ""}>
      <span class="nav-icon">${uiIcon(icon)}</span><span class="sidebar-link-label">${e(label)}</span>
    </a>`;
  }
  return `<aside class="sidebar" id="workspace-sidebar" aria-label="${e(s.navigation)}">
    <div class="sidebar-heading">${brand("/workspace")}
      <button class="mobile-menu button" type="button" aria-controls="workspace-links reference-links" aria-expanded="false">${e(s.navigation)}</button>
      <button class="sidebar-toggle" id="sidebar-toggle" type="button" aria-controls="workspace-sidebar"></button>
    </div>
    <div class="workspace"><span class="workspace-icon">O</span><div>${e(s.workspace)}<small data-current-profile>${e(profileLabel())}</small></div></div>
    <div class="nav-label">${e(s.area)}</div><nav id="workspace-links" aria-label="${e(s.area)}">${links.map(nav).join("")}</nav>
    <div class="nav-label second-label">${e(s.reference)}</div><nav id="reference-links" aria-label="${e(s.reference)}">${[["learn", "/learn", "learn"], ["docs", "/docs", "docs"], ["skills", "/skills", "skills"], ["agent", "/docs?guide=agent", "agent"]].map(nav).join("")}</nav>
    <div class="sidebar-bottom"><span class="status-dot"></span>${e(s.local)}<small>${e(s.server)}</small></div>
  </aside>`;
}

function workspaceView() {
  return `<a class="skip" href="#main">${e(s.skip)}</a>${sidebarView()}<div class="shell"><header class="topbar">${authState.authenticated?`<div class="topbar-profile">Profile <strong data-current-profile>${e(profileLabel())}</strong></div>`:''}<nav class="breadcrumb" aria-label="${e(s.area)}"><a href="/workspace">${e(s.area)}</a><span>/</span><strong>${e(title)}</strong></nav><div class="topbar-right">${languageControl()}<span class="preview-pill">${e(authState.authenticated?t("admin.authenticated",{username:authState.username}):s.user)}</span>${authState.authenticated?`<button id="logout" class="logout-button" type="button">${e(m.admin.logout)}</button>`:""}</div></header><main id="main" tabindex="-1">${notice()}${(workspacePaths.includes(path)||path==="/hosts"||path==="/sarif") ? `<section id="roadmap-view"></section>` : key === "site" ? `<section id="site-settings"></section>` : settingsCategory === "profiles" ? `<section id="profile-settings"></section>` : settingsPage ? settingsView() : ""}${footer()}</main></div>`;
}
function settingsView() {
  const c = m.settings;
  const header = !settingsCategory ? `<h1 class="settings-title">${e(c.title)}</h1>` : `<div class="page-heading"><div><h1>${e(settingsCategory ? c.categories[settingsCategory].title : c.title)}</h1><p class="intro">${e(settingsCategory ? c.categories[settingsCategory].text : c.intro)}</p></div></div>`;
  if (!settingsCatalog) return header + `<div class="detail-note" role="status">${e(c.catalogError)}</div>`;
  if(["recipes","bundle-recipes"].includes(settingsCategory))return `<section id="settings-recipe-list"></section>`;
  if(settingsCategory==="hosts")return header+`<section class="panel"><p>${e(m.hostManagement.intro)}</p><a class="button primary" href="${e("/hosts"+location.search)}">${e(m.hostManagement.title)} →</a></section>`;
  if(settingsCategory==='execution')return header+`<section id="execution-settings"></section>`;
  if(settingsCategory==='parameters'){
    const profile=new URLSearchParams(location.search).get('profile')||profileState?.default_profile;
    const selected=profileState?.profiles.find(row=>row.name===profile);
    if(profileState&&profile&&!selected)return header+`<p role="alert">${e(m.profiles.failed)}</p>`;
    return header+renderParameterGuide({profile,root:selected?.root,m,e});
  }
  if (settingsCategory) {
    const category = c.categories[settingsCategory];
    return header + `<div class="settings-category-state"><span class="subtle-tag">${e(c.planned)}</span><span>${e(c.profile)}</span></div><div class="detail-note">${e(c.pending)}</div><section class="panel settings-contract"><h2>${e(c.boundaries)}</h2><p>${e(category.detail)}</p><ul>${category.rules.map(rule => `<li>${e(rule)}</li>`).join("")}</ul><p class="settings-shared-rule">${e(c.principle)}</p></section>`;
  }
  return `<div class="settings-home">${header}<div id="settings-hierarchy"></div>
    ${authState.authenticated?'<section id="installed-versions" aria-labelledby="version-title"></section>':''}
    <p class="settings-policy">${e(c.principle)}</p></div>`;
}
function setBreadcrumb(parts) {
  const breadcrumb=document.querySelector('.breadcrumb');
  if(!breadcrumb)return;
  breadcrumb.innerHTML=`<a href="/workspace">${e(s.area)}</a>`+parts.map(part=>`<span>/</span>${part.url?`<a href="${e(part.url)}">${e(part.label)}</a>`:`<strong>${e(part.label)}</strong>`}`).join('');
  document.title=`${siteName} · ${parts.map(part=>part.label).join(' / ')}`;
}

// Shell templates render separately from authenticated, read-only workspace data.
document.getElementById("app").innerHTML = firstUsePage ? `<div class="public-shell setup-shell"><header class="public-header"><a class="setup-brand" href="/">${e(m.firstUse.brand)}</a>${languageControl()}</header><main id="main"><div class="setup-heading"><h1>${e(m.firstUse.title)}</h1><p>${e(m.firstUse.intro)}</p></div><div id="first-use"></div>${footer()}</main></div>` : publicPage ? publicView() : workspaceView();
if (!publicPage) {
  mountMobileMenu(document.querySelector(".mobile-menu"));
  mountSidebarToggle(document.getElementById("workspace-sidebar"), document.getElementById("sidebar-toggle"), {storage, labels:s});
}
if(firstUsePage){if(path!=="/setup")history.replaceState(null,"","/setup");document.title=`${m.firstUse.title} · OpsFeast`;mountFirstUse(document.getElementById("first-use"),{m,e,origin:location.origin,port:location.port});}
if(settingsCategory){
  const selectedProfile=new URLSearchParams(location.search).get('profile')||profileState?.default_profile;
  const owned=settingsCatalog?.categories.find(category=>category.id===settingsCategory)?.parent==='profiles';
  const trail=[{label:m.settings.title,url:"/settings"}];
  if(owned){
    trail.push({label:m.profiles.title,url:"/settings/profiles"});
    if(selectedProfile&&selectedProfile!==profileState?.default_profile)trail.push({label:selectedProfile});
  }
  setBreadcrumb([...trail,{label:m.settings.categories[settingsCategory]?.title||m.settings.title}]);
}
document.getElementById("language").value = locale;
document.getElementById("language").addEventListener("change", event => {
  saveLocale(storage, event.target.value);
  location.reload();
});
if(path==="/sarif") {
  const {mountSarif} = await import("./sarif.mjs");
  mountSarif(document.getElementById("roadmap-view"), {profile:profileState?.default_profile,search:location.search});
}
if(path==="/hosts") mountHostManager(document.getElementById("roadmap-view"),{m,e,search:location.search,setBreadcrumb});
if (agentGuide) mountAgentGuide(document.getElementById("roadmap-view"), {copy:m.agentGuide, e, origin:location.origin, authenticated:authState.authenticated, search:location.search});
else if (workspacePaths.includes(path)) mountWorkspace(document.getElementById("roadmap-view"), {path,e,siteName,search:location.search,profiles:profileState});
if (settingsPage&&!settingsCategory&&settingsCatalog) {
  if(authState.authenticated) mountVersions(document.getElementById("installed-versions"), {e});
  if(settingsCatalog) mountSettingsHub(document.getElementById("settings-hierarchy"), {m,e,catalog:settingsCatalog,profiles:profileState,search:location.search});
}
if (["recipes","bundle-recipes"].includes(settingsCategory)) mountWorkspace(document.getElementById("settings-recipe-list"), {path:"/recipes",e,siteName,search:location.search,profiles:profileState,recipeScope:settingsCategory==="bundle-recipes"?"bundle":"user"});
if (key === "site") mountSiteSettings(document.getElementById("site-settings"), {m, e, site, siteName, authState});
if (settingsCategory === "execution") mountExecutionSettings(document.getElementById("execution-settings"),{e});
if (settingsCategory === "profiles") mountProfiles(document.getElementById("profile-settings"), {m,e,authState});
window.addEventListener("opsfeast:site-updated", event => {
  site = event.detail;
  siteName = site.site_name || m.site.defaultName;
  siteSlogan = site.slogan || m.site.defaultSlogan;
  document.title = `${siteName} · ${title}`;
  document.querySelectorAll(".owner-brand").forEach(element => {
    element.innerHTML = `${logo()}<span class="site-brand-text">${e(siteName)}<span class="brand-sub">${e(siteSlogan)}</span></span>`;
  });
  document.querySelector("footer").outerHTML = footer();
  document.querySelector('link[rel="icon"]').href = siteAssetUrl(site, "logo");
});

if(path==='/login'&&!firstUsePage) {
  document.getElementById('login-form').addEventListener('submit',async event=>{
    event.preventDefault();
    const status=document.getElementById('login-status'),button=document.getElementById('login-submit');
    button.disabled=true;
    try{
      const response=await fetch('/api/v1/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:document.getElementById('account').value.trim(),password:document.getElementById('password').value})});
      document.getElementById('password').value='';
      if(!response.ok){status.textContent=response.status===429?m.admin.limited:m.admin.loginFailed;button.disabled=false;return;}
      location.href=loginDestination(location.search);
    }catch{status.textContent=m.admin.unavailable;button.disabled=false;}
  });
}
document.getElementById('logout')?.addEventListener('click',async()=>{
  const response=await fetch('/api/v1/auth/logout',{method:'POST'});
  if(response.ok)location.href='/';
});
window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
function updateProfileLabels(name){
  for(const label of document.querySelectorAll('[data-current-profile]'))label.textContent=name||m.profiles.none;
}
window.addEventListener('opsfeast:profile-state',event=>updateProfileLabels(event.detail.default_profile));
window.addEventListener('opsfeast:profile-view',event=>updateProfileLabels(event.detail.profile));
