import { request } from '../shared/api/client';

type Query = Record<string, string | number | boolean | null | undefined>;

function withQuery(path: string, query?: Query): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null) params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `${path}?${text}` : path;
}

export interface Alert {
  id: number;
  camera_id?: string | null;
  kind: string;
  detail: string;
  occurred_at: string;
  acknowledged_at?: string | null;
}

export interface AlertAcknowledged {
  id: number;
  acknowledged_at: string;
}

export interface AlertList {
  alerts: Alert[];
}

export interface AuditEvent {
  id: number;
  actor: string;
  action: string;
  target: string;
  detail: Record<string, string | number | boolean | null>;
  occurred_at: string;
}

export interface AuditList {
  events: AuditEvent[];
}

export interface Camera {
  id: string;
  name: string;
  stream_path: string;
  target_fps: number;
  width: number;
  height: number;
  site_id?: string | null;
  config_revision: number;
  has_source: boolean;
  status: string;
}

export interface CameraEvent {
  id: number;
  status: string;
  detail: string;
  occurred_at: string;
}

export interface CameraEvents {
  events: CameraEvent[];
}

export interface CameraInput {
  name: string;
  source_url: string;
  site_id: string;
  target_fps?: number;
  width?: number;
  height?: number;
}

export interface CameraPage {
  total: number;
  cameras: Camera[];
}

export interface CameraPatch {
  name?: string | null;
  source_url?: string | null;
  site_id?: string | null;
  target_fps?: number | null;
  width?: number | null;
  height?: number | null;
}

export interface CameraRegistered {
  id: string;
  stream_path: string;
  status: string;
  note: string;
}

export interface CameraUpdated {
  updated: boolean;
  stream_path: string;
  note: string;
}

export interface Deleted {
  deleted: boolean;
}

export interface EstimateAssumptions {
  cameras: number;
  bitrate_mbps: string;
  retention_days: number;
  record_mode: string;
  event_duty_cycle: string;
  archive_tb: string;
  egress_tb: string;
}

export interface EstimateInput {
  cameras: number;
  bitrate_mbps: number;
  retention_days: number;
  record_mode: string;
  event_duty_cycle?: number;
  archive_tb?: number;
  egress_tb?: number;
}

export interface EstimateResult {
  hot_tb: string;
  hot_overage_tb: string;
  monthly_usd_estimate: string;
  assumptions: EstimateAssumptions;
}

export interface GatewayEnrolled {
  gateway_id: string;
  site_id: string;
  secret: string;
  note: string;
}

export interface HTTPValidationError {
  detail?: ValidationError[];
}

export interface HealthSummary {
  as_of: string;
  registered: number;
  online: number;
  offline: number;
  reconnecting: number;
  unknown: number;
  sites: SiteHealth[];
}

export interface Invoice {
  id: string;
  month: string;
  amount_usd: number;
  snapshot: InvoiceSnapshot;
  closed_at: string;
}

export interface InvoiceList {
  invoices: Invoice[];
}

export interface InvoicePreview {
  month: string;
  plan_code: string;
  plan_version: number;
  hot_overage_tb_month: string;
  archive_tb_month: string;
  egress_tb: string;
  monthly_usd_preview: string;
  provisional: boolean;
}

export interface InvoiceSnapshot {
  month?: string | null;
  plan_code?: string | null;
  plan_version?: number | null;
  monthly_usd_preview?: string | null;
  provisional?: boolean | null;
}

export interface LegalHold {
  id: string;
  legal_hold: boolean;
}

export interface Member {
  subject: string;
  role: string;
  site_ids: string[];
}

export interface MemberInput {
  subject: string;
  role: string;
  site_ids: string[];
}

export interface MemberList {
  members: Member[];
}

export interface MemberSaved {
  subject: string;
  role: string;
  site_ids: string[];
}

export interface Membership {
  tenant_id: string;
  slug: string;
  role: string;
}

export interface PaymentInput {
  amount_usd: number | string;
  method: string;
  external_reference?: string;
  idempotency_key: string;
}

export interface PaymentRecorded {
  id: string;
  invoice_id: string;
  amount_usd: number;
  method: string;
  status: string;
  recorded_at: string;
}

export interface PlanList {
  plans: PlanRecord[];
}

export interface PlanPublic {
  code: string;
  version: number;
  camera_limit: number;
  max_retention_days?: number | null;
  hot_included_tb?: number | null;
  monthly_usd?: number | null;
}

export interface PlanRecord {
  code: string;
  version: number;
  camera_limit: number;
  max_retention_days: number;
  hot_included_tb: number;
  monthly_usd: number;
}

export interface PolicyDocument {
  tenant_id?: string | null;
  version?: number | null;
  record_mode?: string | null;
  retention_days?: number | null;
  created_by?: string | null;
  created_at?: string | null;
}

export interface PolicyInput {
  if_match_version: number;
  record_mode: string;
  retention_days: number;
}

export interface PublisherCredential {
  username: string;
  password: string;
  stream_path: string;
}

export interface ReconciliationFinding {
  id: number;
  kind: string;
  expected_bytes: number;
  actual_bytes: number;
  detail: string;
  found_on: string;
  found_at: string;
}

export interface ReconciliationList {
  findings: ReconciliationFinding[];
}

export interface Recording {
  id: string;
  camera_id: string;
  starts_at: string;
  ends_at: string;
  size_bytes: number;
  sha256: string;
  policy_version: number;
  retention_until: string;
  legal_hold: boolean;
  state: string;
}

export interface RecordingEvent {
  id: string;
  tenant_id: string;
  camera_id: string;
  starts_at: string;
  ends_at: string;
  kind: string;
  created_by: string;
}

export interface RecordingList {
  recordings: Recording[];
}

export interface RouteGrant {
  whep_url: string;
  token: string;
  expires_in_seconds: number;
}

export interface RouteRevoked {
  camera_id: string;
  revoked_at: string;
}

export interface Site {
  id: string;
  name: string;
}

export interface SiteHealth {
  site_id?: string | null;
  site_name: string;
  registered: number;
  online: number;
  offline: number;
  reconnecting: number;
  unknown: number;
}

export interface SiteList {
  sites: Site[];
}

export interface Summary {
  tenant_id: string;
  role: string;
  plan: PlanPublic;
  camera_count: number;
  camera_remaining: number;
}

export interface TenantConfig {
  issuer: string;
  client_id: string;
  audience: string;
  whep_base: string;
}

export interface TenantMe {
  subject: string;
  tenants: Membership[];
}

export interface TenantSubscription {
  plan: PlanRecord;
}

export interface Trigger {
  camera_id: string;
  starts_at: string;
  ends_at: string;
  kind: string;
}

export interface Usage {
  hot_bytes: number;
  archive_bytes: number;
  hot_included_bytes: number;
  hot_overage_bytes: number;
  storage_quota_mode: string;
  events: UsageEvent[];
}

export interface UsageEvent {
  event_key: string;
  occurred_at: string;
  hot_delta_bytes: number;
  archive_delta_bytes: number;
  egress_bytes: number;
  policy_version: number;
}

export interface ValidationError {
  loc: string | number[];
  msg: string;
  type: string;
}

export function getPlans(token: string, query?: Query): Promise<PlanList> {
  return request<PlanList>("tenant", withQuery(`/api/v1/plans`, query), token);
}

export function getTenantConfig(token: string, query?: Query): Promise<TenantConfig> {
  return request<TenantConfig>("tenant", withQuery(`/api/v1/tenant/config`, query), token);
}

export function getTenantMe(token: string, query?: Query): Promise<TenantMe> {
  return request<TenantMe>("tenant", withQuery(`/api/v1/tenant/me`, query), token);
}

export function getTenantsAlerts(token: string, tenantId: string, query?: Query): Promise<AlertList> {
  return request<AlertList>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/alerts`, query), token);
}

export function postTenantsAlertsAcknowledge(token: string, tenantId: string, alertId: string, query?: Query): Promise<AlertAcknowledged> {
  return request<AlertAcknowledged>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/alerts/${encodeURIComponent(alertId)}/acknowledge`, query), token, "POST");
}

export function getTenantsAudit(token: string, tenantId: string, query?: Query): Promise<AuditList> {
  return request<AuditList>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/audit`, query), token);
}

export function getTenantsCameras(token: string, tenantId: string, query?: Query): Promise<CameraPage> {
  return request<CameraPage>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/cameras`, query), token);
}

export function postTenantsCameras(token: string, tenantId: string, body: CameraInput, query?: Query): Promise<CameraRegistered> {
  return request<CameraRegistered>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/cameras`, query), token, "POST", body);
}

export function deleteTenantsCameras(token: string, tenantId: string, cameraId: string, query?: Query): Promise<Deleted> {
  return request<Deleted>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/cameras/${encodeURIComponent(cameraId)}`, query), token, "DELETE");
}

export function putTenantsCameras(token: string, tenantId: string, cameraId: string, body: CameraPatch, query?: Query): Promise<CameraUpdated> {
  return request<CameraUpdated>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/cameras/${encodeURIComponent(cameraId)}`, query), token, "PUT", body);
}

export function getTenantsCamerasEvents(token: string, tenantId: string, cameraId: string, query?: Query): Promise<CameraEvents> {
  return request<CameraEvents>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/cameras/${encodeURIComponent(cameraId)}/events`, query), token);
}

export function postTenantsCamerasPublisherCredential(token: string, tenantId: string, cameraId: string, query?: Query): Promise<PublisherCredential> {
  return request<PublisherCredential>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/cameras/${encodeURIComponent(cameraId)}/publisher-credential`, query), token, "POST");
}

export function getTenantsCamerasRoute(token: string, tenantId: string, cameraId: string, query?: Query): Promise<RouteGrant> {
  return request<RouteGrant>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/cameras/${encodeURIComponent(cameraId)}/route`, query), token);
}

export function revokeCameraRoute(token: string, tenantId: string, cameraId: string, query?: Query): Promise<RouteRevoked> {
  return request<RouteRevoked>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/cameras/${encodeURIComponent(cameraId)}/route/revoke`, query), token, "POST");
}

export function getTenantsHealthSummary(token: string, tenantId: string, query?: Query): Promise<HealthSummary> {
  return request<HealthSummary>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/health-summary`, query), token);
}

export function getTenantsInvoicePreview(token: string, tenantId: string, query?: Query): Promise<InvoicePreview> {
  return request<InvoicePreview>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/invoice-preview`, query), token);
}

export function getTenantsInvoices(token: string, tenantId: string, query?: Query): Promise<InvoiceList> {
  return request<InvoiceList>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/invoices`, query), token);
}

export function postTenantsInvoicesClose(token: string, tenantId: string, month: string, query?: Query): Promise<Invoice> {
  return request<Invoice>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/invoices/${encodeURIComponent(month)}/close`, query), token, "POST");
}

export function recordInvoicePayment(token: string, tenantId: string, month: string, body: PaymentInput, query?: Query): Promise<PaymentRecorded> {
  return request<PaymentRecorded>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/invoices/${encodeURIComponent(month)}/payments`, query), token, "POST", body);
}

export function getTenantsMembers(token: string, tenantId: string, query?: Query): Promise<MemberList> {
  return request<MemberList>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/members`, query), token);
}

export function putTenantsMembers(token: string, tenantId: string, body: MemberInput, query?: Query): Promise<MemberSaved> {
  return request<MemberSaved>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/members`, query), token, "PUT", body);
}

export function deleteTenantsMembers(token: string, tenantId: string, subject: string, query?: Query): Promise<Deleted> {
  return request<Deleted>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/members/${encodeURIComponent(subject)}`, query), token, "DELETE");
}

export function getTenantsPolicy(token: string, tenantId: string, query?: Query): Promise<PolicyDocument> {
  return request<PolicyDocument>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/policy`, query), token);
}

export function putTenantsPolicy(token: string, tenantId: string, body: PolicyInput, query?: Query): Promise<PolicyDocument> {
  return request<PolicyDocument>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/policy`, query), token, "PUT", body);
}

export function listReconciliationFindings(token: string, tenantId: string, query?: Query): Promise<ReconciliationList> {
  return request<ReconciliationList>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/reconciliation`, query), token);
}

export function postTenantsRecordingEvents(token: string, tenantId: string, body: Trigger, query?: Query): Promise<RecordingEvent> {
  return request<RecordingEvent>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/recording-events`, query), token, "POST", body);
}

export function getTenantsRecordings(token: string, tenantId: string, query?: Query): Promise<RecordingList> {
  return request<RecordingList>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/recordings`, query), token);
}

export function getTenantsRecordingsContent(tenantId: string, recordingId: string): string {
  return `/api/v1/tenants/${encodeURIComponent(tenantId)}/recordings/${encodeURIComponent(recordingId)}/content`;
}

export function putTenantsRecordingsLegalHold(token: string, tenantId: string, recordingId: string, query?: Query): Promise<LegalHold> {
  return request<LegalHold>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/recordings/${encodeURIComponent(recordingId)}/legal-hold`, query), token, "PUT");
}

export function postTenantsSimulate(token: string, tenantId: string, body: EstimateInput, query?: Query): Promise<EstimateResult> {
  return request<EstimateResult>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/simulate`, query), token, "POST", body);
}

export function getTenantsSites(token: string, tenantId: string, query?: Query): Promise<SiteList> {
  return request<SiteList>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/sites`, query), token);
}

export function postTenantsSitesGateways(token: string, tenantId: string, siteId: string, query?: Query): Promise<GatewayEnrolled> {
  return request<GatewayEnrolled>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/sites/${encodeURIComponent(siteId)}/gateways`, query), token, "POST");
}

export function getTenantsSubscription(token: string, tenantId: string, query?: Query): Promise<TenantSubscription> {
  return request<TenantSubscription>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/subscription`, query), token);
}

export function getTenantsSummary(token: string, tenantId: string, query?: Query): Promise<Summary> {
  return request<Summary>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/summary`, query), token);
}

export function getTenantsUsage(token: string, tenantId: string, query?: Query): Promise<Usage> {
  return request<Usage>("tenant", withQuery(`/api/v1/tenants/${encodeURIComponent(tenantId)}/usage`, query), token);
}
