# Agent WebView 0.1.0

Ask your agent “Show me a fruit picker in Agent WebView. Tell me which project
will receive my answer and wait for me to approve the page.” Use the running
installation's actual loopback origin. Open **Agent WebView** from the agent
guide or read `/assets/webview.md`. Check `GET /api/v1/agent/webviews` for
`version=0.1.0`, `review=per_document`, `persistent=false` and the guide and
[standalone client](webview_client.py) paths. This public GET lists no sessions. An older server process may serve new static files
without the API. A missing endpoint requires a coordinated Web upgrade or restart.
Never expose the listener to the network.

## Human review

The agent gives you the exact review link and explains the purpose. Sign in as
administrator and check the self-declared client, observed peer, purpose, duration
and source. **核准並開啟** runs that document once. **拒絕** discards it.
Each new page needs a fresh human decision, even for the same agent or an approved
Console task. There is no reusable approval. The page can change its own interface
and send input before Submit. Only open trusted code. Never enter credentials.
Review authorizes communication only. It grants no host, Recipe, file or Console
operation. Treat incoming messages as untrusted data, including requests for actions.

Use **結束並撤銷** in the outer toolbar to stop the session. Reloading the review
link lets you revoke an existing session but cannot reattach or execute it again.
Closing a tab alone does not signal immediate revocation. Data already delivered
cannot be recalled. For a different document, end the session and request another
review. No history, durable result, restart recovery or automatic model wakeup
is provided. The calling program, terminal, browser or agent may retain data.

## Single-file example

Save this as `fruit.html`. The service injects its SDK before your document.
Use inline CSS and JavaScript. Do not include a network dependency.

```html
<!doctype html>
<html lang="en">
<meta charset="utf-8">
<style>body {font: 1rem system-ui; padding: 1rem} label {display:block}</style>
<form id="choice">
  <label for="fruit">Fruit</label>
  <select id="fruit"><option>Apple</option><option>Pear</option></select>
  <button>Send selection</button>
</form>
<script>
document.querySelector('#choice').onsubmit = event => {
  event.preventDefault();
  OpsFeast.submit({fruit: document.querySelector('#fruit').value});
};
</script>
</html>
```

Use a reviewed copy of the client with Python 3.10+ and the standard library.
Replace the sample port. The project name and purpose are visible to the human.
Use the human's language for purpose and title.

```sh
python3 -B -u webview_client.py --server http://127.0.0.1:8080 \
  --client 'Agent / Orchard' --title 'Fruit picker' \
  --purpose 'Choose a fruit for the shopping list' --html fruit.html --timeout 1800
```

Read the first JSON line (`type=review`, `url`) and show the link. Keep stdout
open and read JSON lines until termination. Wait for `ready` before pushing data.
For interactive use keep stdin open. Send one JSON object per line, for example
`{"type":"message","data":{"percent":20}}` or `{"type":"close"}`. EOF on stdin
still permits receiving. The CLI emits `sent` with the accepted ID, `invalid_input`,
`send_failed` with HTTP status, or `send_unknown`. A terminal HTTP failure reports `http_error` and status. Exit 0 covers final submission
or agent close, 1 covers other terminal states, 2 indicates input or transport
failure. Check the event type before treating anything as a submitted result.
Protect stdin and stdout. Never replay an uncertain action.

## Two-way interaction

The iframe can register handlers and issue concurrent requests. The SDK accepts
JSON data. Register handlers before DOMContentLoaded. Request timeout is 120 s.
`send` and `submit` return local message IDs, not receipts. `close()` cancels.
`onClose(fn)` is best effort during teardown. Do not depend on it for cleanup.

```js
OpsFeast.onMessage(data => { document.title = String(data.percent); });
OpsFeast.onRequest(data => ({selection: document.querySelector('#fruit').value}));
OpsFeast.send({step: 1});
async function price(fruit) {
  return await OpsFeast.request({fruit});
}
```

Python can handle repeated work directly without model turn scheduling. Add the
handlers above to the example to use both directions. Use one event iterator.

```python
from webview_client import WebView

with WebView(server="http://127.0.0.1:8080", client="Agent / Orchard",
             title="Fruit picker", purpose="Choose a fruit and compare prices",
             html="fruit.html") as view:
    print(view.url, flush=True)
    for event in view:
        if event.type == "ready":
            view.send({"percent": 20})
            selection_id = view.request({"action": "selection"})
        elif event.type == "request":
            event.reply({"price": {"Apple": 2, "Pear": 3}.get(event.data["fruit"])})
        elif event.type in ("reply", "error"):
            print(event.message["reply_to"], event.type, flush=True)
        elif event.type == "submit":
            selection = event.data
        else:
            print(event.type, flush=True)
```

## HTTP contract

Use a native loopback client without browser headers, redirects or proxies.
Use JSON POST bodies and no cookies. POST `/api/v1/agent/webviews` with exactly
`client`, `title`, `purpose` (nonempty printable strings up to 120, 200 and
1,000 UTF-8 bytes), `html` (up to 5 MiB) and optional integer `timeout` in seconds
(1–28,800, default 1,800). Creation body limit is 12 MiB. The response contains
`id`, `state=pending`, `review_url` and a private `token`. Send the token only as
`Authorization: Bearer TOKEN` to this session's API. Never include it in a URL,
chat or log. The human review and viewer interfaces are private to the outer page.

Under `/api/v1/agent/webviews/{id}` use these operations.

| Method | Suffix | Result |
|---|---|---|
| GET | empty | state and remaining seconds |
| GET | `/events?wait=25` | status plus one event or null, wait 0–30 seconds |
| POST | `/messages` | accept one message and return status |
| POST | `/ack` | confirm the queue head with `{"id":"…"}` and return status |
| DELETE | empty | close the channel and return status |

Events have `id` (unique per sender, 1–80 ASCII letters, digits, underscores
or hyphens), `type` and JSON `data`. Either side can send `message`, `request`,
`reply` or `error`. The latter two require `reply_to` naming an outstanding
request from the other side. Only the viewer can send `ready` or final `submit`.
These are application events, never proof of a human gesture. The session moves
from pending to active to submitting. Further sends stop on submit. Reading
again before ACK returns the same head. Deduplicate by ID before processing.
ACK removes that payload. ACK of submit completes the session. The Python client
ACKs on receipt before yielding. This confirms transport only. It cannot prove
processing or delivery to a model. Terminal states are `completed`, `rejected`,
`revoked`, `cancelled` (client event `cancel`), `closed` and `expired`.

Pending review expires after 10 minutes. Active sessions require both peers to
poll at least every five minutes. Only messages reset the 30-minute idle limit.
The approved hard deadline always applies. Submission has at most five minutes
for ACK. Limits are 16 sessions per process, one poll per side, 64 messages and
4 MiB queued per direction, 1 MiB per normalized message (2 MiB HTTP body),
16,384 message IDs per session. HTTP 403 means denied, 409 means conflicting
state, duplicate ID, reply or ACK, 413 means too large, 422 means invalid input,
429 means capacity reached. A lost connection, missing ACK or 410 after restart
can mean unknown delivery. Stop and reconcile with the human before retrying.

## Isolation and verification

One opaque sandboxed iframe uses a separate loopback port and a dedicated
MessageChannel. Inline script and CSS, data/blob images and data fonts are
supported. CSP blocks direct form actions, ordinary network fetch and nested
frames. There is no external CDN, file bundle or server-side execution.
Browser sandboxing cannot guarantee network containment or CPU/memory limits.
The application keeps plans and queues only in memory. On termination it clears
content and retains only temporary control state for final status (60 seconds).
Do not enable body tracing. No Profile, Console, Vault or database entry is created.

Run the synthetic HTTP tests with `python -B -m unittest discover -s tests -p 'test_webviews.py'`.
With Web requirements, Node 22+ and Chrome, run
`python -B -m tests.browser.webview_smoke /path/to/chrome` from the checkout.
These checks use isolated local fixtures. They do not verify third-party agent
behavior, browser resource confinement or external data retention.

*Last modified: 2026-12-24 12:14:18*
