"""Immutable invoice snapshot; replay uses a plan snapshot and ledger cutoff."""
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import Field
from backend.shared import db
from backend.shared.contracts.base import InputModel
from backend.tenant.infrastructure.tenantdb.audit import record
from backend.tenant.infrastructure.tenantdb.payments import record_payment
from backend.tenant.domain.pricing import month_bounds, replay_invoice
from backend.tenant.api.v1.dependencies import TenantContext, tenant_context, require_role, require_full_tenant_scope
from backend.tenant.infrastructure.tenantdb.registry import get_plan

class PaymentInput(InputModel):
    amount_usd: Decimal = Field(ge=0)
    method: Literal['ledger', 'external']
    external_reference: str = Field(default='', max_length=200)
    idempotency_key: str = Field(min_length=8, max_length=120)

router=APIRouter()

@router.get('/api/v1/tenants/{tenant_id}/invoices')
def invoices(ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','billing')
    require_full_tenant_scope(ctx)
    return {'invoices':db.all_rows(ctx.connection,'''SELECT id,month,amount_usd,snapshot,closed_at
        FROM invoices WHERE tenant_id=%s ORDER BY month DESC LIMIT 24''',(ctx.tenant_id,))}

@router.post('/api/v1/tenants/{tenant_id}/invoices/{month}/close')
def close(month:str,ctx:TenantContext=Depends(tenant_context)):
    require_role(ctx,'manager','billing')
    require_full_tenant_scope(ctx)
    try:start,end=month_bounds(month)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc
    from datetime import datetime,timezone
    if end>datetime.now(timezone.utc):raise HTTPException(409,'Close only finished UTC months')
    conn=ctx.connection
    conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(f'invoice:{ctx.tenant_id}:{month}',))
    prior=db.one(conn,'SELECT id,month,amount_usd,snapshot,closed_at FROM invoices WHERE tenant_id=%s AND month=%s',
                 (ctx.tenant_id,month))
    if prior:return prior
    # The plan is snapshotted. Plan changes require an effective-dated entitlement model.
    events=db.all_rows(conn,'''SELECT * FROM usage_events WHERE tenant_id=%s AND occurred_at<%s
        ORDER BY occurred_at,id''',(ctx.tenant_id,end))
    snapshot=replay_invoice(get_plan(conn,ctx.tenant_id),month,events)
    # A production close requires a watermark so late events cannot silently change history.
    row=db.one(conn,'''INSERT INTO invoices(tenant_id,month,amount_usd,snapshot,closed_by)
        VALUES(%s,%s,%s,%s,%s) RETURNING id,month,amount_usd,snapshot,closed_at''',
        (ctx.tenant_id,month,snapshot['monthly_usd_preview'],Jsonb(snapshot),ctx.subject))
    record(ctx,'invoice.close',row['id'],{'month':month})
    return row

@router.post('/api/v1/tenants/{tenant_id}/invoices/{month}/payments', status_code=201)
def pay(month: str, payload: PaymentInput, ctx: TenantContext = Depends(tenant_context)):
    require_role(ctx, 'manager', 'billing')
    require_full_tenant_scope(ctx)
    if len(month) != 7:
        raise HTTPException(400, 'Invalid month')
    return record_payment(ctx, month, payload)
