"""Private control endpoints for MediaMTX, gateways, publishers and metering."""
from backend.shared.http.app_factory import create_app
from backend.media.api import gateways, mediamtx_auth, publishers, usage

app = create_app('media-api', (mediamtx_auth.router, gateways.router,
    publishers.router, usage.router))
