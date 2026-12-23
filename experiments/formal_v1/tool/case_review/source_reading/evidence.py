"""Finite, local evidence checks on inert JSON data. No external I/O."""
from decimal import Decimal
from hashlib import sha256


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def at(value, pointer):
    if not pointer:
        return value
    if not pointer.startswith('/'):
        raise ValueError(pointer)
    for raw in pointer[1:].split('/'):
        part = raw.replace('~1', '/').replace('~0', '~')
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def witnessed(source, anchor):
    """A locator may descend into JSON stored as a string with `embedded`."""
    import json
    value = at(source, anchor['path'])
    if 'embedded' in anchor:
        value = at(json.loads(value), anchor['embedded'])
    if 'excerpt' in anchor:
        return isinstance(value, str) and anchor['excerpt'] in value
    return type(value) is type(anchor['value']) and value == anchor['value']


def amount(value):
    return Decimal(str(value)).quantize(Decimal('0.01'))
