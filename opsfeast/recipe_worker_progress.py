"""Private ordered progress channel for a grouped Web worker."""
from typing import NamedTuple


class Stage(NamedTuple):
    key: str
    label: str


def stages(references):
    total = len(references)
    return [
        Stage('prepare', 'Preparing grouped worker'),
        Stage('collect', 'Collecting through shared host connection'),
        *(Stage(f'save:{index}', f'Saving result {index}/{total} · {reference}')
          for index, reference in enumerate(references, 1)),
        Stage('rebuild', 'Rebuilding Retention projections for this batch'),
        Stage('close', 'Closing observation batch'),
        Stage('receipt', 'Recording execution receipt and queuing background publication'),
        Stage('publish', 'Publishing saved results and final receipt'),
    ]


class WorkerProgress:
    """Only a forward transition from the private pipe can renew the timer."""

    def __init__(self, references, started, seconds):
        self.remaining = stages(references)
        self.stage = self.remaining.pop(0)
        self.seconds = seconds
        self.deadline = started + seconds
        self.pending = b''

    def receive(self, block, now):
        lines = (self.pending + block).split(b'\n')
        self.pending = lines.pop()[-64:]
        for line in lines:
            if now >= self.deadline:
                return
            for index, stage in enumerate(self.remaining):
                if line == stage.key.encode('ascii'):
                    self.remaining = self.remaining[index + 1:]
                    self.stage = stage
                    self.deadline = now + self.seconds
                    yield stage
                    break
