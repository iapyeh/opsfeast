"""From checkout root run python -B -m tests.browser.webview_smoke CHROME_PATH."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading

import uvicorn
from opsfeast import admin
from opsfeast.storage import initialize_data_root
from opsfeast.web.app import create_app
from web.assets.webview_client import WebView


def smoke(chrome, folder):
    product = folder/'product'
    product.mkdir()
    data = folder/'data'
    initialize_data_root(product, data)
    admin.configure(data,username='test-owner',password='synthetic-browser-test',expected_revision=0)
    app = create_app(product,data_root=data)
    html = folder/'form.html'
    html.write_text("""<!doctype html><style>body{color:green}</style><form><button>Test</button></form>
    <script>
    OpsFeast.onRequest(async data => {
      let isolated = 0;
      try { void parent.document.body; } catch { isolated++; }
      try { void document.cookie; } catch { isolated++; }
      try { await fetch('https://example.invalid'); } catch { isolated++; }
      return {isolated, data};
    });
    OpsFeast.onMessage(async value => {
      const answer = await OpsFeast.request(value);
      document.querySelector('form').onsubmit = event => {
        event.preventDefault();
        OpsFeast.submit(answer);
      };
      document.querySelector('button').click();
    });
    </script>""")
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen()
        origin = 'http://127.0.0.1:'+str(listener.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='error'))
        worker = threading.Thread(target=server.run,kwargs=dict(sockets=[listener]),daemon=True)
        worker.start()
        try:
            with WebView(server=origin,client='Agent / Sample',title='WebView',purpose='Check isolation',
                         html=html,timeout=30) as view:
                metadata = folder/'fixture.json'
                metadata.write_text(json.dumps(dict(origin=origin,url=view.url)))
                with subprocess.Popen(['node',str(Path(__file__).with_suffix('.mjs')),chrome,str(metadata)]) as browser:
                    for event in view:
                        print(event.type,flush=True)
                        if event.type == 'ready':
                            request = view.request('sample')
                        elif event.type == 'reply':
                            assert event.message['reply_to'] == request
                            assert event.data == dict(isolated=3,data='sample')
                            view.send('choice')
                        elif event.type == 'request':
                            assert event.data == 'choice'
                            event.reply('apple')
                        elif event.type == 'submit':
                            assert event.data == 'apple'
                        else:
                            raise AssertionError(event.type)
                    assert browser.wait(timeout=15) == 0
                    assert view.state == 'completed'
            cli = Path(__file__).resolve().parents[2]/'web/assets/webview_client.py'
            with subprocess.Popen([sys.executable,'-B','-u',str(cli),'--server',origin,
                                   '--client','Agent / CLI','--purpose','Test revoke','--title','CLI',
                                   '--html',str(html),'--timeout','30'], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE,text=True) as process:
                review = json.loads(process.stdout.readline())
                metadata.write_text(json.dumps(dict(origin=origin,url=review['url'],revoke=True,reply=str(folder/'reply'))))
                with subprocess.Popen(['node',str(Path(__file__).with_suffix('.mjs')),chrome,str(metadata)]) as browser:
                    assert json.loads(process.stdout.readline())['type'] == 'ready'
                    process.stdin.write(json.dumps(dict(type='request',id='cli1',data='probe'))+'\n')
                    process.stdin.flush()
                    responses = [json.loads(process.stdout.readline()) for _ in range(2)]
                    reply = next(event for event in responses if event['type']=='reply')
                    assert reply['reply_to']=='cli1' and reply['data']['isolated']==3
                    (folder/'reply').touch()
                    assert browser.wait(timeout=20) == 0
                    assert process.wait(timeout=10) == 1
                    assert json.loads(process.stdout.readline())['type']=='revoked'
        finally:
            server.should_exit = True
            worker.join(5)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        smoke(sys.argv[1],Path(tmp))
