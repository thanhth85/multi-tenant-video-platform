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

export interface Assigned {
  assigned: boolean;
}

export interface Deleted {
  deleted: boolean;
}

export interface HTTPValidationError {
  detail?: ValidationError[];
}

export interface IdentityCreated {
  subject: string;
  username: string;
}

export interface IdentityInput {
  username: string;
  email?: string | null;
  temporary_password: string;
}

export interface Membership {
  tenant_id: string;
  slug: string;
  role: string;
}

export interface OperationStatus {
  id: string;
  tenant_id: string;
  site_id?: string | null;
  kind: string;
  status: string;
  attempts: number;
  last_error?: string | null;
  updated_at: string;
}

export interface OperatorCreated {
  subject: string;
  role: number;
}

export interface OperatorInput {
  subject: string;
}

export interface OperatorList {
  operators: OperatorRow[];
}

export interface OperatorRow {
  subject: string;
  tenant_ids: string[];
}

export interface PlanCount {
  code: string;
  tenants: number;
}

export interface PlanList {
  plans: PlanRecord[];
}

export interface PlanRecord {
  code: string;
  version: number;
  camera_limit: number;
  max_retention_days: number;
  hot_included_tb: number;
  monthly_usd: number;
}

export interface PlatformConfig {
  issuer: string;
  client_id: string;
  audience: string;
}

export interface PlatformMe {
  subject: string;
  platform_role: string;
  tenants: Membership[];
}

export interface PlatformOverview {
  as_of: string;
  tenant_count: number;
  new_tenants: number;
  registered: number;
  online: number;
  offline: number;
  reconnecting: number;
  unknown: number;
  registrations: RegistrationPoint[];
  plans: PlanCount[];
  attention: PlatformTenant[];
}

export interface PlatformTenant {
  id: string;
  slug: string;
  created_at: string;
  plan_code: string;
  plan_version: number;
  camera_limit: number;
  monthly_usd: number;
  registered: number;
  online: number;
  offline: number;
  reconnecting: number;
  unknown: number;
  status: string;
  measured_at?: string | null;
}

export interface PlatformTenantPage {
  as_of: string;
  total: number;
  tenants: PlatformTenant[];
}

export interface RegistrationPoint {
  day: string;
  registered: number;
}

export interface SiteManagerAccepted {
  site_id: string;
  operation_id: string;
  status: string;
}

export interface SiteManagerInput {
  site_name: string;
  manager_subject: string;
}

export interface SubscriptionAccepted {
  tenant_id: string;
  operation_id: string;
  plan_code: string;
  plan_version: number;
  status: string;
}

export interface SubscriptionInput {
  plan_code: string;
  plan_version: number;
}

export interface TenantAccepted {
  id: string;
  slug: string;
  operation_id: string;
  status: string;
}

export interface TenantInput {
  slug: string;
  plan_code: string;
  plan_version: number;
  site_name: string;
  manager_subject: string;
}

export interface ValidationError {
  loc: string | number[];
  msg: string;
  type: string;
}

export function getPlatformConfig(token: string, query?: Query): Promise<PlatformConfig> {
  return request<PlatformConfig>("platform", withQuery(`/api/v1/platform/config`, query), token);
}

export function createPlatformIdentity(token: string, body: IdentityInput, query?: Query): Promise<IdentityCreated> {
  return request<IdentityCreated>("platform", withQuery(`/api/v1/platform/identities`, query), token, "POST", body);
}

export function getPlatformMe(token: string, query?: Query): Promise<PlatformMe> {
  return request<PlatformMe>("platform", withQuery(`/api/v1/platform/me`, query), token);
}

export function getPlatformOperations(token: string, operationId: string, query?: Query): Promise<OperationStatus> {
  return request<OperationStatus>("platform", withQuery(`/api/v1/platform/operations/${encodeURIComponent(operationId)}`, query), token);
}

export function getPlatformOperators(token: string, query?: Query): Promise<OperatorList> {
  return request<OperatorList>("platform", withQuery(`/api/v1/platform/operators`, query), token);
}

export function postPlatformOperators(token: string, body: OperatorInput, query?: Query): Promise<OperatorCreated> {
  return request<OperatorCreated>("platform", withQuery(`/api/v1/platform/operators`, query), token, "POST", body);
}

export function deletePlatformOperatorsTenants(token: string, subject: string, tenantId: string, query?: Query): Promise<Deleted> {
  return request<Deleted>("platform", withQuery(`/api/v1/platform/operators/${encodeURIComponent(subject)}/tenants/${encodeURIComponent(tenantId)}`, query), token, "DELETE");
}

export function putPlatformOperatorsTenants(token: string, subject: string, tenantId: string, query?: Query): Promise<Assigned> {
  return request<Assigned>("platform", withQuery(`/api/v1/platform/operators/${encodeURIComponent(subject)}/tenants/${encodeURIComponent(tenantId)}`, query), token, "PUT");
}

export function getPlatformOverview(token: string, query?: Query): Promise<PlatformOverview> {
  return request<PlatformOverview>("platform", withQuery(`/api/v1/platform/overview`, query), token);
}

export function listPlatformPlans(token: string, query?: Query): Promise<PlanList> {
  return request<PlanList>("platform", withQuery(`/api/v1/platform/plans`, query), token);
}

export function getPlatformTenants(token: string, query?: Query): Promise<PlatformTenantPage> {
  return request<PlatformTenantPage>("platform", withQuery(`/api/v1/platform/tenants`, query), token);
}

export function postPlatformTenants(token: string, body: TenantInput, query?: Query): Promise<TenantAccepted> {
  return request<TenantAccepted>("platform", withQuery(`/api/v1/platform/tenants`, query), token, "POST", body);
}

export function postPlatformTenantsSiteManagers(token: string, tenantId: string, body: SiteManagerInput, query?: Query): Promise<SiteManagerAccepted> {
  return request<SiteManagerAccepted>("platform", withQuery(`/api/v1/platform/tenants/${encodeURIComponent(tenantId)}/site-managers`, query), token, "POST", body);
}

export function changePlatformSubscription(token: string, tenantId: string, body: SubscriptionInput, query?: Query): Promise<SubscriptionAccepted> {
  return request<SubscriptionAccepted>("platform", withQuery(`/api/v1/platform/tenants/${encodeURIComponent(tenantId)}/subscription`, query), token, "PUT", body);
}
