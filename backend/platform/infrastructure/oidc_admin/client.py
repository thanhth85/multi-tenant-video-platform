"""Create a Keycloak login from the platform process.

Admin credentials come from the server environment (MTVP_ENV_FILE in stage and
product). This adapter never writes TenantDB and never stores the password.
"""
import os

import httpx


class AdminNotConfigured(Exception):
    pass


class IdentityExists(Exception):
    pass


class IdentityRejected(Exception):
    pass


class HttpxTransport:
    def post(self, url, data=None, json=None, headers=None):
        return httpx.post(url, data=data, json=json, headers=headers, timeout=8)


class IdentityAdmin:
    def __init__(self, transport):
        self.transport = transport

    def create_login(self, username, email, temporary_password):
        base = os.environ.get('OIDC_ADMIN_BASE_URL', '').rstrip('/')
        realm = os.environ.get('OIDC_ADMIN_REALM', '')
        admin_user = os.environ.get('OIDC_ADMIN_USERNAME', '')
        admin_password = os.environ.get('OIDC_ADMIN_PASSWORD', '')
        if not all((base, realm, admin_user, admin_password)):
            raise AdminNotConfigured()
        token = self.transport.post(
            f'{base}/realms/master/protocol/openid-connect/token',
            data={'grant_type': 'password', 'client_id': 'admin-cli',
                  'username': admin_user, 'password': admin_password})
        if getattr(token, 'status_code', 0) != 200:
            raise IdentityRejected('token')
        access = token.json().get('access_token')
        if not access:
            raise IdentityRejected('token')
        body = {'username': username, 'enabled': True,
                'credentials': [{'type': 'password', 'value': temporary_password, 'temporary': True}]}
        if email:
            body['email'] = email
        created = self.transport.post(
            f'{base}/admin/realms/{realm}/users',
            json=body, headers={'Authorization': f'Bearer {access}'})
        if getattr(created, 'status_code', 0) == 409:
            raise IdentityExists()
        if getattr(created, 'status_code', 0) not in (201, 204):
            raise IdentityRejected('create')
        location = ''
        headers = getattr(created, 'headers', {}) or {}
        location = headers.get('location') or headers.get('Location') or ''
        subject = location.rstrip('/').split('/')[-1]
        if not subject:
            raise IdentityRejected('subject')
        return {'subject': subject, 'username': username}


admin = IdentityAdmin(HttpxTransport())
