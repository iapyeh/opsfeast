"""Profile-local recipe categorization and reusable plate definitions 0.2.0.

Presentation and Web plate selection policy; never grants execution authority.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from . import ConfigError
from .core import Instance
from .identity import _locked
from .site import SiteConflict, _atomic

VERSION='0.2.0'
FILENAME='recipe-menu.json'
OVERVIEW_MEAL='bundle:inventory-overview'
OVERVIEW_RECIPE='system/inventory/overview'
BUILTIN={'hardware','storage','software','network','workloads','identity','observability','analysis','reports','custom'}
BUILTIN_TITLES={'硬體與環境','儲存與檔案系統','作業系統與軟體','網路與通訊','服務與工作負載','身分與存取','日誌與監控','基準與異常分析','報告與成果','其他／未分類'}


class MenuError(ConfigError):
    """Fixed safe reason; no private source/credential exception strings."""


def is_overview(reference):
    return reference in (OVERVIEW_MEAL, OVERVIEW_RECIPE, 'inventory-overview',
                         'bundle:'+OVERVIEW_RECIPE)


def text(value,limit=120):
    if not isinstance(value,str) or not value.strip() or value!=value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise MenuError('invalid_menu_text')
    try:value.encode('utf-8')
    except UnicodeError:raise MenuError('invalid_menu_text') from None
    return value


def references(values):
    from recipe_settings import reference
    if not isinstance(values,list) or len(values)>100 or len(set(v for v in values if isinstance(v,str)))!=len(values):
        raise MenuError('invalid_recipe_references')
    try:
        if any(not isinstance(v,str) or reference(v)!=v for v in values):raise ValueError()
    except (ConfigError,ValueError):raise MenuError('exact_recipe_references_required') from None
    return values


def _validate(data):
    required={'schema_version','categories','assignments','sets'}
    if not isinstance(data,dict) or not required <= set(data) or set(data)-required-{'meal_assignments','disabled','removed_bundle_meals'} or data['schema_version']!=VERSION:
        raise MenuError('invalid_menu_preferences')
    meal_assignments=data.setdefault('meal_assignments',{})
    disabled=data.setdefault('disabled',{'recipe':[],'meal':[]})
    removed=data.setdefault('removed_bundle_meals',[])
    meal_ids(removed)
    if any(not ref.startswith('bundle:') for ref in removed):
        raise MenuError('invalid_menu_preferences')
    if not isinstance(meal_assignments,dict) or len(meal_assignments)>1000 or not isinstance(disabled,dict) or set(disabled)!={'recipe','meal'}:
        raise MenuError('invalid_menu_preferences')
    for kind,entries in disabled.items():
        if not isinstance(entries,list) or len(entries)>1000 or any(not isinstance(ref,str) for ref in entries) or len(set(entries))!=len(entries):
            raise MenuError('invalid_menu_preferences')
        for ref in entries:
            if kind=='recipe':references([ref])
            else:text(ref)
    if not isinstance(data['categories'],list) or len(data['categories'])>64 or not isinstance(data['assignments'],dict) or len(data['assignments'])>1000 or not isinstance(data['sets'],list) or len(data['sets'])>100:
        raise MenuError('menu_preferences_limit')
    ids=set(BUILTIN);titles=set()
    for category in data['categories']:
        if not isinstance(category,dict) or set(category)!={'id','title','description'}:raise MenuError('invalid_category')
        identifier=text(category['id']);title=text(category['title'])
        if not identifier.startswith('user-') or identifier in ids or title.casefold() in titles:raise MenuError('duplicate_category')
        ids.add(identifier);titles.add(title.casefold())
        if not isinstance(category['description'],str) or len(category['description'])>2000:raise MenuError('invalid_category_description')
    for ref in data['assignments']:references([ref])
    for ref in meal_assignments:text(ref)
    for assigned in [*data['assignments'].values(),*meal_assignments.values()]:
        if not isinstance(assigned,list) or len(assigned)>len(ids) or any(not isinstance(i,str) or i not in ids for i in assigned) or len(set(assigned))!=len(assigned):
            raise MenuError('invalid_category_assignment')
    seen=set()
    for saved in data['sets']:
        if not isinstance(saved,dict) or set(saved)!={'id','title','description','recipes','meals','selections'}:raise MenuError('invalid_user_set')
        identifier=text(saved['id'])
        if identifier in seen or identifier in removed:raise MenuError('duplicate_user_set')
        seen.add(identifier);text(saved['title'])
        if not isinstance(saved['description'],str) or len(saved['description'])>2000:raise MenuError('invalid_set_description')
        references(saved['recipes'])
        meal_ids(saved['meals'])
        selections=saved['selections']
        if not isinstance(selections,dict) or set(selections)-set(saved['recipes']):raise MenuError('invalid_set_selections')
        for selection in selections.values():
            if not isinstance(selection,dict) or len(selection)!=1 or set(selection)-{'jobs','properties'}:raise MenuError('invalid_set_selections')
            values=next(iter(selection.values()))
            if not isinstance(values,list) or not values or len(values)>500 or any(not isinstance(v,str) or not v for v in values) or len(set(values))!=len(values):raise MenuError('invalid_set_selections')
    validate_graph(data['sets'],removed)
    try:json.dumps(data,ensure_ascii=False,allow_nan=False).encode('utf-8')
    except (ValueError,UnicodeError):raise MenuError('invalid_menu_text') from None
    return data


def _read(root):
    path=root/FILENAME
    if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_size>1024*1024)):
        raise MenuError('invalid_menu_preferences_file')
    raw=path.read_bytes() if path.exists() else b''
    try:data=json.loads(raw) if raw else {'schema_version':VERSION,'categories':[],'assignments':{},'sets':[]}
    except (ValueError,UnicodeError):raise MenuError('invalid_menu_preferences_file') from None
    revision=hashlib.sha256(str(root).encode()+b'\0'+raw).hexdigest()
    return _validate(data),revision,raw


def inspect(profile):
    data,revision,_=_read(profile.root)
    return {**deepcopy(data),'revision':revision,'profile':profile.name,
            'scope_id':hashlib.sha256(str(profile.root).encode()).hexdigest()}


def execution_preferences(root):
    """Read the same Profile-local meal settings from an already resolved root."""
    data,revision,_=_read(Path(root))
    return data,revision


def mutate(product,*,profile,expected_revision,action,changes):
    if not isinstance(changes,dict):raise MenuError('menu_changes_object_required')
    with _locked(Path(product)/'.opsfeast-profiles.json'):
        selected=Instance.open(product).profile(profile)
        with _locked(selected.root/FILENAME):
            data,revision,raw=_read(selected.root)
            if revision!=expected_revision:raise SiteConflict('menu preferences changed; reload')
            if action in ('category.create','category.update'):
                allowed={'title','description'}|({'id'} if action.endswith('update') else set())
                if set(changes)!=allowed:raise MenuError('invalid_category_fields')
                title=text(changes['title']);identifier=changes.get('id')
                if title in BUILTIN_TITLES:raise MenuError('category_title_reserved_for_bundle')
                if any(c['title'].casefold()==title.casefold() and c['id']!=identifier for c in data['categories']):raise MenuError('duplicate_category')
                if action.endswith('create'):
                    identifier='user-'+str(uuid4());data['categories'].append({'id':identifier,'title':title,'description':changes['description']})
                else:
                    target=next((c for c in data['categories'] if c['id']==identifier),None)
                    if target is None:raise MenuError('user_category_not_found')
                    target.update(title=title,description=changes['description'])
            elif action in ('recipe.categories','recipe.enabled','meal.enabled'):
                kind,field=action.split('.')
                if set(changes)!={'reference',field}:raise MenuError('invalid_assignment_fields')
                ref=changes['reference']
                if kind=='recipe':
                    references([ref])
                    from recipe_catalog import catalog
                    if not any(item['reference']==ref for item in catalog(selected.root)['recipes']):
                        raise MenuError('unknown_recipe_reference')
                elif text(ref) not in meal_catalog(data['sets'],data['removed_bundle_meals']):
                    raise MenuError('unknown_meal_reference')
                if field=='categories':
                    assignments=data['assignments']
                    if changes[field] is None:assignments.pop(ref,None)
                    else:assignments[ref]=changes[field]
                else:
                    if type(changes[field]) is not bool:raise MenuError('invalid_menu_enabled')
                    disabled=set(data['disabled'][kind])
                    if changes[field]:disabled.discard(ref)
                    else:disabled.add(ref)
                    data['disabled'][kind]=sorted(disabled)
            elif action in ('set.create','set.update'):
                allowed={'title','description','recipes','meals','selections'}|({'id'} if action=='set.update' else set())
                if set(changes)!=allowed:raise MenuError('invalid_set_fields')
                target=None
                current={}
                if action=='set.update':
                    target=next((s for s in data['sets'] if s['id']==changes['id']),None)
                    identifier=text(changes['id'])
                    current=meal_catalog(data['sets'],data['removed_bundle_meals']).get(identifier)
                    if current is None:
                        raise MenuError('unknown_meal_reference')
                references(changes['recipes']);meal_ids(changes['meals'])
                if set(changes['meals'])-set(current.get('meals',())):
                    raise MenuError('nested_meal_members_not_supported')
                if action=='set.create' and not changes['recipes'] and not changes['meals']:raise MenuError('user_set_requires_members')
                from recipe_catalog import catalog
                available={r['reference']:r for r in catalog(selected.root)['recipes'] if r['runnable']}
                if any(ref not in available for ref in changes['recipes']):raise MenuError('set_contains_unavailable_recipes')
                if any('targets' in available[ref]['descriptor'] for ref in changes['recipes']):
                    raise MenuError('host_recipe_requires_host_page')
                if any(is_overview(ref) or available[ref]['descriptor'].get('runner',{}).get('contract')=='recipe-meal'
                       for ref in set(changes['recipes'])-set(current.get('recipes',()))):
                    raise MenuError('nested_meal_members_not_supported')
                if not isinstance(changes['selections'],dict) or set(changes['selections'])-set(changes['recipes']):raise MenuError('invalid_set_selections')
                from .recipe_runs import inventory_selection
                for ref,selection in changes['selections'].items():
                    if selection is None:raise MenuError('invalid_set_selections')
                    item=available[ref];inventory_selection(item['descriptor'],Path(item['directory']),selection)
                if target is None:
                    if action=='set.create':changes={'id':str(uuid4()),**changes}
                    data['sets'].append(changes)
                else:target.update(changes)
            elif action=='set.delete':
                if set(changes)!={'id'}:raise MenuError('invalid_set_fields')
                identifier=text(changes['id'])
                if identifier not in meal_catalog(data['sets'],data['removed_bundle_meals']):
                    raise MenuError('unknown_meal_reference')
                if identifier.startswith('bundle:'):
                    data['removed_bundle_meals'].append(identifier)
                data['sets']=[s for s in data['sets'] if s['id']!=identifier]
                data['meal_assignments'].pop(changes['id'],None)
                data['disabled']['meal']=[ref for ref in data['disabled']['meal'] if ref!=changes['id']]
                for saved in data['sets']:
                    saved['meals']=[identifier for identifier in saved['meals'] if identifier!=changes['id']]
                    if identifier==OVERVIEW_MEAL:
                        saved['recipes']=[ref for ref in saved['recipes'] if not is_overview(ref)]
                        saved['selections']={ref:scope for ref,scope in saved['selections'].items() if not is_overview(ref)}
            else:raise MenuError('invalid_menu_action')
            _validate(data)
            encoded=(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
            if len(encoded)>1024*1024:raise MenuError('menu_preferences_limit')
            backups=selected.root/'.recipe-menu-backups'
            if backups.is_symlink() or (backups.exists() and not backups.is_dir()):raise MenuError('invalid_menu_backup_directory')
            if raw:
                backups.mkdir(mode=0o700,exist_ok=True)
                _atomic(backups/(str(uuid4())+'.json'),raw)
            # Preserve non-cooperating edits observed during validation.
            if _read(selected.root)[1]!=revision:raise SiteConflict('menu preferences changed while saving')
            _atomic(selected.root/FILENAME,encoded)
            return inspect(selected)


def meal_ids(values):
    if not isinstance(values,list) or len(values)>100 or any(not isinstance(v,str) or not v for v in values) or len(set(values))!=len(values):
        raise MenuError('invalid_meal_references')


def meal_catalog(user_sets,removed=()):
    from .recipe_menu import bundle_sets
    bundled={s['id']:s for s in bundle_sets()}
    return {s['id']:s for s in [*bundled.values(),*user_sets]
            if s['id'] not in removed and (not s['id'].startswith('bundle:') or s['id'] in bundled)}


def validate_graph(user_sets,removed=()):
    catalog=meal_catalog(user_sets,removed)
    visiting=set();done=set()
    def visit(identifier):
        if identifier in visiting:raise MenuError('cyclic_meal_reference')
        if identifier not in catalog:raise MenuError('unknown_meal_reference')
        if identifier in done:return
        visiting.add(identifier)
        for child in catalog[identifier]['meals']:visit(child)
        if any(is_overview(ref) for ref in catalog[identifier]['recipes']):
            visit(OVERVIEW_MEAL)
        visiting.remove(identifier);done.add(identifier)
    for identifier in catalog:visit(identifier)


def expand(profile, recipes, meals):
    """Resolve current meal references and union scopes; no execution or writes."""
    return expand_at_root(profile.root,recipes,meals)


def expand_at_root(root, recipes, meals, *, settings=None):
    meal_ids(meals)
    saved,revision=settings if settings is not None else execution_preferences(root)
    catalog=meal_catalog(saved['sets'],saved['removed_bundle_meals'])
    from recipe_catalog import choose
    from .recipe_runs import inventory_selection
    choices={};items={}
    def item_for(ref):
        if ref not in items:items[ref]=choose(root,ref)
        return items[ref]

    def add(choice):
        ref=choice['reference']
        if is_overview(ref):
            fields=None
            parent=item_for(OVERVIEW_RECIPE)
            from recipe_inputs import prepare_vars
            prepare_vars(parent['descriptor'],{}, {},choice['vars'])
            if choice.get('inventory_selection') is not None:
                fields=set(inventory_selection(parent['descriptor'],Path(parent['directory']),choice['inventory_selection'])['properties'])
            if choice['inputs']:raise MenuError('meal_does_not_accept_report_inputs')
            visit(OVERVIEW_MEAL,choice['vars'],fields)
            return
        if ref in saved['disabled']['recipe']:raise MenuError('recipe_disabled_on_plate')
        if ref not in choices and len(choices)>=32:raise MenuError('too_many_expanded_recipes')
        item=item_for(ref)
        if item['reference']!=ref or not item['runnable']:raise MenuError('exact_runnable_reference_required')
        scope=inventory_selection(item['descriptor'],Path(item['directory']),choice.get('inventory_selection'))
        incoming=deepcopy(choice)
        if scope is not None:incoming['inventory_selection']={'properties':scope['properties']}
        if ref in choices:
            old=choices[ref]
            if old['vars']!=incoming['vars'] or old['inputs']!=incoming['inputs']:raise MenuError('conflicting_recipe_options')
            if scope is not None:
                old['inventory_selection']['properties']=sorted(set(old['inventory_selection']['properties'])|set(scope['properties']))
        else:choices[ref]=incoming
    visited=set()
    def visit(identifier,variables=None,fields=None):
        if identifier not in catalog:raise MenuError('unknown_meal_reference')
        if identifier in saved['disabled']['meal']:raise MenuError('meal_disabled_on_plate')
        if not variables and fields is None:
            if identifier in visited:return
            visited.add(identifier)
        meal=catalog[identifier]
        members=meal['recipes']
        if identifier==OVERVIEW_MEAL and fields is not None:
            stock=meal_catalog([])[OVERVIEW_MEAL]
            if all(meal[key]==stock[key] for key in ('recipes','meals','selections')):
                from .routine_contract import validate
                parent=item_for(OVERVIEW_RECIPE)
                definition=validate(Path(parent['directory']),parent['descriptor'])
                members=[entry['reference'] for entry in definition['members']]
        for ref in members:
            selection=meal['selections'].get(ref)
            if is_overview(ref) and (variables or fields is not None):
                raise MenuError('nested_overview_overrides_require_direct_selection')
            if fields is not None:
                item=item_for(ref)
                scope=inventory_selection(item['descriptor'],Path(item['directory']),selection)
                selected=sorted(fields.intersection(scope['properties'])) if scope else []
                if not selected:continue
                selection={'properties':selected}
            overrides=variables or {}
            if overrides:
                declared=item_for(ref)['descriptor'].get('inputs',{}).get('variables',{})
                overrides={key:value for key,value in overrides.items() if key in declared}
            add({'reference':ref,'vars':overrides,'inputs':[],**({'inventory_selection':selection} if selection else {})})
        for child in meal['meals']:visit(child,variables,fields)
    for choice in recipes:add(choice)
    for identifier in meals:visit(identifier)
    if not choices:raise MenuError('empty_meal_selection')
    if len(choices)>32:raise MenuError('too_many_expanded_recipes')
    binding=hashlib.sha256(json.dumps({'revision':revision,'meals':catalog},sort_keys=True).encode()).hexdigest()
    return list(choices.values()),binding
