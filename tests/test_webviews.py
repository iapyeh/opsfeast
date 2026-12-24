"""Synthetic loopback WebView approval and relay tests."""
import asyncio
import json
import unittest
import test_web_preview as fixtures

BASE = '/api/v1/agent/webviews'
PLAN = dict(client='Agent / Example', purpose='Choose fruit', title='Fruit',
            html='<script>window.example=true</script>')


@unittest.skipUnless(fixtures.WEB_AVAILABLE, 'Web requirements missing')
class WebViews(unittest.IsolatedAsyncioTestCase):
    setUp = fixtures.WebPreviewTests.setUp
    request = fixtures.WebPreviewTests.request

    async def asyncSetUp(self):
        from opsfeast import admin
        from opsfeast.web.app import create_app
        admin.configure(self.root, username='synthetic', password='fixture', expected_revision=0)
        self.app = create_app(self.root, agent_token='x'*32)
        self.views = self.app.state.webviews
        self.addAsyncCleanup(self.views.shutdown)
        _, headers, _ = await self.request('/api/v1/auth/login', 'POST', app=self.app,
            body=b'{"username":"synthetic","password":"fixture"}', headers=[(b'content-type', b'application/json')])
        self.human = [(b'cookie', headers[b'set-cookie'].split(b';')[0]), (b'x-opsfeast-review', b'1')]
        self.created = await self.call(BASE, PLAN)
        self.path = BASE+'/'+self.created['id']
        self.review = self.path+'/review'
        self.agent = [(b'authorization', ('Bearer '+self.created['token']).encode())]
        self.view = self.views.items[self.created['id']]

    async def call(self, path, body=None, headers=(), expected=200, method=None):
        status, _, raw = await self.request(path, method or ('GET' if body is None else 'POST'),
            headers=[(b'content-type', b'application/json'), *headers],
            app=self.app, body=json.dumps(body).encode())
        self.assertEqual(status, expected, raw[:160])
        return json.loads(raw)

    async def approve(self):
        info = await self.call(self.review, {'op':'approve'}, self.human)
        self.viewer = self.human + [(b'x-webview-viewer', info['viewer'].encode())]
        self.assertNotIn(self.created['token'], info['url'])

    async def test_only_human_can_decide_once(self):
        from opsfeast.web.security import login_destination
        link = '/webviews/'+self.created['id']
        self.assertEqual(login_destination(link),link)
        self.assertEqual(login_destination(link+'?unsafe'),'/workspace')
        self.assertEqual((await self.request(link,app=self.app))[0],303)
        self.assertNotIn(self.created['token'],self.created['review_url'])
        self.assertFalse(self.views.frames.grants)
        for headers in [[],self.agent,self.human[:1],[(b'authorization',b'Bearer '+b'x'*32)],
                        self.human+[(b'origin',b'null')]]:
            await self.call(self.review, {'op':'approve'}, headers,403)
        await self.call(self.path+'/messages',{},self.human,403)
        await self.call(self.path+'/messages',dict(id='a',type='message',data=1),self.agent,409)
        plan = await self.call(self.review, headers=self.human)
        self.assertEqual(plan['html'],PLAN['html'])
        self.assertEqual(plan['peer'],'127.0.0.1')
        await self.call(self.review, {'op':'reject'}, self.human)
        await self.call(self.review, {'op':'approve'}, self.human,409)
        self.assertFalse(self.view.plan)
        other = await self.call(BASE,PLAN)
        self.assertEqual(other['state'],'pending')
        await self.call(BASE+'/'+other['id'],headers=self.agent,expected=403)

    async def test_exchange_ack_and_final_cleanup(self):
        await self.approve()
        await self.call(self.review, {'op':'approve'}, self.human,409)
        await self.call(self.path,headers=self.human,expected=403)
        for sender, recipient, event in [
            (self.viewer,self.agent,dict(id='a',type='request',data={'text':'fruit'})),
            (self.agent,self.viewer,dict(id='b',type='reply',reply_to='a',data=['apple'])),
            (self.agent,self.viewer,dict(id='c',type='message',data=1)),
            (self.viewer,self.agent,dict(id='d',type='submit',data='apple'))]:
            poll = asyncio.create_task(self.call(self.path+'/events?wait=2',headers=recipient))
            await asyncio.sleep(.01)
            await self.call(self.path+'/messages',event,sender)
            self.assertEqual((await poll)['event'],event)
            await self.call(self.path+'/messages',event,sender,409)
            await self.call(self.path+'/ack',{'id':'wrong'},recipient,409)
            self.assertEqual((await self.call(self.path+'/events?wait=0',headers=recipient))['event'],event)
            await self.call(self.path+'/ack',{'id':event['id']},recipient)
        self.assertEqual(self.view.state,'completed')
        self.assertFalse(any(self.view.queues.values()))
        self.assertFalse(self.view.plan or self.views.frames.grants or self.view.seen)

    async def test_revoke_wakes_wait_and_drops_data(self):
        await self.approve()
        poll = asyncio.create_task(self.call(self.path+'/events',headers=self.agent))
        await asyncio.sleep(.02)
        await self.call(self.path+'/messages',dict(id='a',type='message',data='data'),self.agent)
        await self.call(self.review, {'op':'revoke'}, self.human)
        self.assertEqual((await poll)['state'],'revoked')
        self.assertFalse(any(self.view.queues.values()))
        await self.call(self.path+'/messages',dict(id='b',type='message',data=1),self.agent,409)

    async def test_limits_expiry_and_roles(self):
        await self.call(BASE,dict(PLAN,timeout=0),expected=422)
        await self.call(BASE,dict(PLAN,peer='spoof'),expected=422)
        await self.call(BASE,PLAN,[(b'origin',b'http://127.0.0.1')],403)
        await self.approve()
        for kind in ['submit','ready','cancel','close']:
            await self.call(self.path+'/messages',dict(id='z',type=kind,data=1),self.agent,422)
        await self.call(self.path+'/messages',dict(id='z',type='message',data='x'*1048576),self.agent,413)
        self.view.deadline = 0
        self.view.schedule()
        await asyncio.sleep(.02)
        self.assertEqual(self.view.state,'expired')
        self.assertFalse(self.views.frames.grants)
        self.view.expire()
        await self.call(self.path,headers=self.agent,expected=410)

    async def test_discovery_never_lists_sessions(self):
        info = await self.call(BASE)
        self.assertEqual(info['version'],'0.1.0')
        self.assertNotIn(self.created['id'],str(info))
        self.assertNotIn(PLAN['purpose'],str(info))

    async def test_one_approval_wins_and_viewer_is_scoped(self):
        results = await asyncio.gather(*[
            self.request(self.review, 'POST', app=self.app, body=b'{"op":"approve"}',
                         headers=self.human+[(b'content-type',b'application/json')])
            for _ in range(2)])
        self.assertEqual(sorted(r[0] for r in results), [200,409])
        other = await self.call(BASE,PLAN)
        foreign = self.human + [(b'x-webview-viewer',self.view.viewer.encode())]
        await self.call(BASE+'/'+other['id'],headers=foreign,expected=403)
        await self.call(self.path+'/messages',dict(id='a',type='request',data='choice'),self.agent)
        await self.call(self.path+'/messages',dict(id='b',type='reply',reply_to='a',data=1),self.agent,409)
        self.assertEqual((await self.call(self.path,headers=foreign,method='DELETE'))['state'],'cancelled')
        self.assertFalse(self.views.frames.grants)

    async def test_missing_sdk_does_not_approve_or_disable_controller(self):
        self.views.sdk = self.root/'missing.js'
        await self.call(self.review,{'op':'approve'},self.human,503)
        self.assertEqual(self.view.state,'pending')
        self.assertFalse(self.views.frames.grants)
        self.assertEqual((await self.call(self.path,headers=self.agent,method='DELETE'))['state'],'closed')

    async def test_after_disconnect_no_more_data_can_be_sent(self):
        await self.approve()
        self.view.last['viewer'] -= 301
        self.view.touch('agent')
        await asyncio.sleep(.02)
        self.assertEqual(self.view.state,'expired')
        await self.call(self.path+'/messages',dict(id='a',type='message',data=1),self.agent,409)
