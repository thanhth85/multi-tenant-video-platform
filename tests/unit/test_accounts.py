"""Offline checks for console URL, login wording and notice colors."""
from contextlib import contextmanager
from pathlib import Path
import re
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fastapi import HTTPException

from backend.platform.api.v1 import accounts
from backend.shared.auth.accounts import AccountRejected
from backend.tenant.api.v1 import session

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def noop_transaction(*_args, **_kwargs):
    yield object()


def expect_login(call, status, snippet):
    try:
        call()
    except HTTPException as exc:
        assert exc.status_code == status, exc.detail
        assert snippet in str(exc.detail), exc.detail
    else:
        raise AssertionError(snippet)


assert accounts.console_url('http://127.0.0.1:5173', 'demo-a') == 'http://127.0.0.1:5173/t/demo-a'
assert accounts.console_url('http://127.0.0.1:5173/', 'demo-a') == 'http://127.0.0.1:5173/t/demo-a'
assert accounts.console_url('https://{slug}.example.com', 'demo-a') == 'https://demo-a.example.com'

with patch.object(accounts.db, 'transaction', noop_transaction), \
        patch.object(accounts.db, 'all_rows', return_value=[]):
    expect_login(lambda: accounts.login(accounts.LoginInput(login='viewer', password='secret')),
                 401, 'Tenant Console')

with patch.object(session.db, 'transaction', noop_transaction), \
        patch.object(session.db, 'all_rows', return_value=[]):
    expect_login(lambda: session.login(session.LoginInput(login='platform', password='secret')),
                 401, 'Platform Console')

inactive = [{'subject': 'u', 'username': 'platform', 'email': 'platform@example.com', 'status': 2}]
with patch.object(accounts.db, 'transaction', noop_transaction), \
        patch.object(accounts.db, 'all_rows', return_value=inactive):
    expect_login(lambda: accounts.login(accounts.LoginInput(login='platform', password='secret')),
                 403, 'cannot sign in')

active = [{'subject': 'cccccccc-cccc-4ccc-8ccc-cccccccccccc', 'username': 'platform',
           'email': 'platform@example.com', 'status': 1}]
with patch.object(accounts.db, 'transaction', noop_transaction), \
        patch.object(accounts.db, 'all_rows', return_value=active), \
        patch.object(accounts, 'password_grant', side_effect=AccountRejected('credentials')):
    expect_login(lambda: accounts.login(accounts.LoginInput(login='platform', password='wrong')),
                 401, 'does not match')

notice = (ROOT / 'frontend/src/shared/ui/Notice.tsx').read_text()
styles = (ROOT / 'frontend/src/styles.css').read_text()
body = notice[notice.index('export function noticeTone'):notice.index('function splitNotice')]
rules = re.findall(r"/(.+)/\.test\(text\)\)\s*return '(\w+)'", body)
assert [name for _, name in rules] == ['error', 'warning', 'success']
for kind in ('error', 'warning', 'success', 'info'):
    assert f'.notice-{kind}{{' in styles.replace(' ', '')


def tone(message):
    text = message.lower()
    for pattern, name in rules:
        if re.search(pattern, text):
            return name
    return 'info'


assert tone('That password does not match this username.') == 'error'
assert tone('No platform account uses that username or email.') == 'error'
assert tone('This account is inactive, blocked, or deleted, so it cannot sign in.') == 'error'
assert tone('Tick at least one site this person can open.') == 'error'
assert tone('Account ada is ready. Copy the password now.') == 'warning'
assert tone('Saved.') == 'success'
assert tone('Signing in.') == 'info'
assert '[request ([0-9a-fA-F]+)]' in notice.replace('\\', '')
print('Account login wording, console URL and notice colors: PASS')
