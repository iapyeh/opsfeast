"""Command evidence for the existing shared Web plate Console session."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import sqlite3
import sys
from uuid import uuid4

from .console_records import Records

_plate = ContextVar('recipe_command_plate', default=None)
_reference = ContextVar('recipe_command_reference', default=None)
# Inventory already bounds its recorded streams. Use small Console append chunks.
MAX_STREAM_BYTES = 262144


class Plate:
    def __init__(self, root, identifier, profile, host, origin):
        self.root = root
        self.id = identifier
        self.profile = profile
        self.host = host
        self.origin = origin
        self._records = None
        self.gaps = False

    @property
    def records(self):
        if self._records is None:
            self._records = Records(self.root)
        return self._records

    @property
    def target_id(self):
        return self.profile + ' / ' + self.host

    def recording_failed(self):
        if not self.gaps:
            self.gaps = True
            print('Command evidence incomplete: the Console could not record all command blocks.', file=sys.stderr, flush=True)


def current_plate():
    return _plate.get()


@contextmanager
def plate_commands(root, identifier, profile, host, reference, origin=''):
    token = _plate.set(Plate(root, identifier, profile, host, origin))
    try:
        with recipe_reference(reference):
            yield
    finally:
        _plate.reset(token)


@contextmanager
def recipe_reference(reference):
    token = _reference.set(reference)
    try:
        yield
    finally:
        _reference.reset(token)


def trace_metadata(reference):
    return {'id': str(uuid4()), 'reference': reference}


def output_state(value, truncated):
    return 'truncated' if truncated else 'captured' if isinstance(value, str) else 'missing'


def bounded(text, limit=MAX_STREAM_BYTES):
    data = text.encode('utf-8', errors='replace')
    return data[:limit].decode('utf-8', errors='ignore'), len(data) > limit


class InventoryCommand:
    def __init__(self, plate, reference, command):
        self.plate = plate
        self.trace = trace_metadata(reference)
        view, truncated = bounded(command, 16000)
        self.command = self.block('command', 'Inventory probe', view + ('\n[Command text truncated]' if truncated else ''))

    def block(self, kind, title, text=''):
        block = str(uuid4())
        self.plate.records.add_block(self.plate.id, {
            'event_id': str(uuid4()), 'block_id': block, 'kind': kind,
            'title': title, 'text': text, 'form': None, 'target_id': self.plate.target_id,
        }, recipe_trace=self.trace)
        return block

    def finish(self, block, status):
        self.plate.records.finish(self.plate.id, block, {'event_id': str(uuid4()), 'status': status})

    def complete(self, evidence, error):
        exitcode = evidence.get('exitcode')
        state = ('timeout' if error and (isinstance(error, TimeoutError) or type(error).__name__ == 'CommandTimeoutError')
                 else 'failed' if error or exitcode not in (None, 0) else 'completed' if exitcode == 0 else 'unknown')
        details = {'state': state, 'exitcode': exitcode}
        for name in ('stdout', 'stderr'):
            value = evidence.get(name)
            status = output_state(value, evidence.get(name + '_truncated'))
            details[name] = status
            if isinstance(value, str):
                block = self.block(name, name)
                offset = 0
                for index in range(0, len(value), 4096):
                    chunk = value[index:index + 4096]
                    self.plate.records.append(self.plate.id, block, {'event_id': str(uuid4()), 'offset': offset, 'text': chunk})
                    offset += len(chunk.encode('utf-8'))
                self.finish(block, 'failed' if status == 'truncated' else 'completed')
        status = 'completed' if state == 'completed' else 'failed'
        self.finish(self.block('status', 'Command result', json.dumps(details)), status)
        self.finish(self.command, status)


@contextmanager
def inventory_command(command, evidence):
    plate, reference = current_plate(), _reference.get()
    recorded = None
    if plate and reference:
        try:
            recorded = InventoryCommand(plate, reference, command)
        except (OSError, ValueError, sqlite3.Error):
            plate.recording_failed()
    try:
        yield
    finally:
        if recorded:
            try:
                recorded.complete(evidence, sys.exc_info()[1])
            except (OSError, ValueError, sqlite3.Error):
                plate.recording_failed()
