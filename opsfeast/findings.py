"""Shared data-only Findings 0.1.0. Producers own evaluation, never the renderer."""
import hashlib
import json
from functools import lru_cache

from opsfeast import ConfigError, REPOSITORY_ROOT, data_contract

VERSION = '0.1.0'
STATES = ('pass', 'fail', 'unknown', 'not_applicable', 'error')


@lru_cache(maxsize=1)
def _schema():
    return json.loads((REPOSITORY_ROOT / 'schemas/findings.schema.json').read_text(encoding='utf-8'))


def fingerprint(rule_id, target):
    """Stable across observations, message, severity and rule implementation changes."""
    identity = [target[key] for key in ('host_id', 'resource_type', 'resource_id', 'scope')]
    return hashlib.sha256(json.dumps([*identity, rule_id], ensure_ascii=False).encode()).hexdigest()


def finding(rule, target, message, *, severity=None, tags=()):
    """Construct the payload of a failed evaluation. Validate the final document before use."""
    return {'message': message, 'fingerprint': fingerprint(rule['id'], target),
            'severity': rule['severity'] if severity is None else severity, 'tags': sorted(set(tags))}


def validate(document):
    """Validate schema, references, evidence, coverage and deterministic identities."""
    data_contract.validate(document, _schema())
    for run in document['runs']:
        ids = {rule['id'] for rule in run['rules']}
        if len(ids) != len(run['rules']):
            raise ConfigError('duplicate_rule_id')
        incomplete = bool(run['gaps'] or run['omitted'])
        if 'opsfeast' in run.get('properties', {}) or 'tags' in run.get('properties', {}):
            raise ConfigError('reserved_run_property')
        for evaluation in run['evaluations']:
            if evaluation['rule_id'] not in ids:
                raise ConfigError('undeclared_rule_id')
            if 'opsfeast' in evaluation.get('properties', {}) or 'tags' in evaluation.get('properties', {}):
                raise ConfigError('reserved_evaluation_property')
            if evaluation['status'] in ('error', 'unknown'):
                incomplete = True
            if evaluation['status'] == 'fail':
                expected = fingerprint(evaluation['rule_id'], evaluation['target'])
                if evaluation['finding']['fingerprint'] != expected:
                    raise ConfigError('finding_identity_mismatch')
        if incomplete and run['complete']:
            raise ConfigError('inconsistent_evaluation_coverage')


def decode(content):
    """Parse strict UTF-8 JSON before applying the selected document contract."""
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ConfigError('duplicate_json_key')
        return obj

    def invalid_number(_):
        raise ConfigError('nonfinite_json_number')

    return json.loads(content.decode('utf-8'), object_pairs_hook=unique, parse_constant=invalid_number)
