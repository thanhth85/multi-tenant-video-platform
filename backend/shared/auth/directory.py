"""Resolve a Keycloak username to the subject id stored in the databases."""
import os

import httpx


class DirectoryUnavailable(Exception):
    pass


class LoginNotFound(Exception):
    pass


def list_logins():
    base = os.environ.get('OIDC_ADMIN_BASE_URL', '').rstrip('/')
    realm = os.environ.get('OIDC_ADMIN_REALM', '')
    user = os.environ.get('OIDC_ADMIN_USERNAME', '')
    password = os.environ.get('OIDC_ADMIN_PASSWORD', '')
    if not all((base, realm, user, password)):
        raise DirectoryUnavailable()
    token = httpx.post(
        f'{base}/realms/master/protocol/openid-connect/token',
        data={'grant_type': 'password', 'client_id': 'admin-cli',
              'username': user, 'password': password},
        timeout=8)
    if token.status_code != 200 or not token.json().get('access_token'):
        raise DirectoryUnavailable()
    listed = httpx.get(
        f'{base}/admin/realms/{realm}/users',
        params={'max': 200},
        headers={'Authorization': f'Bearer {token.json()["access_token"]}'},
        timeout=8)
    if listed.status_code != 200:
        raise DirectoryUnavailable()
    logins = [{'username': row['username'], 'subject': row['id']}
              for row in listed.json() if row.get('username') and row.get('id')]
    logins.sort(key=lambda row: row['username'])
    return logins


def subject_for_username(username, logins):
    matches = [row['subject'] for row in logins if row['username'] == username]
    if len(matches) != 1:
        raise LoginNotFound(username)
    return matches[0]
