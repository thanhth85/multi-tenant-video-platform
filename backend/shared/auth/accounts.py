"""Keycloak account commands. Passwords stay in Keycloak and are never logged."""
import os
import secrets
import smtplib
from email.message import EmailMessage

import httpx


class AccountUnavailable(Exception):
    pass


class AccountExists(Exception):
    pass


class AccountRejected(Exception):
    pass


def _admin():
    base = os.environ.get('OIDC_ADMIN_BASE_URL', '').rstrip('/')
    realm = os.environ.get('OIDC_ADMIN_REALM', '')
    user = os.environ.get('OIDC_ADMIN_USERNAME', '')
    password = os.environ.get('OIDC_ADMIN_PASSWORD', '')
    if not all((base, realm, user, password)):
        raise AccountUnavailable()
    token = httpx.post(
        f'{base}/realms/master/protocol/openid-connect/token',
        data={'grant_type': 'password', 'client_id': 'admin-cli',
              'username': user, 'password': password},
        timeout=8)
    access = token.json().get('access_token') if token.status_code == 200 else ''
    if not access:
        raise AccountUnavailable()
    return base, realm, access


def create_user(username, email, password, console):
    base, realm, access = _admin()
    body = {'username': username, 'enabled': True, 'email': email, 'emailVerified': True,
            'firstName': username, 'lastName': 'User',
            'attributes': {'console': [console]},
            'credentials': [{'type': 'password', 'value': password, 'temporary': False}]}
    created = httpx.post(
        f'{base}/admin/realms/{realm}/users', json=body,
        headers={'Authorization': f'Bearer {access}'}, timeout=8)
    if created.status_code == 409:
        raise AccountExists()
    if created.status_code not in (201, 204):
        raise AccountRejected('create')
    subject = (created.headers.get('location') or '').rstrip('/').split('/')[-1]
    if not subject:
        raise AccountRejected('subject')
    return subject


def delete_user(subject):
    base, realm, access = _admin()
    removed = httpx.delete(
        f'{base}/admin/realms/{realm}/users/{subject}',
        headers={'Authorization': f'Bearer {access}'}, timeout=8)
    if removed.status_code not in (204, 404):
        raise AccountRejected('delete')


def set_enabled(subject, enabled):
    base, realm, access = _admin()
    headers = {'Authorization': f'Bearer {access}'}
    current = httpx.get(f'{base}/admin/realms/{realm}/users/{subject}', headers=headers, timeout=8)
    if current.status_code != 200:
        raise AccountRejected('user')
    body = current.json()
    body['enabled'] = bool(enabled)
    body.pop('credentials', None)
    saved = httpx.put(f'{base}/admin/realms/{realm}/users/{subject}',
                      headers=headers, json=body, timeout=8)
    if saved.status_code not in (200, 204):
        raise AccountRejected('enabled')


def password_grant(client_id, username, password):
    base = os.environ.get('OIDC_ADMIN_BASE_URL', '').rstrip('/')
    realm = os.environ.get('OIDC_ADMIN_REALM', '')
    if not all((base, realm, client_id)):
        raise AccountUnavailable()
    response = httpx.post(
        f'{base}/realms/{realm}/protocol/openid-connect/token',
        data={'grant_type': 'password', 'client_id': client_id, 'scope': 'openid',
              'username': username, 'password': password},
        timeout=8)
    body = response.json() if response.status_code == 200 else {}
    if not body.get('access_token'):
        raise AccountRejected('credentials')
    return {'access_token': body['access_token'],
            'refresh_token': body.get('refresh_token') or '',
            'expires_in': body.get('expires_in') or 300}


def deliver_password(email, username, password, console):
    host = os.environ.get('SMTP_HOST', '').strip()
    if not host or not email:
        return False
    message = EmailMessage()
    message['Subject'] = f'{console} console password'
    message['From'] = os.environ.get('SMTP_FROM', 'console@localhost')
    message['To'] = email
    message.set_content(
        f'A {console} console account was created for {username}.\n\nPassword: {password}\n')
    port = int(os.environ.get('SMTP_PORT', '587'))
    with smtplib.SMTP(host, port, timeout=8) as smtp:
        if os.environ.get('SMTP_STARTTLS', '1') != '0':
            smtp.starttls()
        user = os.environ.get('SMTP_USERNAME', '')
        secret = os.environ.get('SMTP_PASSWORD', '')
        if user:
            smtp.login(user, secret)
        smtp.send_message(message)
    return True


def issue_password():
    return secrets.token_urlsafe(12)


def abandon(subject):
    try:
        delete_user(subject)
    except (AccountUnavailable, AccountRejected):
        try:
            set_enabled(subject, False)
        except (AccountUnavailable, AccountRejected):
            return
