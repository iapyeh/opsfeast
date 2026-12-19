"""Local Console publication through the shared record service."""
import os


class RecordTransport:
    """Only Worker uses this adapter. No owner or writer token changes hands."""
    def __init__(self, records, broker):
        self.records, self.broker = records, broker

    def post(self, path, body):
        if not path:
            return self.records.create(body, worker_pid=os.getpid())
        sid, kind, *tail = path.strip('/').split('/')
        if kind == 'secret-requests':
            if self.broker is None:
                raise ValueError('private_input_unavailable')
            if not tail:
                return self.broker.create(sid, body)
            method = {'take': self.broker.take, 'cancel': self.broker.cancel}[tail[1]]
            return method(sid, tail[0], body)
        if kind == 'activity':
            return self.records.activity(sid, body)
        if kind != 'blocks':
            raise ValueError('unsupported_record')
        if not tail:
            return self.records.add_block(sid, body)
        method = {'finish': self.records.finish, 'append': self.records.append}[tail[1]]
        return method(sid, tail[0], body)
