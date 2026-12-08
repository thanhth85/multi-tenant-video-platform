"""Private control endpoints for MediaMTX, gateways, publishers and metering."""
from backend.app_factory import create_app
from backend.api import media, gateways, publishers, usage

app = create_app('media-internal', (media.router, gateways.router, publishers.router,
                                    usage.internal_router))
