"""Platform management only. It cannot register tenant media endpoints."""
from backend.common.app_factory import create_app
from backend.platform.api import platform

app = create_app('platform', (platform.router,))
