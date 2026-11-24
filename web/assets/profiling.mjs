import c from './locales/profiling-zh-TW.mjs';
import {formatDateTime} from './i18n.mjs';

export function profilingUrl(profile, host_id, offset=0) {
  return '/api/v1/hosts/retained-observations?'+new URLSearchParams({profile,host_id,offset:String(offset)});
}

export function recipeTree(items, escape) {
  const nodes = [], recipes = new Map(), folders = new Map();
  for (const [index, item] of items.entries()) {
    const directories = item.recipe_reference.split('/').slice(0,-1);
    let children = nodes, path = '';
    for (const directory of directories) {
      path += directory + '/';
      if (!folders.has(path)) {
        const folder = {id:'folder-'+folders.size,text:escape(directory),
          icon:'w2ui-icon icon-folder',expanded:true,nodes:[]};
        folders.set(path,folder);
        children.push(folder);
      }
      children = folders.get(path).nodes;
    }
    const id = 'recipe-'+index;
    children.push({id,text:escape(item.title),
      icon:'w2ui-icon icon-page w2ui-icon-check'});
    recipes.set(id,item);
  }
  return {nodes,recipes};
}

export function retentionRows(data, keyword='', prefix='') {
  const query = keyword.trim().toLowerCase();
  let sequence = 0;
  function rows(entries, keepContext, topLevel=false) {
    const fields = entries.map(([key, field])=>{
      const container = field !== null && typeof field === 'object';
      const hit = Boolean(query) && (key.toLowerCase().includes(query) ||
        (!container && String(field).toLowerCase().includes(query)));
      return {key,field,container,hit};
    });
    const keepSiblings = keepContext || (!topLevel && fields.some(field=>field.hit && !field.container));
    const result = [];
    for (const {key,field,container,hit} of fields) {
      const index = ++sequence;
      const recid = prefix ? prefix+'-'+index : index;
      const nested = container ? Object.entries(field) : [];
      const children = container ? rows(nested,keepSiblings || hit) : [];
      const matched = hit || children.some(child=>child.matched);
      const value = container
        ? (Array.isArray(field) ? `[${nested.length}]` : `{${nested.length}}`)
        : JSON.stringify(field);
      if (!query || keepSiblings || matched) {
        result.push({recid,key,value,container,matched,w2ui:{children}});
      }
    }
    return result;
  }
  return rows(Object.entries(data),false,true);
}

function observationText(item) {
  return `${c.observedAt} ${formatDateTime(item.observed_at)} · ${c.record} ${item.record_id}`;
}

async function afterPaint() {
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
}

async function loadWidgets(document) {
  const stylesheet = document.createElement('link');
  stylesheet.rel = 'stylesheet';
  stylesheet.href = new URL('./profiling.css',import.meta.url);
  const ready = new Promise((resolve,reject) => {
    stylesheet.onload = resolve;
    stylesheet.onerror = reject;
  });
  document.head.append(stylesheet);
  try {
    const [widgets] = await Promise.all([import('./vendor/w2ui/w2ui-2.0.es6.min.mjs'),ready]);
    return widgets;
  } catch (error) {
    stylesheet.remove();
    throw error;
  }
}

export async function mountProfiling(root,{profile,host_id,e,request}) {
  root.innerHTML=`<h2>${e(c.title)}</h2><p>${e(c.intro)}</p>
    <form id="profiling-search-form" class="profiling-filter">
      <label>${e(c.filter)}
        <input id="profiling-filter" type="search" placeholder="${e(c.filterPlaceholder)}"
          aria-controls="profiling-content" autocomplete="off" disabled>
      </label>
      <button id="profiling-search" type="submit" class="button" disabled>${e(c.search)}</button>
    </form>
    <p id="profiling-status" role="status"></p>
    <div id="profiling-content" class="profiling-browser" hidden>
      <section class="profiling-tree-pane" aria-label="${e(c.recipes)}">
        <div id="profiling-tree" class="profiling-tree"></div>
        <button id="profiling-more" type="button" class="button" hidden>${e(c.more)}</button>
      </section>
      <section class="profiling-record">
        <div id="profiling-grid" class="profiling-grid" aria-label="${e(c.fields)}"></div>
        <p id="profiling-no-matches" class="field-hint" role="status" hidden>${e(c.noMatches)}</p>
        <p id="profiling-observation" class="profiling-observation field-hint"></p>
        <pre id="profiling-value" class="log-content profiling-value" hidden></pre>
      </section>
    </div>
    <button id="profiling-retry" type="button" class="button" hidden>${e(c.retry)}</button>`;
  const content=root.querySelector('#profiling-content'), status=root.querySelector('#profiling-status');
  const more=root.querySelector('#profiling-more'), retry=root.querySelector('#profiling-retry');
  const filter=root.querySelector('#profiling-filter'), treeBox=root.querySelector('#profiling-tree');
  const gridBox=root.querySelector('#profiling-grid');
  const searchButton=root.querySelector('#profiling-search');
  const noMatches=root.querySelector('#profiling-no-matches');
  const observation=root.querySelector('#profiling-observation'), fullValue=root.querySelector('#profiling-value');

  let items=[], nextOffset=0, busy=false, sidebar, grid, widgets, recipes, selectedItem, rootRows=[], query='';
  let results = new Map();

  function showRows(rows) {
    fullValue.hidden = true;
    rootRows = rows;
    grid.clear(true);
    grid.add(rootRows);
    if (query && rootRows.length) {
      expandRows(rootRows,true);
      grid.refresh();
    }
  }

  function selectRecipe(id) {
    const item = recipes.get(id);
    if (query) {
      const {recid} = results.get(item);
      grid.selectNone();
      grid.select(recid);
      gridBox.querySelector(`tr[recid="${recid}"]`)?.scrollIntoView({block:'nearest'});
      return;
    }
    selectedItem = item;
    observation.textContent = observationText(item);
    showRows(retentionRows(item.data));
  }

  function expandRows(rows, matchesOnly=false) {
    for (const row of rows) {
      if (!row.w2ui.children.length || (matchesOnly && !row.matched)) continue;
      grid.expand(row.recid,true);
      expandRows(row.w2ui.children,matchesOnly);
    }
  }

  function updateWidgets(nextItems, refreshSelection=false) {
    results = new Map();
    if (query) {
      for (const [index,item] of nextItems.entries()) {
        const recid = 'result-'+index;
        const children = retentionRows(item.data,query,recid);
        if (children.length) {
          results.set(item,{recid,key:item.recipe_reference,value:observationText(item),
            matched:true,w2ui:{children}});
        }
      }
    }
    const visibleItems = query ? [...results.keys()] : nextItems;
    const tree = recipeTree(visibleItems,e);
    recipes = tree.recipes;
    const selected = [...recipes].find(([,item])=>item===selectedItem)?.[0] ?? recipes.keys().next().value;
    if (sidebar) {
      sidebar.unselect(sidebar.selected);
      sidebar.remove(...sidebar.nodes.map(node=>node.id));
      sidebar.add(tree.nodes);
    } else {
      content.hidden = false;
      grid = new widgets.w2grid({
        name:'hostRetentionFields', msgNoRecords:c.emptyRecord,
        fixedBody:false,
        show:{toolbar:true,toolbarReload:false,toolbarSearch:false},
        toolbar:{items:[
          {id:'expand-all',type:'button',text:c.expandAll},
          {id:'collapse-all',type:'button',text:c.collapseAll},
        ]},
        columns:[
          {field:'key',text:c.field,size:'42%',render:row=>`<span title="${e(row.key)}">${e(row.key)}</span>`},
          {field:'value',text:c.value,size:'58%',render:row=>e(row.value)},
        ],
        onToolbar(event) {
          if (event.target === 'expand-all') expandRows(rootRows);
          else if (event.target === 'collapse-all') {
            for (const row of rootRows) grid.collapse(row.recid,true);
            fullValue.hidden = true;
          }
          grid.refresh();
        },
        onClick(event) {
          const row = this.get(event.detail.recid);
          fullValue.hidden = !row || row.container || row.value.length <= 100;
          fullValue.textContent = fullValue.hidden ? '' : row.value;
        },
      });
      grid.render(gridBox);
      sidebar = new widgets.w2sidebar({
        name:'hostRetentionRecipes', nodes:tree.nodes,
        onCollapse(event) { event.preventDefault(); },
        onClick(event) {
          if (recipes.has(event.target)) selectRecipe(event.target);
          else event.preventDefault();
        },
      });
      sidebar.render(treeBox);
    }
    treeBox.hidden = !selected;
    observation.hidden = Boolean(query);
    noMatches.hidden = Boolean(selected);
    if (query) {
      showRows([...results.values()]);
    } else if (selected) {
      sidebar.select(selected);
      if (refreshSelection || recipes.get(selected)!==selectedItem) selectRecipe(selected);
    }
  }

  async function readPages(all=false) {
    const nextItems = [...items];
    let offset = nextOffset;
    while (offset!==null) {
      const page = await request(profilingUrl(profile,host_id,offset));
      nextItems.push(...page.items);
      offset = page.next_offset;
      if (!all) break;
    }
    return {nextItems,offset};
  }

  async function load() {
    if(busy || nextOffset===null)return;
    busy=true;more.disabled=true;retry.hidden=true;status.textContent=c.loading;
    try {
      const {nextItems,offset}=await readPages();
      if (nextItems.length) {
        widgets ??= await loadWidgets(root.ownerDocument);
        updateWidgets(nextItems);
        filter.disabled = false;
        searchButton.disabled = false;
      }
      items=nextItems;
      nextOffset=offset;
      status.textContent=items.length ? '' : c.empty;
      more.hidden=nextOffset===null;
    }catch(error){status.textContent=error.status===401?c.login:c.unavailable;retry.hidden=false;}
    finally{busy=false;more.disabled=false;}
  }
  root.querySelector('#profiling-search-form').addEventListener('submit',async event=>{
    event.preventDefault();
    if (busy || !sidebar) return;
    const keyword = filter.value.trim();
    busy = true;
    searchButton.disabled = more.disabled = true;
    retry.hidden = true;
    status.textContent = '';
    content.setAttribute('aria-busy','true');
    try {
      widgets.w2utils.lock(content,{msg:e(c.searching),spinner:true});
      const loadingVisible = new Promise(resolve=>setTimeout(resolve,240));
      await afterPaint();
      if (keyword) {
        const {nextItems,offset} = await readPages(true);
        items = nextItems;
        nextOffset = offset;
        more.hidden = nextOffset===null;
      }
      query = keyword;
      updateWidgets(items,true);
      await Promise.all([afterPaint(),loadingVisible]);
    } catch (error) {
      status.textContent = error.status===401 ? c.login : c.searchFailed;
    } finally {
      widgets.w2utils.unlock(content);
      content.removeAttribute('aria-busy');
      searchButton.disabled = more.disabled = false;
      busy = false;
    }
  });
  more.addEventListener('click',load);
  retry.addEventListener('click',load);
  await load();
}
