"""Parse ESXCLI's host-visible CPU, memory and SMBIOS data."""
import re
from uuid import UUID


PLATFORM = 'esxcli hardware platform get'
CPU = 'esxcli hardware cpu list'
MEMORY = 'esxcli hardware memory get'
BARE_METAL = 'esxi_virtualization_bare_metal'
UNCONFIRMED = 'esxi_virtualization_unconfirmed'
PLATFORM_FIELDS = {
    'hardware.vendor': 'Vendor Name',
    'hardware.model': 'Product Name',
    'hardware.serial': 'Serial Number',
    'hardware.uuid': 'UUID',
    'system.virtualization': 'Virtualization',
}
PLACEHOLDERS = {'default string', 'not specified', 'not available', 'unknown',
                'none', 'to be filled by o.e.m.', 'system serial number'}


def named_fields(text):
    return {label.strip(): value.strip() for line in text.splitlines()
            for label, sep, value in [line.partition(':')] if sep}


def platform_fields(text):
    values = named_fields(text)
    if not values.keys() & PLATFORM_FIELDS.values():
        raise ValueError('ESXCLI platform fields missing')
    values = {key: val for key, val in values.items() if val and val.lower() not in PLACEHOLDERS}
    raw = values.pop('UUID', '')
    try:
        if re.fullmatch(r'0x[0-9a-f]{1,2}(?:\s+0x[0-9a-f]{1,2}){15}', raw, re.I):
            # Keep byte order as ESXCLI reports it.
            uuid = UUID(bytes=bytes(int(part, 16) for part in raw.split()))
        else:
            uuid = UUID(raw)
        if uuid.int not in (0, 2**128 - 1):
            values['UUID'] = str(uuid)
    except ValueError:
        pass
    # A positive VMware virtual-platform ID establishes nested ESXi.
    if values.get('Vendor Name') == 'VMware, Inc.' and values.get('Product Name') == 'VMware Virtual Platform':
        values['Virtualization'] = 'vmware'
    return values


def virtualization(values):
    """Return a detected type or an explanation for leaving the field empty."""
    kind = values.get('Virtualization')
    if kind:
        return kind, None
    serial = values.get('Serial Number')
    server = (
        values.get('Vendor Name', '').casefold() in {'dell inc.', 'dell emc'} and
        values.get('Product Name', '').casefold().startswith('poweredge ')
    )
    # A server model alone can come from guest SMBIOS. Require corroborating
    # chassis and management-controller evidence from the same platform query.
    if (server and values.get('IPMI Supported', '').casefold() == 'true'
            and serial and serial == values.get('Enclosure Serial Number')):
        return None, BARE_METAL
    return None, UNCONFIRMED


def cpu_model(text):
    brands = sorted(set(re.findall(r'^[ \t]*Brand:[ \t]*(\S[^\r\n]*)', text, re.M)))
    if not brands:
        raise ValueError('ESXCLI CPU brand missing')
    return ' / '.join(brand.strip() for brand in brands)


def physical_memory(text):
    match = re.fullmatch(r'([0-9]+) Bytes', named_fields(text).get('Physical Memory', ''))
    if not match or not int(match[1]):
        raise ValueError('ESXCLI physical memory bytes missing')
    return int(match[1])
