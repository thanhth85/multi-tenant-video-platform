"""Platform management only. It cannot register tenant media endpoints."""
from backend.shared.http.app_factory import create_app
from backend.platform.api.v1 import accounts, platform

app = create_app('platform-api', (platform.router, accounts.router))
