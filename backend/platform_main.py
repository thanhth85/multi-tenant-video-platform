"""Platform management only. It cannot register tenant media endpoints."""
from backend.app_factory import create_app
from backend.api import platform

app = create_app('platform', (platform.router,))
