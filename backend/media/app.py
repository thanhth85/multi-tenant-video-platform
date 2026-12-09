"""Private control endpoints for MediaMTX, gateways, publishers and metering."""
from backend.common.app_factory import create_app
from backend.media.api import media, gateways, publishers
from backend.media.api import usage

app = create_app('media-internal', (media.router, gateways.router, publishers.router,
                                    usage.router))
