"""Administrator-only host settings adapter; no SSH or recipe execution."""
from fastapi import Request,HTTPException
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from opsfeast.host_settings import HostSettingsError,inspect,mutate,read_proxy_command


def install(app,*,product,require_admin,json_body,human_authenticated):
    @app.exception_handler(HostSettingsError)
    async def error(request,exc):
        status=404 if exc.code=='host_not_found' else 409 if exc.code in ('host_already_exists','host_is_jump_dependency') else 422
        return JSONResponse({'detail':exc.code},status_code=status)

    @app.get('/api/v1/hosts')
    def list_hosts(request:Request,profile:str):
        require_admin(request)
        try:return inspect(product,profile=profile)
        except OSError:raise HTTPException(422,'host_storage_unavailable') from None

    @app.post('/api/v1/hosts/proxy-command')
    async def proxy_command(request:Request):
        from opsfeast.site import SiteConflict
        require_admin(request)
        if 'authorization' in request.headers or not human_authenticated(request):
            raise HTTPException(401,'administrator_login_required')
        body=await json_body(request,8192)
        if set(body)!={'profile','host_id','expected_revision'}:
            raise HTTPException(422,'invalid_host_request')
        try:command=await run_in_threadpool(read_proxy_command,product,**body)
        except SiteConflict:raise HTTPException(409,'revision_conflict') from None
        except OSError:raise HTTPException(422,'host_storage_unavailable') from None
        return JSONResponse({'proxy_command':command},headers={'Cache-Control':'no-store'})

    async def write(request,action):
        require_admin(request)
        body=await json_body(request,65536)
        expected={'profile','host_id','expected_revision'}|({'confirmation'} if action=='delete' else {'changes'})
        if set(body)!=expected:raise HTTPException(422,'invalid_host_request')
        try:return await run_in_threadpool(mutate,product,action=action,**body)
        except OSError:raise HTTPException(422,'host_storage_unavailable') from None
        except ImportError:raise HTTPException(503,'host_writer_dependency_missing') from None

    @app.post('/api/v1/hosts')
    async def create_host(request:Request):return await write(request,'create')

    @app.patch('/api/v1/hosts')
    async def update_host(request:Request):return await write(request,'update')

    @app.delete('/api/v1/hosts')
    async def delete_host(request:Request):return await write(request,'delete')

    @app.post('/api/v1/hosts/secrets/{action}')
    async def host_secrets(action: str, request: Request):
        from opsfeast.host_conversion import preview, convert
        from opsfeast.site import SiteConflict
        require_admin(request)
        if 'authorization' in request.headers or not human_authenticated(request):
            raise HTTPException(401, 'administrator_login_required')
        body = await json_body(request, 8192)
        fields = {'profile'} if action == 'preview' else {'profile', 'source', 'expected_revision'}
        if action not in ('preview', 'convert') or set(body) != fields or not all(
                isinstance(value, str) and value for value in body.values()):
            raise HTTPException(422, 'invalid_host_request')
        try:
            result = await run_in_threadpool(preview if action == 'preview' else convert, product, **body)
        except SiteConflict:
            raise HTTPException(409, 'revision_conflict') from None
        except HostSettingsError:
            raise
        except ImportError:
            raise HTTPException(503, 'secret_dependency_missing') from None
        except Exception:
            # Round-trip parser and OS errors can contain snippets or private paths.
            raise HTTPException(422, 'secret_conversion_failed') from None
        return JSONResponse(result, headers={'Cache-Control': 'no-store'})
