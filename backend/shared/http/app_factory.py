"""Three deployable APIs share instrumentation, never router registrations."""
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from backend.shared import db
from backend.shared.config import settings
from backend.shared.contracts.errors import install_contract

HTTP_REQUESTS = Counter('platform_http_requests_total', 'Requests by route and status',
                        ['service', 'route', 'method', 'status'])
HTTP_DURATION = Histogram('platform_http_duration_seconds', 'API duration',
                          ['service', 'route', 'method'])


def create_app(service: str, routers: tuple) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app):
        settings.validate(service)
        yield
        db.close_pools()

    app = FastAPI(title=f'Video Surveillance {service} API', version='0.4.0', lifespan=lifespan)
    install_contract(app)
    for router in routers:
        app.include_router(router)

    @app.middleware('http')
    async def observe(request, call_next):
        start = monotonic()
        try:
            response = await call_next(request)
        except Exception:
            HTTP_REQUESTS.labels(service, 'unhandled', request.method, '500').inc()
            raise
        route = request.scope.get('route')
        label = route.path if route else 'unmatched'
        HTTP_REQUESTS.labels(service, label, request.method, str(response.status_code)).inc()
        HTTP_DURATION.labels(service, label, request.method).observe(monotonic() - start)
        return response

    @app.get('/metrics', include_in_schema=False)
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get('/healthz')
    def healthz():
        return {'status': 'ok'}

    @app.get('/readyz')
    def readyz():
        try:
            with db.transaction() as conn:
                conn.execute('SELECT 1')
        except Exception as exc:
            raise HTTPException(503, 'PostgreSQL unavailable') from exc
        return {'status': 'ready'}
    return app
