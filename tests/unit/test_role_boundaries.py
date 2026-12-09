"""Offline checks for delegated site grants and platform role gates."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fastapi import HTTPException
from backend.platform.api.v1 import platform
from backend.tenant.api.v1 import members as tenants
from backend.tenant.api.v1.dependencies import TenantContext

a=UUID('11111111-1111-4111-8111-111111111111')
own=UUID('20000000-0000-4000-8000-000000000001')
foreign=UUID('20000000-0000-4000-8000-000000000003')
context=TenantContext(SimpleNamespace(),'11111111-1111-4111-8111-111111111111','manager','manager')
with patch.object(tenants.db,'all_rows',return_value=[{'site_id':own}]):
    for scope in ([foreign],[]):
        try:
            tenants.put_member(tenants.MemberInput(subject='someone',role='viewer',site_ids=scope),
                               context)
        except HTTPException as exc:
            assert exc.status_code==403
        except ValueError:
            assert not scope  # empty scopes rejected by Pydantic
        else:
            raise AssertionError('Manager delegated outside the assigned site')

try:
    platform.create_operator(platform.OperatorInput(subject='someone'),context=(object(),2))
except HTTPException as exc:
    assert exc.status_code==403
else:raise AssertionError('Platform Operator created another Operator')
with patch.object(platform.db,'one',return_value={'subject':'new','role':2}):
    result=platform.create_operator(platform.OperatorInput(subject='new'),context=(object(),1))
    assert result['role']==2
print('Manager site delegation and Platform Operator restrictions: PASS')
