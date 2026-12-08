"""FastAPI control plane for tenants, cameras and usage."""
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from time import monotonic
from contextlib import asynccontextmanager
from backend import db
from backend.api import auth, cameras, policies, usage, media, sites, gateways, routing, recordings, alerts, billing, audit, tenants, platform, publishers

@asynccontextmanager
async def lifespan(_app):
    yield
    db.close_pools()

app = FastAPI(title="Multi-Tenant Video Surveillance Platform", version="0.2.0",lifespan=lifespan)
for router in (auth.router,cameras.router,policies.router,usage.router,media.router,
               sites.router,gateways.router,routing.router,recordings.router,alerts.router,billing.router,audit.router,tenants.router,
               platform.router,publishers.router):
    app.include_router(router)

HTTP_REQUESTS=Counter('platform_http_requests_total','Requests by route and status',['route','method','status'])
HTTP_DURATION=Histogram('platform_http_duration_seconds','API duration',['route','method'])

@app.middleware('http')
async def observe(request,call_next):
    start=monotonic()
    try:
        response=await call_next(request)
    except Exception:
        HTTP_REQUESTS.labels('unhandled',request.method,'500').inc()
        raise
    route=request.scope.get('route')
    label=route.path if route else 'unmatched'
    HTTP_REQUESTS.labels(label,request.method,str(response.status_code)).inc()
    HTTP_DURATION.labels(label,request.method).observe(monotonic()-start)
    return response

@app.get('/metrics',include_in_schema=False)
def metrics():
    return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)

@app.get("/healthz")
def healthz():
    return {"status":"ok"}

@app.get("/readyz")
def readyz():
    try:
        with db.transaction() as conn:
            conn.execute('SELECT 1')
    except Exception as exc:
        raise HTTPException(503, 'PostgreSQL unavailable') from exc
    return {"status":"ready"}
