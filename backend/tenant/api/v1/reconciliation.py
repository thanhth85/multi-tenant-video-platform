"""Manager view of TenantDB reconciliation findings. Platform API cannot read these rows."""
from fastapi import APIRouter, Depends

from backend.shared import db
from backend.tenant.api.v1.dependencies import (
    TenantContext, require_full_tenant_scope, require_role, tenant_context,
)

router = APIRouter()


@router.get('/api/v1/tenants/{tenant_id}/reconciliation')
def findings(ctx: TenantContext = Depends(tenant_context)):
    require_role(ctx, 'manager')
    require_full_tenant_scope(ctx)
    return {'findings': db.all_rows(ctx.connection, '''SELECT id, kind, expected_bytes, actual_bytes,
        detail, found_on, found_at FROM reconciliation_findings
        WHERE tenant_id=%s ORDER BY found_on DESC, kind LIMIT 100''', (ctx.tenant_id,))}
