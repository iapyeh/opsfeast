// Injected before the reviewed document. No HTTP credentials enter this realm.
(() => {
  const {port1: port, port2} = new MessageChannel();
  const pending = new Map();
  let receive, respond, closed;
  const post = (type, data = null, extra = {}) => {
    const id = crypto.randomUUID();
    port.postMessage(JSON.stringify({type, data, id, ...extra}));
    return id;
  };
  window.OpsFeast = Object.freeze({
    send: data => post('message', data),
    submit: data => post('submit', data),
    close: () => post('cancel'),
    onMessage: fn => { receive = fn; },
    onRequest: fn => { respond = fn; },
    onClose: fn => { closed = fn; },
    request: data => new Promise((resolve, reject) => {
      const id = post('request', data);
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error('request_timeout'));
      }, 120000);
      pending.set(id, {resolve, reject, timer});
    })
  });
  port.onmessage = async ({data: event}) => {
    if (event.type === 'message') return receive?.(event.data);
    if (event.type === 'close') return closed?.(event.data);
    if (event.type === 'request') {
      const ref = {reply_to: event.id};
      try {
        if (!respond) throw new Error();
        post('reply', await respond(event.data), ref);
      } catch { post('error', 'request_failed', ref); }
      return;
    }
    const item = pending.get(event.reply_to);
    if (!item) return;
    clearTimeout(item.timer);
    pending.delete(event.reply_to);
    if (event.type === 'reply') item.resolve(event.data);
    else item.reject(new Error(String(event.data)));
  };
  parent.postMessage(location.pathname, __PARENT__, [port2]);
  addEventListener('DOMContentLoaded', () => post('ready'), {once:true});
})();
