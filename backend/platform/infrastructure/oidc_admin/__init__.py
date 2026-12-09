"""Keycloak admin adapter used only by the platform process."""
from backend.platform.infrastructure.oidc_admin.client import (
    AdminNotConfigured, IdentityAdmin, IdentityExists, IdentityRejected, admin,
)

__all__ = ['AdminNotConfigured', 'IdentityAdmin', 'IdentityExists', 'IdentityRejected', 'admin']
