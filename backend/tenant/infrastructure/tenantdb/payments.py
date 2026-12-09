"""Record a payment against a closed TenantDB invoice. No platform import."""
from decimal import Decimal

from fastapi import HTTPException

from backend.shared import db
from backend.tenant.infrastructure.tenantdb.audit import record


def conflicts(existing, invoice_id, amount, method):
    return not (str(existing['invoice_id']) == str(invoice_id)
                and Decimal(existing['amount_usd']) == Decimal(amount)
                and existing['method'] == method)


def record_payment(ctx, month, payload):
    conn = ctx.connection
    invoice = db.one(conn, '''SELECT id, amount_usd FROM invoices
        WHERE tenant_id=%s AND month=%s''', (ctx.tenant_id, month))
    if not invoice:
        raise HTTPException(404, 'Invoice not found')
    if Decimal(payload.amount_usd) > Decimal(invoice['amount_usd']):
        raise HTTPException(422, 'Payment exceeds the invoice amount')
    existing = db.one(conn, '''SELECT id, invoice_id, amount_usd, method, status, recorded_at
        FROM invoice_payments WHERE tenant_id=%s AND idempotency_key=%s''',
                      (ctx.tenant_id, payload.idempotency_key))
    if existing:
        if conflicts(existing, invoice['id'], payload.amount_usd, payload.method):
            raise HTTPException(409, 'Idempotency key reused')
        return existing
    row = db.one(conn, '''INSERT INTO invoice_payments
        (tenant_id, invoice_id, idempotency_key, amount_usd, method, external_reference, recorded_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        RETURNING id, invoice_id, amount_usd, method, status, recorded_at''',
                 (ctx.tenant_id, invoice['id'], payload.idempotency_key, payload.amount_usd,
                  payload.method, payload.external_reference, ctx.subject))
    record(ctx, 'invoice.payment', row['id'], {'month': month, 'method': payload.method})
    return row
