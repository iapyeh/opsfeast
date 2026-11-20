"""Request-local reuse for static inspection; never a persistent execution cache."""
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
import hashlib
import inspect
import math
import os
from pathlib import Path
import stat

_active = ContextVar('opsfeast_inspection_snapshot', default=None)


def _argument(value):
    if isinstance(value, Path):
        return 'path', str(value)
    if value is None or type(value) in (str, bool, int):
        return type(value).__name__, value
    if type(value) is float and math.isfinite(value):
        return 'float', value
    if type(value) in (list, tuple):
        return type(value).__name__, tuple(_argument(v) for v in value)
    if type(value) is dict:
        return 'dict', tuple(sorted((_argument(k), _argument(v)) for k, v in value.items()))
    raise TypeError('unsupported inspection cache argument')


def _signature(path):
    """Content and executable/path-type evidence, without following symlinks."""
    path = Path(path)
    def entry(item):
        info = item.lstat()
        kind = stat.S_IFMT(info.st_mode)
        content = (hashlib.sha256(item.read_bytes()).digest() if stat.S_ISREG(info.st_mode)
                   else os.readlink(item) if stat.S_ISLNK(info.st_mode) else None)
        return kind, stat.S_IMODE(info.st_mode), content
    try:
        root = entry(path)
    except FileNotFoundError:
        return None
    if root[0] != stat.S_IFDIR:
        return root
    return root, tuple((p.relative_to(path).as_posix(), entry(p))
                       for p in sorted(path.rglob('*')) if '__pycache__' not in p.parts)


class InspectionSnapshot:
    def __init__(self, error_type=None):
        self.values = {}
        self.dependencies = {}
        self.error_type = error_type

    def __enter__(self):
        self.token = _active.set(self)
        return self

    def watch(self, path):
        path = Path(path).absolute()
        if path not in self.dependencies:
            self.dependencies[path] = _signature(path)

    def __exit__(self, kind, value, trace):
        try:
            if kind is None:
                from . import ConfigError
                for path, before in self.dependencies.items():
                    try:
                        changed = _signature(path) != before
                    except OSError:
                        changed = True
                    if changed:
                        raise (self.error_type or ConfigError)('preflight_inputs_changed_retry')
        finally:
            _active.reset(self.token)
            self.values.clear()
            self.dependencies.clear()


def cached(*, watch=None):
    """Reuse successful reads/calculations only inside an InspectionSnapshot.

    Copies isolate mutable configuration/metadata between hosts and callers.
    No argument, credential or cached value is written to disk or shared with
    another request. Outside a scope the original operation always runs.
    """
    def decorate(function):
        signature = inspect.signature(function)
        @wraps(function)
        def call(*args, **kwargs):
            scope = _active.get()
            if scope is None:
                return function(*args, **kwargs)
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            try:
                encoded = _argument(bound.arguments)
            except (TypeError, ValueError, RecursionError):
                return function(*args, **kwargs)
            key = function, encoded
            if key not in scope.values:
                if watch:
                    for path in watch(*args, **kwargs):
                        scope.watch(path)
                scope.values[key] = deepcopy(function(*args, **kwargs))
            return deepcopy(scope.values[key])
        return call
    return decorate
