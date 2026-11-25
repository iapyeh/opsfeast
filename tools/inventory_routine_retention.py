"""Inventory-owned routine retention 0.1.0; preserve frozen historical validator."""
import copy
import hashlib
import json
import re
from types import FunctionType
from opsfeast import ConfigError
CONTRACT='inventory-routine-observations'
VERSION='0.1.0'
HISTORICAL_SHA256='6bdd921bb69f0dca0b3086ab78380f614bbb3cdaddea14e577111056b4739f8f'


def _historical():
    from retention_contracts import implementation,normalizer_digest
    declaration={'contract':'inventory-job-observations','version':'0.1.0'}
    digest=normalizer_digest(declaration)
    if digest!=HISTORICAL_SHA256:raise ConfigError('historical validation dependency changed')
    return implementation(('inventory-job-observations','0.1.0'),digest)


def _inventory_validator(definition_sha256):
    """Use the registered rules with either the frozen or the current Bundle catalog."""
    from opsfeast.inventory.service import catalog

    historical = _historical()
    current = catalog()
    canonical = json.dumps(current, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    if definition_sha256 != hashlib.sha256(canonical.encode()).hexdigest():
        return historical

    # Bind only the catalog for routine validation. The historical contract stays intact.
    namespace = dict(historical, definitions=lambda: current)
    for name in ('validate', 'normalize'):
        namespace[name] = FunctionType(historical[name].__code__, namespace)
    return namespace


def _legacy_groups(data):
    """Validate N/A evidence and present the frozen validator with its original semantics."""
    from opsfeast.inventory import esxi_hardware, esxi_metrics, esxi_storage

    na_properties = {
        esxi_hardware.BARE_METAL: {'system.virtualization'},
        esxi_storage.PROCESSOR_CAPACITY_NA: {esxi_storage.SIZE_PROPERTY},
        esxi_metrics.TASK_LOAD_NA: esxi_metrics.TASK_LOAD_PROPERTIES,
        esxi_metrics.LOAD_RATIO_NA: esxi_metrics.LOAD_RATIO_PROPERTIES,
    }
    platform = data.get('implementation', {}).get('platform')
    sources = {probe['id']: probe for probe in data.get('probes', [])}
    result = []
    for group in data.get('groups') or []:
        ignored = [sample for sample in group['samples'] if sample.get('reason_code') in na_properties]
        if not ignored:
            result.append(group)
            continue

        coverage = group['coverage']
        fields = {field.get('property'): field for field in coverage}
        adjusted_properties = set()
        processors = {}
        for sample in ignored:
            reason = sample['reason_code']
            name = sample.get('property')
            source_id = sample.get('source_id')
            field = fields.get(name)
            if (name not in na_properties[reason] or sample.get('status') != 'unavailable'
                    or sample.get('value') is not None or not field
                    or field.get('source_id') != source_id
                    or (reason != esxi_metrics.LOAD_RATIO_NA and platform != 'esxi')):
                raise ConfigError('invalid ESXi N/A sample')
            if reason == esxi_hardware.BARE_METAL:
                source = sources.get(source_id, {})
                if (field.get('complete') is not True or source.get('command') != esxi_hardware.PLATFORM
                        or source.get('status') != 'success' or source.get('exitcode') != 0
                        or source.get('stdout_truncated') or not isinstance(source.get('stdout'), str)):
                    raise ConfigError('invalid ESXi bare-metal N/A evidence')
                try:
                    evidence_reason = esxi_hardware.virtualization(esxi_hardware.platform_fields(source['stdout']))[1]
                except ValueError as exc:
                    raise ConfigError('invalid ESXi bare-metal N/A evidence') from exc
                if evidence_reason != reason:
                    raise ConfigError('invalid ESXi bare-metal N/A evidence')
            elif reason == esxi_storage.PROCESSOR_CAPACITY_NA:
                if source_id not in processors:
                    processors[source_id] = esxi_storage.saved_processors(sources, source_id)
                if sample.get('keys', {}).get('name') not in processors[source_id]:
                    raise ConfigError('invalid ESXi Processor capacity N/A evidence')
            else:
                kernel = {'esxi': 'VMkernel', 'linux': 'Linux', 'freebsd': 'FreeBSD', 'macos': 'Darwin'}.get(platform)
                source = sources.get(source_id, {})
                if (not kernel or (reason == esxi_metrics.LOAD_RATIO_NA and platform == 'esxi')
                        or field.get('complete') is not True or source.get('command') != 'uname -s'
                        or source.get('status') != 'success' or source.get('exitcode') != 0
                        or source.get('stdout_truncated') or (source.get('stdout') or '').strip() != kernel):
                    raise ConfigError('invalid CPU load N/A evidence')
            if field.get('complete') is True:
                adjusted_properties.add(name)
        if any(sample['property'] in adjusted_properties and sample['status'] != 'success'
               and sample not in ignored for sample in group['samples']):
            raise ConfigError('complete coverage contradicts property samples')

        measured = any(row['status'] == 'success' for row in group['samples'])
        partial_status = 'partial' if measured else 'failed'
        expected = 'success' if all(field['complete'] for field in coverage) else partial_status
        if group['status'] != expected:
            raise ConfigError('group status contradicts coverage/samples')
        adjusted = [dict(field, complete=False) if field['property'] in adjusted_properties else field for field in coverage]
        result.append(dict(group, coverage=adjusted, status=partial_status))
    return result


def validate(data):
    try:return _validate(data)
    except ConfigError:raise
    except (KeyError,TypeError,ValueError,AttributeError,RecursionError):raise ConfigError('invalid inventory routine data') from None


def _validate(data):
    if not isinstance(data,dict) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',data.get('recipe_id','')):raise ConfigError('invalid routine inventory identity')
    historical=copy.deepcopy(data)
    evidence=historical.pop('routine_evidence',None);meal=historical.pop('meal_run_id',None)
    connection=historical.pop('connection_evidence',None)
    policy=historical.pop('attention_policy',None)
    from inventory_attention import resolve
    if policy!=resolve(policy):raise ConfigError('inventory policy must be resolved')
    if not isinstance(connection,dict) or type(connection.get('restoration_verified')) is not bool or type(connection.get('cleanup_verified')) is not bool:raise ConfigError('connection cleanup evidence required')
    from observation_store import uuid_text,timestamp
    uuid_text(meal)
    if set(connection)!={'meal_run_id','restoration_verified','cleanup_verified','root_unavailable','execution_errors'} or connection['meal_run_id']!=meal or connection['root_unavailable'] is not None and type(connection['root_unavailable']) is not bool:raise ConfigError('invalid connection evidence')
    if not isinstance(connection['execution_errors'],list) or len(connection['execution_errors'])>128:raise ConfigError('invalid connection errors')
    for error in connection['execution_errors']:
        if not isinstance(error,dict) or set(error)-{'stage','error_type','reason_code'} or any(not isinstance(v,str) or not v or len(v)>256 or any(ord(c)<32 for c in v) for v in error.values()):raise ConfigError('invalid connection error')
    if not isinstance(evidence,list) or not 1<=len(evidence)<=64:raise ConfigError('routine evidence required')
    seen=set()
    for row in evidence:
        if not isinstance(row,dict) or set(row)!={'id','required_permission','status','reason_code','actor','started_at','completed_at','properties'} or row['id'] in seen:raise ConfigError('invalid routine receipt')
        seen.add(row['id'])
        if row['required_permission'] not in ('login','root') or row['status'] not in ('success','partial','failed','skipped','unsupported'):raise ConfigError('invalid routine state')
        actor=row['actor']
        from collection_evidence import validate as identity
        identity({'contract_version':'0.1.0','actor':actor,'probes':[]})
        if row['status'] in ('success','partial') and (type(actor['effective_uid']) is not int or row['required_permission']=='root' and actor['effective_uid']!=0):raise ConfigError('routine permission not verified')
        for key in ('started_at','completed_at'):timestamp(row[key])
        if row['completed_at']<row['started_at'] or not data['started_at']<=row['started_at']<=row['completed_at']<=data['observed_at']:raise ConfigError('routine times outside observation')
        if not isinstance(row['properties'],list) or any(p not in data['property_definitions'] for p in row['properties']):raise ConfigError('routine property binding invalid')
    for probe in historical['probes']:
        if 'capture_id' in probe:uuid_text(probe.pop('capture_id'))
    historical['groups'] = _legacy_groups(historical)
    historical['recipe_id']='inventory-system';_inventory_validator(data['definition_sha256'])['validate'](historical)
    return data


def normalize(raw,source):
    if raw.get('routine_execution_state')!='completed':return None,'routine_execution_incomplete'
    merged={**raw,**raw.get('data',{})}
    merged['status']=raw['status']
    captures={p['id']:p.get('capture_id') for p in merged.get('probes',[])}
    merged=copy.deepcopy(merged)
    for probe in merged.get('probes',[]):probe.pop('capture_id',None)
    groups = merged.get('groups', [])
    merged['groups'] = _legacy_groups(merged)
    data,reason=_inventory_validator(merged.get('definition_sha256'))['normalize'](merged,source)
    if data is None:return None,reason
    data['groups'] = groups
    for probe in data['probes']:
        if captures.get(probe['id']):probe['capture_id']=captures[probe['id']]
    data['recipe_id']=raw['recipe']['id'];data['routine_evidence']=copy.deepcopy(raw['routine_evidence']);data['meal_run_id']=raw['meal_run_id'];data['connection_evidence']=copy.deepcopy(raw['connection_evidence']);data['attention_policy']=copy.deepcopy(raw['attention_policy'])
    validate(data)
    return data,None
