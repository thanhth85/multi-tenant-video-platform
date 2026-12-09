"""Response shapes for OpenAPI. Attached by the exporter, not by response_model.

Runtime JSON still uses FastAPI's encoder, so Decimal money from PostgreSQL stays
a JSON number. Fields that the handlers already stringify stay strings here.
"""
from pydantic import BaseModel, ConfigDict


class Doc(BaseModel):
    model_config = ConfigDict(extra='forbid')


class PlatformConfig(Doc):
    issuer: str
    client_id: str
    audience: str


class TenantConfig(PlatformConfig):
    whep_base: str


class Membership(Doc):
    tenant_id: str
    slug: str
    role: str


class PlatformMe(Doc):
    subject: str
    platform_role: str
    tenants: list[Membership]


class TenantMe(Doc):
    subject: str
    tenants: list[Membership]


class PlatformTenant(Doc):
    id: str
    slug: str
    created_at: str
    plan_code: str
    plan_version: int
    camera_limit: int
    monthly_usd: float
    registered: int
    online: int
    offline: int
    reconnecting: int
    unknown: int
    status: str
    measured_at: str | None = None


class RegistrationPoint(Doc):
    day: str
    registered: int


class PlanCount(Doc):
    code: str
    tenants: int


class PlatformOverview(Doc):
    as_of: str
    tenant_count: int
    new_tenants: int
    registered: int
    online: int
    offline: int
    reconnecting: int
    unknown: int
    registrations: list[RegistrationPoint]
    plans: list[PlanCount]
    attention: list[PlatformTenant]


class PlatformTenantPage(Doc):
    as_of: str
    total: int
    tenants: list[PlatformTenant]


class OperatorCreated(Doc):
    subject: str
    role: int


class OperatorRow(Doc):
    subject: str
    tenant_ids: list[str]


class OperatorList(Doc):
    operators: list[OperatorRow]


class Assigned(Doc):
    assigned: bool


class Deleted(Doc):
    deleted: bool


class TenantAccepted(Doc):
    id: str
    slug: str
    operation_id: str
    status: str


class SiteManagerAccepted(Doc):
    site_id: str
    operation_id: str
    status: str


class OperationStatus(Doc):
    id: str
    tenant_id: str
    site_id: str | None = None
    kind: str
    status: str
    attempts: int
    last_error: str | None = None
    updated_at: str


class PlanRecord(Doc):
    code: str
    version: int
    camera_limit: int
    max_retention_days: int
    hot_included_tb: float
    monthly_usd: float


class PlanList(Doc):
    plans: list[PlanRecord]


class SubscriptionAccepted(Doc):
    tenant_id: str
    operation_id: str
    plan_code: str
    plan_version: int
    status: str


class IdentityCreated(Doc):
    subject: str
    username: str


class PlanPublic(Doc):
    code: str
    version: int
    camera_limit: int
    max_retention_days: int | None = None
    hot_included_tb: float | None = None
    monthly_usd: float | None = None


class Summary(Doc):
    tenant_id: str
    role: str
    plan: PlanPublic
    camera_count: int
    camera_remaining: int


class SiteHealth(Doc):
    site_id: str | None = None
    site_name: str
    registered: int
    online: int
    offline: int
    reconnecting: int
    unknown: int


class HealthSummary(Doc):
    as_of: str
    registered: int
    online: int
    offline: int
    reconnecting: int
    unknown: int
    sites: list[SiteHealth]


class TenantSubscription(Doc):
    plan: PlanRecord


class Camera(Doc):
    id: str
    name: str
    stream_path: str
    target_fps: int
    width: int
    height: int
    site_id: str | None = None
    config_revision: int
    has_source: bool
    status: str


class CameraPage(Doc):
    total: int
    cameras: list[Camera]


class CameraEvent(Doc):
    id: int
    status: str
    detail: str
    occurred_at: str


class CameraEvents(Doc):
    events: list[CameraEvent]


class CameraRegistered(Doc):
    id: str
    stream_path: str
    status: str
    note: str


class CameraUpdated(Doc):
    updated: bool
    stream_path: str
    note: str


class PublisherCredential(Doc):
    username: str
    password: str
    stream_path: str


class Member(Doc):
    subject: str
    role: str
    site_ids: list[str]


class MemberList(Doc):
    members: list[Member]


class MemberSaved(Doc):
    subject: str
    role: str
    site_ids: list[str]


class Site(Doc):
    id: str
    name: str


class SiteList(Doc):
    sites: list[Site]


class GatewayEnrolled(Doc):
    gateway_id: str
    site_id: str
    secret: str
    note: str


class PolicyDocument(Doc):
    tenant_id: str | None = None
    version: int | None = None
    record_mode: str | None = None
    retention_days: int | None = None
    created_by: str | None = None
    created_at: str | None = None


class EstimateAssumptions(Doc):
    cameras: int
    bitrate_mbps: str
    retention_days: int
    record_mode: str
    event_duty_cycle: str
    archive_tb: str
    egress_tb: str


class EstimateResult(Doc):
    hot_tb: str
    hot_overage_tb: str
    monthly_usd_estimate: str
    assumptions: EstimateAssumptions


class UsageEvent(Doc):
    event_key: str
    occurred_at: str
    hot_delta_bytes: int
    archive_delta_bytes: int
    egress_bytes: int
    policy_version: int


class Usage(Doc):
    hot_bytes: int
    archive_bytes: int
    hot_included_bytes: int
    hot_overage_bytes: int
    storage_quota_mode: str
    events: list[UsageEvent]


class InvoicePreview(Doc):
    month: str
    plan_code: str
    plan_version: int
    hot_overage_tb_month: str
    archive_tb_month: str
    egress_tb: str
    monthly_usd_preview: str
    provisional: bool


class InvoiceSnapshot(Doc):
    month: str | None = None
    plan_code: str | None = None
    plan_version: int | None = None
    monthly_usd_preview: str | None = None
    provisional: bool | None = None


class Invoice(Doc):
    id: str
    month: str
    amount_usd: float
    snapshot: InvoiceSnapshot
    closed_at: str


class InvoiceList(Doc):
    invoices: list[Invoice]


class PaymentRecorded(Doc):
    id: str
    invoice_id: str
    amount_usd: float
    method: str
    status: str
    recorded_at: str


class Recording(Doc):
    id: str
    camera_id: str
    starts_at: str
    ends_at: str
    size_bytes: int
    sha256: str
    policy_version: int
    retention_until: str
    legal_hold: bool
    state: str


class RecordingList(Doc):
    recordings: list[Recording]


class LegalHold(Doc):
    id: str
    legal_hold: bool


class RecordingEvent(Doc):
    id: str
    tenant_id: str
    camera_id: str
    starts_at: str
    ends_at: str
    kind: str
    created_by: str


class Alert(Doc):
    id: int
    camera_id: str | None = None
    kind: str
    detail: str
    occurred_at: str
    acknowledged_at: str | None = None


class AlertList(Doc):
    alerts: list[Alert]


class AlertAcknowledged(Doc):
    id: int
    acknowledged_at: str


class AuditEvent(Doc):
    id: int
    actor: str
    action: str
    target: str
    detail: dict[str, str | int | float | bool | None]
    occurred_at: str


class AuditList(Doc):
    events: list[AuditEvent]


class RouteGrant(Doc):
    whep_url: str
    token: str
    expires_in_seconds: int


class RouteRevoked(Doc):
    camera_id: str
    revoked_at: str


class ReconciliationFinding(Doc):
    id: int
    kind: str
    expected_bytes: int
    actual_bytes: int
    detail: str
    found_on: str
    found_at: str


class ReconciliationList(Doc):
    findings: list[ReconciliationFinding]


CATALOG = {
    ('GET', '/api/v1/platform/config'): PlatformConfig,
    ('GET', '/api/v1/platform/me'): PlatformMe,
    ('GET', '/api/v1/platform/overview'): PlatformOverview,
    ('GET', '/api/v1/platform/tenants'): PlatformTenantPage,
    ('POST', '/api/v1/platform/operators'): OperatorCreated,
    ('GET', '/api/v1/platform/operators'): OperatorList,
    ('PUT', '/api/v1/platform/operators/{subject}/tenants/{tenant_id}'): Assigned,
    ('DELETE', '/api/v1/platform/operators/{subject}/tenants/{tenant_id}'): Deleted,
    ('POST', '/api/v1/platform/tenants'): TenantAccepted,
    ('POST', '/api/v1/platform/tenants/{tenant_id}/site-managers'): SiteManagerAccepted,
    ('GET', '/api/v1/platform/operations/{operation_id}'): OperationStatus,
    ('GET', '/api/v1/platform/plans'): PlanList,
    ('PUT', '/api/v1/platform/tenants/{tenant_id}/subscription'): SubscriptionAccepted,
    ('POST', '/api/v1/platform/identities'): IdentityCreated,
    ('GET', '/api/v1/tenant/config'): TenantConfig,
    ('GET', '/api/v1/tenant/me'): TenantMe,
    ('GET', '/api/v1/tenants/{tenant_id}/summary'): Summary,
    ('GET', '/api/v1/tenants/{tenant_id}/health-summary'): HealthSummary,
    ('GET', '/api/v1/tenants/{tenant_id}/subscription'): TenantSubscription,
    ('GET', '/api/v1/tenants/{tenant_id}/cameras'): CameraPage,
    ('GET', '/api/v1/tenants/{tenant_id}/cameras/{camera_id}/events'): CameraEvents,
    ('POST', '/api/v1/tenants/{tenant_id}/cameras'): CameraRegistered,
    ('PUT', '/api/v1/tenants/{tenant_id}/cameras/{camera_id}'): CameraUpdated,
    ('DELETE', '/api/v1/tenants/{tenant_id}/cameras/{camera_id}'): Deleted,
    ('POST', '/api/v1/tenants/{tenant_id}/cameras/{camera_id}/publisher-credential'): PublisherCredential,
    ('GET', '/api/v1/tenants/{tenant_id}/members'): MemberList,
    ('PUT', '/api/v1/tenants/{tenant_id}/members'): MemberSaved,
    ('DELETE', '/api/v1/tenants/{tenant_id}/members/{subject}'): Deleted,
    ('GET', '/api/v1/tenants/{tenant_id}/sites'): SiteList,
    ('POST', '/api/v1/tenants/{tenant_id}/sites/{site_id}/gateways'): GatewayEnrolled,
    ('GET', '/api/v1/plans'): PlanList,
    ('GET', '/api/v1/tenants/{tenant_id}/policy'): PolicyDocument,
    ('PUT', '/api/v1/tenants/{tenant_id}/policy'): PolicyDocument,
    ('POST', '/api/v1/tenants/{tenant_id}/simulate'): EstimateResult,
    ('GET', '/api/v1/tenants/{tenant_id}/usage'): Usage,
    ('GET', '/api/v1/tenants/{tenant_id}/invoice-preview'): InvoicePreview,
    ('GET', '/api/v1/tenants/{tenant_id}/recordings'): RecordingList,
    ('PUT', '/api/v1/tenants/{tenant_id}/recordings/{recording_id}/legal-hold'): LegalHold,
    ('POST', '/api/v1/tenants/{tenant_id}/recording-events'): RecordingEvent,
    ('GET', '/api/v1/tenants/{tenant_id}/alerts'): AlertList,
    ('POST', '/api/v1/tenants/{tenant_id}/alerts/{alert_id}/acknowledge'): AlertAcknowledged,
    ('GET', '/api/v1/tenants/{tenant_id}/invoices'): InvoiceList,
    ('POST', '/api/v1/tenants/{tenant_id}/invoices/{month}/close'): Invoice,
    ('POST', '/api/v1/tenants/{tenant_id}/invoices/{month}/payments'): PaymentRecorded,
    ('GET', '/api/v1/tenants/{tenant_id}/audit'): AuditList,
    ('GET', '/api/v1/tenants/{tenant_id}/cameras/{camera_id}/route'): RouteGrant,
    ('POST', '/api/v1/tenants/{tenant_id}/cameras/{camera_id}/route/revoke'): RouteRevoked,
    ('GET', '/api/v1/tenants/{tenant_id}/reconciliation'): ReconciliationList,
}

BINARY = {('GET', '/api/v1/tenants/{tenant_id}/recordings/{recording_id}/content')}

ALIASES = {
    ('GET', '/api/v1/platform/plans'): 'listPlatformPlans',
    ('PUT', '/api/v1/platform/tenants/{tenant_id}/subscription'): 'changePlatformSubscription',
    ('POST', '/api/v1/platform/identities'): 'createPlatformIdentity',
    ('GET', '/api/v1/tenants/{tenant_id}/reconciliation'): 'listReconciliationFindings',
    ('POST', '/api/v1/tenants/{tenant_id}/invoices/{month}/payments'): 'recordInvoicePayment',
    ('POST', '/api/v1/tenants/{tenant_id}/cameras/{camera_id}/route/revoke'): 'revokeCameraRoute',
}
