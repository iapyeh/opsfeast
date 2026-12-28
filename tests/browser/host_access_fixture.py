"""Run with PYTHONPATH=.:tests and a new metadata filename. Synthetic targets only."""
from pathlib import Path
import json
import socket
import sys
import tempfile
import time

import uvicorn
from opsfeast import admin, profile_settings
from opsfeast.storage import initialize_data_root
from opsfeast.web.app import create_app
from test_host_runtime import FakeConsole
import access_check


def synthetic():
    time.sleep(.4)
    return FakeConsole('login', [], {'user3'})


access_check.runtime_class = lambda: synthetic
with tempfile.TemporaryDirectory() as directory:
    product = Path(directory)/'product'
    product.mkdir()
    data = Path(directory)/'data'
    initialize_data_root(product, data)
    profile_settings.create(product, data, name='main', expected_revision=profile_settings.inspect(product)['revision'])
    (data/'profiles/main/hosts.yaml').write_text("""hosts:
  api-01:
    connection: {local: true}
    group: app
    users:
      login: {sudo: false}
      user2: {password: synthetic}
      user3: {password: synthetic}
  db-02: {connection: {local: true}, group: db}
  disabled: {connection: {local: true}, enabled: false}
""")
    admin.configure(data, username='test-owner', password='synthetic-browser-test', expected_revision=0)
    app = create_app(product, data_root=data)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen(64)
        with Path(sys.argv[1]).open('x') as out:
            json.dump({'origin':f'http://127.0.0.1:{listener.getsockname()[1]}'}, out)
        print('ready', flush=True)
        uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='error')).run(sockets=[listener])
