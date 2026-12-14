"""Offline checks for delegated site grants and platform role gates."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fastapi import HTTPException
from backend.platform.api.v1 import accounts as platform_accounts
from backend.tenant.api.v1 import members as tenants
from backend.tenant.api.v1.dependencies import TenantContext

a=UUID('11111111-1111-4111-8111-111111111111')
own=UUID('20000000-0000-4000-8000-000000000001')
foreign=UUID('20000000-0000-4000-8000-000000000003')
context=TenantContext(SimpleNamespace(),'11111111-1111-4111-8111-111111111111','manager','manager')
with patch.object(tenants.db,'all_rows',return_value=[{'site_id':own}]):
    for scope in ([foreign],[]):
        try:
            tenants.create_account(tenants.AccountInput(username='ada', email='ada@example.com',
                                                        role='viewer', site_ids=scope), context)
        except HTTPException as exc:
            assert exc.status_code==403
        except ValueError:
            assert not scope  # empty scopes rejected by Pydantic
        else:
            raise AssertionError('Manager delegated outside the assigned site')

try:
    platform_accounts.create_account(
        platform_accounts.AccountInput(username='ada', email='ada@example.com'),
        None, 'operator', (object(), 2, {'sub': 'caller'}))
except HTTPException as exc:
    assert exc.status_code==403
else:raise AssertionError('Platform Operator created another Operator')
print('Manager site delegation and Platform Operator restrictions: PASS')
