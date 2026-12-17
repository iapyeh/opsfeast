"""Exact Profile host IDs for operation descriptors. Omission is unrestricted."""
from . import ConfigError


def allowed_hosts(metadata):
    if 'targets' not in metadata:
        return None
    targets = metadata['targets']
    if not isinstance(targets, dict) or set(targets) != {'hosts'}:
        raise ConfigError('recipe targets must contain only hosts')
    hosts = targets['hosts']
    if (not isinstance(hosts, list) or not hosts
            or any(not isinstance(h, str) or not h or h.strip() != h
                   or any(c in h for c in '*?[]/\\\x00\r\n') for h in hosts)
            or len(set(hosts)) != len(hosts)):
        raise ConfigError('recipe targets.hosts requires a nonempty list of unique exact host IDs')
    runner = metadata.get('runner')
    if metadata.get('kind') == 'report' or (isinstance(runner, dict) and runner.get('contract') == 'python-report'):
        raise ConfigError('offline reports cannot declare targets.hosts')
    return hosts


def check_hosts(metadata, hosts):
    allowed = allowed_hosts(metadata)
    if allowed is not None:
        denied = [host for host in hosts if host not in allowed]
        if denied:
            raise ConfigError(f"recipe_host_not_allowed: {', '.join(denied)} "
                              f"(targets.hosts: {', '.join(allowed)})")
