"""Run the bundled offline analysis over the report reader's validated records."""
from opsfeast import ConfigError
from opsfeast.operational_health import generate, validate_selection
from opsfeast.operational_health.report import render

VERSION = '0.1.0'


def execute(*, context, timeout):
    options = dict(context.vars)
    groups = options.pop('groups')
    try:
        if context.inputs:
            raise ConfigError('unsupported_input')
        validate_selection(options['hosts'], options['recipes'], options['record_ids'], options['attention'])
        if groups:
            if any(not isinstance(g, str) or not context.groups.get(g) for g in groups):
                raise ConfigError('unknown_or_empty_group')
            options['hosts'] = sorted(set(options['hosts']).union(*(context.groups[g] for g in groups)))
        records = context.retention.query(hosts=options['hosts'], kind='observation')['records']
        document = generate(records, **options)
    except ConfigError:
        return dict(status='failed', reason_code='invalid_health_selection',
                    message='Verify retention, filters, observation IDs and attention policy.', data={}, artifacts=[])
    summary, artifacts = render(document, context.artifact_dir)
    return dict(status='success', reason_code='coverage_incomplete' if summary['incomplete'] else 'report_generated',
                message='Offline assessment generated. Review coverage and findings separately.',
                data=summary, artifacts=artifacts)
