"""Console DTOs, role boundaries and aggregate arithmetic without PostgreSQL."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fastapi import HTTPException
from backend.tenant.api.v1 import cameras
from backend.platform.api.v1 import platform
from backend.tenant.api.v1.dependencies import TenantContext
from backend.tenant.infrastructure.tenantdb.health import tenant_summary

TENANT='11111111-1111-4111-8111-111111111111'
plan={'code':'standard','version':1,'camera_limit':1000,'max_retention_days':30,
      'hot_included_tb':10,'monthly_usd':4000}
connection=SimpleNamespace(execute=lambda *args:None)
with patch.object(cameras,'get_plan',return_value=plan),\
     patch.object(cameras.db,'one',return_value={'count':5}):
    viewer=cameras.summary(TenantContext(connection,TENANT,'viewer-sub','viewer'))
    assert viewer['plan']=={'code':'standard','version':1,'camera_limit':1000}
    admin=cameras.summary(TenantContext(connection,TENANT,'admin-sub','manager'))
    assert admin['plan']['monthly_usd']==4000
    assert cameras.subscription(TenantContext(connection,TENANT,'admin-sub','manager'))['plan']==plan
    try:cameras.subscription(TenantContext(connection,TENANT,'viewer-sub','viewer'))
    except HTTPException as exc:assert exc.status_code==403
    else:raise AssertionError('Viewer accessed plan price')
try:cameras.health_summary(TenantContext(connection,TENANT,'billing-sub','billing'))
except HTTPException as exc:assert exc.status_code==403
else:raise AssertionError('Billing user accessed camera health')

site_rows=[{'site_id':None,'site_name':'Unassigned','registered':4,'online':3,
            'offline':0,'reconnecting':0,'unknown':1},
           {'site_id':'site','site_name':'Demo site','registered':1,'online':0,
            'offline':1,'reconnecting':0,'unknown':0}]
with patch('backend.tenant.infrastructure.tenantdb.health.db.all_rows',return_value=site_rows):
    result=tenant_summary(connection,TENANT)
    assert (result['registered'],result['online'],result['offline'],result['unknown'])==(5,3,1,1)

@contextmanager
def transaction(**_kwargs):yield connection
with patch.object(platform.db,'transaction',transaction),\
     patch.object(platform.db,'one',return_value={'role':None}):
    try:next(platform.platform_context({'sub':'bob'}))
    except HTTPException as exc:assert exc.status_code==403
    else:raise AssertionError('Tenant identity accessed platform reporting')

rows=[{'id':'a','slug':'demo-a','created_at':datetime.now(timezone.utc),'plan_code':'standard',
       'plan_version':1,'camera_limit':1000,'monthly_usd':4000,'registered':5,'online':3,
       'offline':1,'reconnecting':0,'unknown':1},
      {'id':'b','slug':'demo-b','created_at':datetime.now(timezone.utc),'plan_code':'business',
       'plan_version':1,'camera_limit':3000,'monthly_usd':10000,'registered':0,'online':0,
       'offline':0,'reconnecting':0,'unknown':0}]
with patch.object(platform.db,'all_rows',return_value=rows):
    report=platform.overview(days=30,context=(connection,1))
    assert report['tenant_count']==2 and report['registered']==5 and report['online']==3
    assert sum(day['registered'] for day in report['registrations'])==2
    assert platform.tenants(q='demo-a',limit=25,offset=0,context=(connection,1))['total']==1
print('Console role redaction, health arithmetic and platform report: PASS')
