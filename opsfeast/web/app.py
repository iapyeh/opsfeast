"""Local preview and capability-protected installation presentation settings."""
import hmac
import json
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from opsfeast import ConfigError, REPOSITORY_ROOT
from opsfeast.identity import read_identity
from opsfeast import site, admin
from .security import Sessions, LIFETIME, EditingSessions, EDIT_LIFETIME, AgentCapability, cookie_names, login_destination

WEB_ROOT = REPOSITORY_ROOT / 'web'
PAGES = ('/', '/setup', '/login', '/workspace', '/settings', '/settings/hosts', '/settings/recipes', '/settings/bundle-recipes', '/settings/execution', '/settings/parameters', '/settings/retention', '/settings/site', '/settings/profiles', '/operations', '/hosts', '/recipes', '/recipe-plate', '/retention', '/apps', '/learn', '/docs', '/work', '/logs', '/sarif', '/skills', '/recipes/data')


def create_app(installation=None, *, data_root=None, agent_token=None, edit_token=None, interactive_options=None, console_options=None) -> FastAPI:
    """Local Web app; token bootstrap, administrator config writes, opt-in Console."""
    from opsfeast.storage import resolve_data_root
    root = resolve_data_root(WEB_ROOT.parent if installation is None else installation, data_root=data_root, required=True)
    product = WEB_ROOT.parent if installation is None else Path(installation).resolve(strict=True)
    COOKIE,EDIT_COOKIE=cookie_names(root)
    sessions = Sessions()
    editing_sessions = EditingSessions()
    from .setup_forms import SetupForms, InvalidSetupGrant, LIFETIME as SETUP_LIFETIME
    setup_forms=SetupForms()
    SETUP_COOKIE=EDIT_COOKIE+'_setup'
    agent_capability = AgentCapability(agent_token)
    del agent_token
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def lifespan(application):
        try:yield
        finally:
            from starlette.concurrency import run_in_threadpool
            await webviews.shutdown()
            preview=getattr(application.state,'note_bundle_preview',None)
            if preview is not None:await run_in_threadpool(preview.close)
    app = FastAPI(title='OpsFeast Web preview', docs_url=None, redoc_url=None, openapi_url=None,lifespan=lifespan)
    from .browser_events import BrowserEvents
    app.state.browser_events=BrowserEvents()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', '[::1]'])

    @app.middleware('http')
    async def preview_headers(request, call_next):
        response = await call_next(request)
        widget_styles = ''
        uses_widgets = (
            (request.url.path == '/hosts' and request.query_params.get('view') in ('profiling', 'access'))
            or (request.url.path == '/logs' and not request.query_params.get('result'))
        )
        if uses_widgets and response.status_code == 200:
            # W2UI sizes its panes with style attributes and ships embedded icons.
            widget_styles = "style-src-attr 'unsafe-inline'; font-src 'self' data:; "
        response.headers.setdefault('Content-Security-Policy', (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            + widget_styles +
            "img-src 'self' blob:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        ))
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-OpsFeast-Actor'] = 'agent' if agent_authorized(request) else ('administrator' if human_authenticated(request) else 'anonymous')
        return response

    @app.exception_handler(ConfigError)
    async def config_error(request, exc):
        # Public errors are typed; no paths, user values or exception strings.
        conflict = isinstance(exc, site.SiteConflict)
        credential_error = isinstance(exc, admin.InvalidCredentials)
        return JSONResponse(status_code=409 if conflict else 401 if credential_error else 422,
                            content={'detail': 'revision_conflict' if conflict else 'invalid_credentials' if credential_error else 'invalid_configuration'})

    def check_origin(request):
        origin = request.headers.get('origin')
        if origin is not None and origin != str(request.base_url).rstrip('/'):
            raise HTTPException(403, 'same_origin_required')
        if request.headers.get('sec-fetch-site') == 'cross-site':
            raise HTTPException(403, 'same_origin_required')

    def local_capability(request):
        auth=request.headers.get('authorization','')
        return agent_authorized(request) or bool(edit_token and hmac.compare_digest(auth.encode(),('Bearer '+edit_token).encode())) or editing_sessions.valid(request.cookies.get(EDIT_COOKIE))

    def agent_authorized(request):
        return agent_capability.valid(request.headers.get('authorization',''))

    def human_authenticated(request):
        return sessions.authenticated(request.cookies.get(COOKIE),root)

    def authenticated(request):
        return agent_authorized(request) or human_authenticated(request)

    def require_admin(request):
        check_origin(request)
        if not authenticated(request): raise HTTPException(401,'administrator_login_required')
        expected=request.headers.get('x-opsfeast-default-profile')
        if expected is not None:
            from opsfeast import load_profiles
            from urllib.parse import unquote
            if unquote(expected)!=load_profiles(product)['default_profile']:raise HTTPException(409,'default_profile_changed_reload')

    def authorize(request):
        check_origin(request)
        if not local_capability(request) and not authenticated(request):
            raise HTTPException(401,'site_edit_token_or_login_required')

    @app.post('/api/v1/site/unlock')
    def unlock_site(request: Request):
        authorize(request)
        editing_sessions.revoke(request.cookies.get(EDIT_COOKIE))
        response=JSONResponse({'unlocked':True,'expires_in':EDIT_LIFETIME})
        response.set_cookie(EDIT_COOKIE,editing_sessions.issue(),httponly=True,samesite='strict',
                            secure=request.url.scheme=='https',path='/')
        return response

    @app.post('/api/v1/site/lock')
    def lock_site(request: Request):
        check_origin(request)
        editing_sessions.revoke(request.cookies.get(EDIT_COOKIE))
        response=JSONResponse({'unlocked':False})
        response.delete_cookie(EDIT_COOKIE,path='/')
        return response

    async def bounded_body(request, limit):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > limit:
                raise HTTPException(413, 'request_too_large')
        return bytes(data)

    @app.post('/api/v1/reports/sarif')
    async def sarif_download(request: Request):
        from fastapi.responses import Response
        from starlette.concurrency import run_in_threadpool
        from opsfeast import sarif
        from .sarif_download import download
        from opsfeast.report_view import MAX_BYTES
        require_admin(request)
        if request.headers.get('content-type', '').split(';')[0] != 'application/json':
            raise HTTPException(415, 'json_required')
        content = await bounded_body(request, MAX_BYTES)
        try:
            output, headers = await run_in_threadpool(download, content)
        except (ValueError, TypeError, RecursionError, OverflowError):
            raise HTTPException(422, 'invalid_sarif_input') from None
        filename = 'findings.sarif' if headers.get('X-Sarif-Source') else 'package-security.sarif'
        headers['Content-Disposition'] = f'attachment; filename="{filename}"'
        return Response(output, media_type=sarif.MEDIA_TYPE, headers=headers)

    async def landing(request: Request):
        if request.url.path == '/login' and human_authenticated(request):
            return RedirectResponse(login_destination(request.query_params.get('next')), status_code=303)
        protected = admin.status(root)['configured'] and request.url.path in ('/workspace','/operations','/hosts','/recipes','/recipe-plate','/retention','/apps','/work','/logs','/sarif','/skills','/recipes/data')
        if protected and not authenticated(request):
            destination=request.url.path+('?' + request.url.query if request.url.query else '')
            return RedirectResponse('/login?next='+quote(destination,safe=''), status_code=303)
        return FileResponse(WEB_ROOT / 'index.html')
    for page in PAGES:
        app.add_api_route(page, landing, methods=['GET'], include_in_schema=False)

    @app.get('/api/v1/preview')
    async def preview_status():
        return {'mode': 'preview', 'data_source': 'installation_presentation',
                'authentication': 'single_administrator', 'site_edit_authentication': 'local_capability_or_administrator_session',
                'operations_enabled': bool(interactive_options), 'interactive_enabled': bool(interactive_options), 'profile_configuration_enabled': True}

    async def json_body(request, limit=8192):
        if request.headers.get('content-type','').split(';')[0] != 'application/json':
            raise HTTPException(415,'json_required')
        try:
            value=json.loads(await bounded_body(request,limit))
        except (ValueError,UnicodeError):raise HTTPException(422,'invalid_json') from None
        if not isinstance(value,dict):raise HTTPException(422,'object_required')
        return value

    from .webviews import WebViews
    webviews = WebViews(app, WEB_ROOT, human_authenticated, check_origin, json_body)
    app.state.webviews = webviews

    from .interactive_api import install
    install(app,root=root,product=product,web_root=WEB_ROOT,options=interactive_options,
            check_origin=check_origin,authenticated=human_authenticated,agent_authorized=agent_authorized,json_body=json_body)

    from .console_api import install as install_console_records
    install_console_records(app,root=root,product=product,web_root=WEB_ROOT,options=console_options,
                            check_origin=check_origin,authenticated=authenticated,agent_authorized=agent_authorized,require_admin=require_admin,json_body=json_body)

    from .external_console import install as install_external_console
    install_external_console(app, product=product, check_origin=check_origin,
                             human_authenticated=human_authenticated, json_body=json_body)

    from .secrets_api import install as install_secrets
    install_secrets(app, product=product, root=root, require_admin=require_admin,
                    human_authenticated=human_authenticated, json_body=json_body)
    from .access_api import install as install_access
    install_access(app, product=product, human_authenticated=human_authenticated,
                   require_admin=require_admin, json_body=json_body)
    from .host_api import install as install_hosts
    install_hosts(app,product=product,human_authenticated=human_authenticated,require_admin=require_admin,json_body=json_body)

    from .note_bundle_preview import BundlePreview
    app.state.note_bundle_preview=BundlePreview(product)
    from .note_bundle_api import install as install_note_bundles
    install_note_bundles(app,product=product,require_admin=require_admin,json_body=json_body,
                        bounded_body=bounded_body,authenticated=authenticated,preview=app.state.note_bundle_preview)

    from .workspace_api import install as install_workspace
    install_workspace(app, product=product, require_admin=require_admin, json_body=json_body)

    from .recipe_api import install as install_recipe_execution
    install_recipe_execution(app, product=product, root=root, require_admin=require_admin, json_body=json_body)

    @app.get('/api/v1/updates')
    def installed_versions(request: Request):
        require_admin(request)
        from opsfeast.updates import current
        return current(product)

    @app.post('/api/v1/updates/check')
    async def check_versions(request: Request):
        require_admin(request)
        body = await json_body(request)
        if set(body) != {'product'} or body['product'] not in ('opsfeast', 'sshscript'):
            raise HTTPException(422, 'invalid_update_check')
        from opsfeast.updates import check
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(check, product, body['product'])

    from .host_notes_api import install as install_host_notes
    install_host_notes(app,product=product,require_admin=require_admin,json_body=json_body,agent_authorized=agent_authorized)

    @app.get('/api/v1/agent/browser-events')
    async def browser_events(request: Request, after: int=0, wait: int=0):
        check_origin(request)
        if not agent_authorized(request):raise HTTPException(401,'agent_capability_required')
        from starlette.concurrency import run_in_threadpool
        try:return await run_in_threadpool(app.state.browser_events.read,after,wait)
        except ValueError:raise HTTPException(422,'invalid_event_cursor') from None

    @app.get('/api/v1/auth/status')
    def auth_status(request: Request):
        state=admin.status(root)
        signed_in=human_authenticated(request)
        return {'configured':state['configured'],'authenticated':signed_in,
                'username':state['username'] if signed_in else None,
                'agent_authorized':agent_authorized(request)}

    @app.get('/api/v1/setup')
    def setup_status(request: Request):
        check_origin(request)
        return {'schema_version':'0.1.0','admin_configured':admin.status(root)['configured'],
                'authenticated':human_authenticated(request),'edit_unlocked':local_capability(request),
                'local_unlock_available':bool(edit_token), 'agent_control_available':agent_capability.digest is not None}

    @app.post('/api/v1/agent/setup-form')
    async def issue_setup_form(request: Request):
        check_origin(request)
        if not agent_authorized(request):raise HTTPException(401,'agent_capability_required')
        if admin.status(root)['configured']:raise HTTPException(409,'administrator_already_configured')
        if await json_body(request)!={}:raise HTTPException(422,'invalid_setup_request')
        token=setup_forms.issue()
        return {'schema_version':'0.1.0','url':str(request.base_url).rstrip('/')+'/setup#setup-token='+token,'expires_in':SETUP_LIFETIME}

    def setup_origin(request):
        check_origin(request)
        if request.headers.get('origin')!=str(request.base_url).rstrip('/'):
            raise HTTPException(403,'same_origin_required')

    @app.post('/api/v1/setup/claim')
    async def claim_setup_form(request: Request):
        setup_origin(request)
        if admin.status(root)['configured']:raise HTTPException(409,'administrator_already_configured')
        body=await json_body(request)
        if set(body)!={'token'}:raise HTTPException(422,'invalid_setup_request')
        try:browser,csrf,remaining=setup_forms.claim(body['token'])
        except (InvalidSetupGrant,UnicodeError):raise HTTPException(401,'invalid_setup_grant') from None
        response=JSONResponse({'schema_version':'0.1.0','csrf':csrf,'expires_in':remaining})
        response.set_cookie(SETUP_COOKIE,browser,httponly=True,samesite='strict',secure=request.url.scheme=='https',max_age=remaining,path='/api/v1/setup')
        return response

    @app.post('/api/v1/setup/administrator')
    async def submit_setup_form(request: Request):
        setup_origin(request)
        if admin.status(root)['configured']:raise HTTPException(409,'administrator_already_configured')
        body=await json_body(request)
        if set(body)!={'username','password','csrf'}:raise HTTPException(422,'invalid_setup_request')
        from starlette.concurrency import run_in_threadpool
        try:
            await run_in_threadpool(setup_forms.complete,request.cookies.get(SETUP_COOKIE),body['csrf'],
                lambda:admin.configure(root,username=body['username'],password=body['password'],expected_revision=0))
        except (InvalidSetupGrant,UnicodeError):raise HTTPException(401,'invalid_setup_grant') from None
        response=JSONResponse({'configured':True})
        response.delete_cookie(SETUP_COOKIE,path='/api/v1/setup')
        return response

    @app.put('/api/v1/agent/administrator')
    async def agent_administrator(request: Request):
        check_origin(request)
        if not agent_authorized(request):raise HTTPException(401,'agent_capability_required')
        body=await json_body(request)
        if set(body)!={'username','password','expected_revision'}:raise HTTPException(422,'invalid_admin_request')
        from starlette.concurrency import run_in_threadpool
        result=await run_in_threadpool(admin.set_by_agent,root,**body)
        sessions.clear()
        return {**result,'actor':'agent'}

    @app.post('/api/v1/auth/login')
    async def login(request: Request):
        check_origin(request)
        body=await json_body(request)
        if set(body)!={'username','password'}:raise HTTPException(422,'invalid_login_request')
        if not sessions.allow_login():raise HTTPException(429,'login_rate_limited')
        from starlette.concurrency import run_in_threadpool
        before=admin.status(root)
        if not await run_in_threadpool(admin.verify,root,body['username'],body['password']):
            raise HTTPException(401,'invalid_credentials')
        if admin.status(root)['revision'] != before['revision']:
            raise HTTPException(401,'invalid_credentials')
        token=sessions.issue(before['revision'])
        response=JSONResponse({'authenticated':True})
        response.set_cookie(COOKIE,token,httponly=True,samesite='strict',secure=request.url.scheme=='https',max_age=LIFETIME,path='/')
        return response

    @app.post('/api/v1/auth/logout')
    def logout(request: Request):
        check_origin(request)
        sessions.revoke(request.cookies.get(COOKIE))
        editing_sessions.revoke(request.cookies.get(EDIT_COOKIE))
        response=JSONResponse({'authenticated':False})
        response.delete_cookie(COOKIE,path='/')
        response.delete_cookie(EDIT_COOKIE,path='/')
        return response

    @app.get('/api/v1/admin')
    def administrator(request: Request):
        if not (not admin.status(root)['configured'] and local_capability(request)):
            require_admin(request)
        return admin.status(root)

    @app.post('/api/v1/admin/bootstrap')
    async def bootstrap(request: Request):
        check_origin(request)
        if not local_capability(request):raise HTTPException(401,'local_bootstrap_capability_required')
        if admin.status(root)['configured']:raise HTTPException(409,'administrator_already_configured')
        body=await json_body(request)
        if set(body)!={'username','password','expected_revision'}:raise HTTPException(422,'invalid_admin_request')
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(admin.configure,root,**body)

    @app.put('/api/v1/admin')
    async def update_administrator(request: Request):
        require_admin(request)
        body=await json_body(request)
        if set(body)!={'username','password','current_password','expected_revision'}:raise HTTPException(422,'invalid_admin_request')
        from starlette.concurrency import run_in_threadpool
        result=await run_in_threadpool(admin.configure,root,**body)
        sessions.clear()
        response=JSONResponse(result);response.delete_cookie(COOKIE,path='/')
        return response

    @app.get('/api/v1/profiles')
    def profiles_status(request: Request):
        require_admin(request)
        from opsfeast.profile_settings import inspect
        return inspect(product)

    @app.post('/api/v1/profiles')
    async def create_profile(request: Request):
        require_admin(request)
        body=await json_body(request)
        if not {'name','namespace','expected_revision'} <= set(body) or set(body)-{'name','namespace','expected_revision','description'}:raise HTTPException(422,'invalid_profile_request')
        if 'description' in body:
            from opsfeast import profile_description
            profile_description(body['description'])
        from opsfeast.profile_settings import create
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(create,product,root,**body)

    @app.put('/api/v1/profiles/default')
    async def switch_profile(request: Request):
        require_admin(request)
        body=await json_body(request)
        if set(body)!={'name','expected_revision'}:raise HTTPException(422,'invalid_profile_request')
        from opsfeast.profile_settings import use
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(use,product,**body)

    @app.patch('/api/v1/profiles')
    async def update_profile(request: Request):
        require_admin(request)
        body=await json_body(request)
        if set(body)!={'name','description','expected_revision'}:raise HTTPException(422,'invalid_profile_request')
        from opsfeast.profile_settings import update
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(update,product,**body)

    @app.post('/api/v1/profiles/attach')
    async def attach_profile(request: Request):
        require_admin(request)
        body=await json_body(request)
        if not {'name','root','expected_revision'} <= set(body) or set(body)-{'name','root','expected_revision','description'}:raise HTTPException(422,'invalid_profile_request')
        if 'description' in body:
            from opsfeast import profile_description
            profile_description(body['description'])
        from opsfeast.profile_settings import attach
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(attach,product,**body)

    from .profile_api import install as install_profile_lifecycle
    install_profile_lifecycle(app,product=product,root=root,require_admin=require_admin,json_body=json_body)

    @app.get('/api/v1/settings/catalog')
    def settings_catalog():
        from opsfeast.settings import catalog
        return catalog()

    @app.get('/api/v1/site')
    def public_settings():
        return site.public_site(root)

    @app.get('/api/v1/site/settings')
    def private_settings(request: Request):
        authorize(request)
        identity = read_identity(root)
        return {'site': site.read_site(root), 'identity': {key: identity[key] for key in ('id', 'name', 'description', 'identity_status')}}

    @app.put('/api/v1/site/settings')
    async def update_settings(request: Request):
        authorize(request)
        if request.headers.get('content-type', '').split(';')[0] != 'application/json':
            raise HTTPException(415, 'json_required')
        try:
            payload = json.loads(await bounded_body(request, 8192))
        except (ValueError, UnicodeError):
            raise HTTPException(422, 'invalid_json') from None
        if not isinstance(payload, dict) or set(payload) != {'settings', 'expected_revision'}:
            raise HTTPException(422, 'invalid_site_request')
        # Sync image/storage operations are dispatched off the event loop.
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(site.save_site, root, payload['settings'], expected_revision=payload['expected_revision'])

    @app.post('/api/v1/site/images')
    async def upload(request: Request):
        authorize(request)
        if request.headers.get('content-type') not in ('image/png', 'image/jpeg'):
            raise HTTPException(415, 'png_or_jpeg_required')
        content = await bounded_body(request, site.MAX_UPLOAD)
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(site.upload_image, root, content)

    @app.get('/site-assets/{asset_id}')
    def site_image(asset_id: str):
        try:
            path = site.image_path(root, asset_id)
        except ConfigError:
            raise HTTPException(404, 'site_asset_unavailable') from None
        return FileResponse(path, media_type='image/png')

    app.mount('/assets', StaticFiles(directory=WEB_ROOT / 'assets'), name='assets')
    return app
