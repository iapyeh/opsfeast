"""Product-owned discovery tags keyed by exact bundled recipe reference."""

# Each entry gives Asset, Action and Topic IDs, in that order.
BUNDLE_TAGS = {
    'database/mysql/check/replication': (
        ('data',), ('check',), ('replication', 'status'),
    ),
    'feast/report/execution-summary': (
        (), ('report',), ('execution-history',),
    ),
    'feast/report/package-security': (
        ('system-platform',), ('check', 'report'), ('packages', 'vulnerabilities'),
    ),
    'feast/report/operational-health': (('data', 'storage', 'hardware'), ('check', 'report'), ('status', 'retained-observations')),
    'feast/report/retention-summary': (
        (), ('report',), ('retained-observations',),
    ),
    'system/access/inventory/ssh-policy': (
        ('identity-access', 'applications'), ('inventory',), ('configuration', 'access-control'),
    ),
    'system/account/check/identity': (
        ('identity-access',), ('check',), ('accounts',),
    ),
    'system/account/inventory/local-users': (
        ('identity-access',), ('inventory',), ('accounts',),
    ),
    'system/account/inventory/sudo-policy': (
        ('identity-access',), ('inventory',), ('access-control',),
    ),
    'system/inventory/hardware': (
        ('hardware',), ('inventory',), (),
    ),
    'system/inventory/hardware-sensors': (
        ('hardware',), ('inventory',), ('metrics',),
    ),
    'system/inventory/network-configuration': (
        ('network',), ('inventory',), ('configuration',),
    ),
    'system/inventory/network-state': (
        ('network',), ('inventory',), ('status',),
    ),
    'system/inventory/overview': (
        ('hardware', 'system-platform', 'network', 'storage', 'applications'), ('inventory',), (),
    ),
    'system/inventory/resource-metrics': (
        ('hardware', 'system-platform', 'network', 'storage'), ('inventory',), ('metrics',),
    ),
    'system/inventory/services': (
        ('applications', 'network'), ('inventory',), ('status',),
    ),
    'system/inventory/software': (
        ('system-platform',), ('inventory',), ('packages',),
    ),
    'system/inventory/storage-capacity': (
        ('storage',), ('inventory',), ('capacity', 'metrics'),
    ),
    'system/inventory/storage-layout': (
        ('storage',), ('inventory',), (),
    ),
    'system/inventory/system-runtime': (
        ('system-platform',), ('inventory',), ('status',),
    ),
    'system/inventory/system': (
        ('system-platform',), ('inventory',), ('configuration',),
    ),
    'system/logging/inventory/configuration': (
        ('system-platform', 'applications'), ('inventory',), ('configuration', 'logs'),
    ),
    'system/network/check/port': (
        ('network',), ('check',), (),
    ),
    'system/network/inventory/firewall-policy': (
        ('network',), ('inventory',), ('configuration', 'status', 'access-control'),
    ),
    'system/process/inventory/snapshot': (
        ('applications',), ('inventory',), ('processes', 'status'),
    ),
    'system/software/check/package-security': (
        ('system-platform',), ('inventory', 'check', 'report'), ('packages', 'vulnerabilities'),
    ),
    'system/software/inventory/os-packages': (
        ('system-platform',), ('inventory',), ('packages',),
    ),
    'system/storage/inventory/disks-raid': (
        ('hardware', 'storage'), ('inventory', 'check'), ('raid', 'status'),
    ),
    'system/time/inventory/synchronization': (
        ('system-platform',), ('inventory',), ('configuration', 'status', 'time-sync'),
    ),
}


def bundle_tags(reference):
    """Return independent JSON lists for one bundled catalog row."""
    return {
        facet: list(values)
        for facet, values in zip(('asset', 'action', 'topic'), BUNDLE_TAGS.get(reference, ((), (), ())))
    }
