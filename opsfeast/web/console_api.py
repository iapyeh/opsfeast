"""Console block HTTP/SSE and administrator-authenticated response transport."""
import asyncio
import hmac
import json
import sqlite3
import time
from urllib.parse import quote
from fastapi import Request, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool
from opsfeast import admin
from opsfeast.console_records import Records, RecordError, identifier

STREAM_RECHECK_SECONDS=.25  # Cross-process writes remain discoverable without notifications.

def install(app, *, root, product, web_root, options, check_origin, authenticated, agent_authorized, require_admin, json_body):
    records=Records(root/'console-records');app.state.console_records=records
    from opsfeast.console_secrets import SecretBroker
    broker = SecretBroker()
    app.state.console_secrets = broker
    from contextlib import asynccontextmanager
    previous_lifespan = app.router.lifespan_context
    @asynccontextmanager
    async def lifespan(application):
        async with previous_lifespan(application) as state:
            try:
                yield state
            finally:
                broker.close()
    app.router.lifespan_context = lifespan
    changed=asyncio.Condition()
    async def mutate(method,*args):
        result=await run_in_threadpool(method,*args)
        # Notify only after durable commit, including exact idempotent retries.
        async with changed:changed.notify_all()
        return result
    def authorize(request,write=False):
        check_origin(request)
        if authenticated(request):return
        supplied=request.headers.get('authorization','').encode()
        for role in (('writer',) if write else ('writer','reader')):
            expected=('Bearer '+options[role+'_token']).encode() if options else b''
            if expected and hmac.compare_digest(supplied,expected):return
        raise HTTPException(401,'console_writer_required' if write else 'administrator_login_required')
    def secret_writer(request):
        check_origin(request)
        if agent_authorized(request):return
        expected = ('Bearer '+options['writer_token']).encode() if options else b''
        if not expected or not hmac.compare_digest(request.headers.get('authorization','').encode(), expected):
            raise HTTPException(401, 'console_writer_required')

    # Values bypass Records, SSE, SQLite and ordinary form replies entirely.
    @app.get('/api/v1/console-sessions/{session_id}/secret-requests')
    def secret_pending(session_id:str, request:Request):
        require_admin(request)
        records.cursor(session_id)
        return {'requests': broker.pending(session_id)}
    @app.post('/api/v1/console-sessions/{session_id}/secret-requests')
    async def secret_create(session_id:str, request:Request):
        secret_writer(request)
        await run_in_threadpool(records.cursor, session_id)
        return broker.create(session_id, await json_body(request, 2048))
    @app.post('/api/v1/console-sessions/{session_id}/secret-requests/{request_id}/submit')
    async def secret_submit(session_id:str, request_id:str, request:Request):
        require_admin(request)
        return broker.submit(session_id, request_id, await json_body(request, 32768))
    @app.post('/api/v1/console-sessions/{session_id}/secret-requests/{request_id}/take')
    async def secret_take(session_id:str, request_id:str, request:Request):
        secret_writer(request)
        return broker.take(session_id, request_id, await json_body(request, 2048))
    @app.post('/api/v1/console-sessions/{session_id}/secret-requests/{request_id}/cancel')
    async def secret_cancel(session_id:str, request_id:str, request:Request):
        if authenticated(request) and not agent_authorized(request):
            require_admin(request)
            body = await json_body(request, 2048)
            if body: raise HTTPException(422, 'invalid_fields')
            return broker.cancel(session_id, request_id)
        secret_writer(request)
        return broker.cancel(session_id, request_id, await json_body(request, 2048))
    def page(request,filename):
        check_origin(request)
        if not authenticated(request):return RedirectResponse('/login?next='+quote(request.url.path+('?' + request.url.query if request.url.query else ''),safe=''),status_code=303)
        return FileResponse(web_root/filename)
    @app.exception_handler(RecordError)
    async def error(request,exc):
        return JSONResponse({'detail':str(exc)},status_code=404 if str(exc) in ('unknown_session','unknown_block','unknown_page') else 409)
    @app.get('/console/{session_id}')
    def reader(session_id:str,request:Request):return page(request,'console.html')
    @app.get('/console/{session_id}/blocks/{block_id}')
    def block_page(session_id:str,block_id:str,request:Request):return page(request,'console-block.html')
    @app.get('/console/{session_id}/history')
    def history_page(session_id:str,request:Request):return page(request,'console.html')
    @app.get('/console/{session_id}/history/blocks/{block_id}')
    def history_block_page(session_id:str,block_id:str,request:Request):return page(request,'console-block.html')
    @app.post('/api/v1/console-sessions')
    async def create(request:Request):
        authorize(request,True)
        result=await run_in_threadpool(records.create,await json_body(request,16384))
        return {**result,'reader_url':'/console/'+result['session']['session_id'], 'worker_registration': True}
    @app.post('/api/v1/console-sessions/{session_id}/worker')
    async def register_worker(session_id:str,request:Request):
        secret_writer(request)
        return await run_in_threadpool(records.register_worker, session_id, await json_body(request, 1024))
    @app.get('/api/v1/console-sessions')
    def history(request:Request,profile:str,host_id:str,limit:int=Query(25,ge=1,le=100),before:str|None=None):
        require_admin(request)
        from opsfeast.core import Instance
        try:
            selected=Instance.open(product).profile(profile)
            selected.hosts.get(host_id)
            result=records.list_sessions(selected.name+' / '+host_id,limit=limit,before=before)
        except (OSError,sqlite3.Error):
            raise HTTPException(422,'console_history_unavailable') from None
        return {**result,'profile':selected.name,'host_id':host_id}
    @app.get('/api/v1/console-sessions/{session_id}')
    async def snapshot(session_id:str,request:Request,page:int|None=Query(None,ge=1),block_id:str|None=None):
        authorize(request)
        if page is not None and block_id is not None:
            raise HTTPException(422, 'console_snapshot_scope_conflict')
        result = await run_in_threadpool(records.snapshot, session_id, page, block_id)
        return {**result, 'worker_registration': True}
    @app.post('/api/v1/console-sessions/{session_id}/reader-events')
    async def reader_opened(session_id:str,request:Request):
        require_admin(request)
        if agent_authorized(request):raise HTTPException(403,'human_reader_required')
        body=await json_body(request,2048)
        if (set(body)!={'view','block_id','seen_seq'} or body['view'] not in ('live','history','block','history_block')
                or type(body['seen_seq']) is not int or body['seen_seq']<0):
            raise HTTPException(422,'invalid_reader_event')
        is_block=body['view'] in ('block','history_block')
        if is_block:
            try:
                identifier(body['block_id'])
            except RecordError:
                raise HTTPException(404,'unknown_block') from None
        elif body['block_id'] is not None:raise HTTPException(422,'invalid_reader_event')
        seq = await run_in_threadpool(records.cursor, session_id, body['block_id'])
        if body['seen_seq']>seq:raise HTTPException(422,'future_record_cursor')
        event=app.state.browser_events.publish(session_id=session_id,**body)
        return {'accepted':True,'event':event}

    @app.post('/api/v1/console-sessions/{session_id}/blocks')
    async def add(session_id:str,request:Request):
        authorize(request,True);return await mutate(records.add_block,session_id,await json_body(request,65536))
    @app.post('/api/v1/console-sessions/{session_id}/activity')
    async def activity(session_id:str,request:Request):
        authorize(request,True);return await mutate(records.activity,session_id,await json_body(request,4096))
    @app.post('/api/v1/console-sessions/{session_id}/blocks/{block_id}/append')
    async def append(session_id:str,block_id:str,request:Request):
        authorize(request,True);return await mutate(records.append,session_id,block_id,await json_body(request,65536))
    @app.post('/api/v1/console-sessions/{session_id}/blocks/{block_id}/finish')
    async def finish(session_id:str,block_id:str,request:Request):
        authorize(request,True);return await mutate(records.finish,session_id,block_id,await json_body(request,4096))
    @app.get('/api/v1/console-sessions/{session_id}/blocks/{block_id}/content')
    async def content(session_id:str,block_id:str,request:Request,offset:int=0,limit:int=16384):
        authorize(request);return await run_in_threadpool(records.content,session_id,block_id,offset,limit)
    @app.post('/api/v1/console-sessions/{session_id}/blocks/{block_id}/responses')
    async def respond(session_id:str,block_id:str,request:Request):
        check_origin(request)
        if not authenticated(request):raise HTTPException(401,'administrator_login_required')
        actor='agent' if agent_authorized(request) else admin.status(root)['username']
        from functools import partial
        responder=partial(records.respond,authority='agent_capability' if agent_authorized(request) else 'administrator_cookie')
        return await mutate(responder,session_id,block_id,await json_body(request,32768),actor)
    @app.get('/api/v1/console-sessions/{session_id}/responses')
    async def responses(session_id:str,request:Request,after:int=0,wait:int=0):
        authorize(request)
        if not 0<=wait<=25:raise HTTPException(422,'invalid_wait')
        cursor=after;deadline=time.monotonic()+wait
        while True:
            authorize(request)
            batch=await run_in_threadpool(records.events,session_id,cursor)
            if batch:cursor=batch[-1]['seq']
            replies=[event for event in batch if event['type']=='response.created']
            if replies or (time.monotonic()>=deadline and len(batch)<100):return {'seq':cursor,'responses':replies}
            if await request.is_disconnected():return {'seq':cursor,'responses':[]}
            if len(batch)<100:await asyncio.sleep(.2)
    @app.get('/api/v1/console-sessions/{session_id}/stream')
    async def stream(session_id:str,request:Request,after:int=0):
        authorize(request);await run_in_threadpool(records.events,session_id,after)
        async def generate():
            cursor=after;heartbeat=time.monotonic()
            while not await request.is_disconnected():
                try:authorize(request)
                except HTTPException:return
                # Read and enter the wait under the same lock: a commit cannot
                # notify in the gap between an empty read and subscribing.
                try:
                    async with changed:
                        batch=await run_in_threadpool(records.events,session_id,cursor)
                        if not batch:
                            try:await asyncio.wait_for(changed.wait(),STREAM_RECHECK_SECONDS)
                            except asyncio.TimeoutError:pass
                            batch=await run_in_threadpool(records.events,session_id,cursor)
                except RecordError as exc:
                    if str(exc) == 'unknown_session':
                        return
                    raise
                try:authorize(request)
                except HTTPException:return
                for event in batch:
                    cursor=event['seq']
                    yield f'id: {cursor}\ndata: '+json.dumps(event,ensure_ascii=False)+'\n\n'
                if time.monotonic()-heartbeat>=10:
                    yield ': heartbeat\n\n';heartbeat=time.monotonic()
        return StreamingResponse(generate(),media_type='text/event-stream',headers={'X-Accel-Buffering':'no','Cache-Control':'no-cache'})
