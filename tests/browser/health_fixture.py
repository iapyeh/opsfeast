"""Isolated local fixture with a synthetic filesystem observation."""
import json
from pathlib import Path
import socket
import sys
import uvicorn
from opsfeast import admin
from opsfeast.web.app import create_app
from test_inventory_consumers_split import SplitConsumerTests

fixture = SplitConsumerTests()
fixture.setUp()
try:
    fixture.collect(['storage.filesystems.used_percent'],
                    {'attention': {'thresholds': {'filesystem_used_percent': {'warning': 80}}}})
    (fixture.root/'hosts.yaml').write_text('hosts: {node: {group: db, connection: {local: true}}}\n')
    (fixture.product/'.opsfeast-data.json').write_text('{"schema_version":"0.1.0","kind":"opsfeast-installation-data"}')
    admin.configure(fixture.product, username='test-owner', password='synthetic-browser-test', expected_revision=0)
    app = create_app(fixture.product)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen(64)
        with Path(sys.argv[1]).open('x') as out:
            json.dump({'origin':f'http://127.0.0.1:{listener.getsockname()[1]}'}, out)
        print('ready', flush=True)
        uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='error')).run(sockets=[listener])
finally:
    fixture.doCleanups()
