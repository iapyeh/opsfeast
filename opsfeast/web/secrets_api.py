"""Human-only host Secrets API with per-action administrator verification."""
from collections import deque
from threading import Lock
import time

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from opsfeast import admin, load_profiles, secret_management as service
from opsfeast.host_settings import HostSettingsError
from opsfeast.site import SiteConflict


def install(app, *, product, root, require_admin, human_authenticated, json_body):
    failures = deque()
    verification_lock = Lock()

    def verify(actor, password):
        # Serialize this small failure window independently of the login endpoint.
        with verification_lock:
            now = time.monotonic()
            while failures and failures[0] <= now - 60:
                failures.popleft()
            if len(failures) >= 5:
                raise HTTPException(429, 'secret_rate_limited')
            if admin.verify(root, actor, password):
                return True
            failures.append(time.monotonic())
            return False

    @app.post('/api/v1/secrets/{action}')
    async def secrets(action: str, request: Request):
        require_admin(request)
        if 'authorization' in request.headers or not human_authenticated(request):
            raise HTTPException(401, 'administrator_login_required')
        body = await json_body(request, 65536)
        keys = {'profile'}
        if action not in ('list', 'check', 'reveal', 'copy', 'add', 'update', 'delete'):
            raise HTTPException(422, 'invalid_secret_request')
        if action != 'list':
            keys.update(('admin_password', 'expected_revision'))
        if action not in ('list', 'check'):
            keys.update(('host', 'user', 'field'))
        if action in ('add', 'update'):
            keys.add('password')
        if set(body) != keys or any(not isinstance(v, str) or not v for k, v in body.items()
                                    if k != 'user' or v is not None):
            raise HTTPException(422, 'invalid_secret_request')
        profile = body['profile']
        try:
            if load_profiles(product)['default_profile'] != profile:
                raise SiteConflict('revision_conflict')
            if action == 'list':
                return await run_in_threadpool(service.inventory, product, profile)
            state = admin.status(root)
            actor = state['username']
            verified = await run_in_threadpool(verify, actor, body.pop('admin_password'))
            if not verified or not human_authenticated(request) or admin.status(root) != state:
                await run_in_threadpool(service.audit, root, actor, profile, action, 'denied')
                raise HTTPException(403, 'reauthentication_failed')
            binding = None if action == 'check' else (body['host'], body['user'], body['field'])
            return await run_in_threadpool(service.operate, product, root, actor, action, profile,
                                           body['expected_revision'], binding, body.get('password'))
        except (HTTPException, HostSettingsError, SiteConflict):
            raise
        except Exception:
            raise HTTPException(422, 'secret_operation_failed') from None

    @app.post('/api/v1/hosts/transfer/{action}')
    async def transfer(action: str, request: Request):
        from fastapi.responses import Response
        from opsfeast import host_transfer
        require_admin(request)
        if 'authorization' in request.headers or not human_authenticated(request):
            raise HTTPException(401, 'administrator_login_required')
        body = await json_body(request, 4 * host_transfer.LIMIT)
        fields = {'profile', 'expected_revision'}
        if action == 'export':
            fields.add('plaintext')
        elif action in ('preview', 'import'):
            fields.update(('text', 'mode', 'convert'))
        else:
            raise HTTPException(422, 'invalid_host_request')
        if action != 'preview':
            fields.add('admin_password')
        if action == 'import':
            fields.add('preview_id')
        if set(body) != fields or any(
            type(v) is not bool if k in ('plaintext', 'convert') else not isinstance(v, str) or not v
            for k, v in body.items()
        ):
            raise HTTPException(422, 'invalid_host_request')
        profile = body['profile']
        if load_profiles(product)['default_profile'] != profile:
            raise SiteConflict('revision_conflict')
        event = ('export_plaintext' if body.get('plaintext') else 'export_redacted') if action == 'export' else action
        state = admin.status(root)
        actor = state['username']
        try:
            if action != 'preview':
                verified = await run_in_threadpool(verify, actor, body.pop('admin_password'))
                if not verified or not human_authenticated(request) or admin.status(root) != state:
                    await run_in_threadpool(service.audit, root, actor, profile, event, 'denied')
                    raise HTTPException(403, 'reauthentication_failed')
                await run_in_threadpool(service.audit, root, actor, profile, event, 'authorized')
            operation = host_transfer.export_yaml if action == 'export' else host_transfer.import_yaml
            result = await run_in_threadpool(operation, product, **body)
        except HTTPException:
            raise
        except Exception as error:
            if action != 'preview':
                await run_in_threadpool(service.audit, root, actor, profile, event, 'failed')
            if isinstance(error, (HostSettingsError, SiteConflict)):
                raise
            raise HTTPException(422, 'host_export_failed' if action == 'export' else 'invalid_host_yaml') from None
        if action != 'preview':
            try:
                await run_in_threadpool(service.audit, root, actor, profile, event, 'success')
            except Exception:
                if action == 'export':
                    raise HTTPException(503, 'audit_unavailable') from None
                result['audit_warning'] = True
        if action == 'export':
            return Response(result, media_type='application/yaml', headers={
                'Content-Disposition': 'attachment; filename="hosts.yaml"', 'Cache-Control': 'no-store'})
        return result
