export type Config = { issuer: string; client_id: string; audience: string; whep_base?: string };
export type Tenant = { tenant_id: string; slug: string; role: 'viewer' | 'operator' | 'manager' | 'billing' };
export type Identity = { subject: string; platform_role?: 'manager' | 'operator' | null; tenants: Tenant[] };
export type Camera = { id: string; name: string; site_id?: string; stream_path: string; status: string; target_fps: number; width: number; height: number; config_revision: number };
export type Plan = { code: string; version: number; camera_limit: number; max_retention_days?: number; hot_included_tb?: number; monthly_usd?: number };
export type Summary = { tenant_id: string; role: Tenant['role']; plan: Plan; camera_count: number; camera_remaining: number };
export type Health = { as_of: string; registered: number; online: number; offline: number; reconnecting: number; unknown: number;
  sites: { site_id: string | null; site_name: string; registered: number; online: number; offline: number; reconnecting: number; unknown: number }[] };
export type PlatformTenant = { id: string; slug: string; created_at: string; plan_code: string; plan_version: number;
  camera_limit: number; monthly_usd: number; status: 'provisioning'|'active'|'suspended'; measured_at: string|null; registered: number; online: number; offline: number; reconnecting: number; unknown: number };
export type PlatformOverview = { as_of: string; tenant_count: number; new_tenants: number;
  registered: number; online: number; offline: number; reconnecting: number; unknown: number;
  registrations: { day: string; registered: number }[]; plans: { code: string; tenants: number }[];
  attention: PlatformTenant[] };
export type Policy = { version: number; record_mode: 'continuous' | 'event'; retention_days: number };
export type Usage = { hot_bytes: number; archive_bytes: number; hot_included_bytes: number; hot_overage_bytes: number; storage_quota_mode: string };

export async function request<T>(area: 'platform'|'tenant', path: string, token: string, method = 'GET', body?: unknown): Promise<T> {
  if (!path.startsWith('/api/') || path.startsWith('//') || path.includes('\\'))
    throw new Error('Invalid API path');
  const platform=area==='platform';
  if (platform ? !path.startsWith('/api/v1/platform/') :
    !(path.startsWith('/api/v1/tenant/')||path.startsWith('/api/v1/tenants/')||path.startsWith('/api/v1/plans'))) {
    throw new Error('Request belongs to the other console');
  }
  const response = await fetch(path, {
    method,
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(()=>({})) as {error?:{message?:string;fields?:{field:string;message:string}[]};detail?:string};
  if (!response.ok) {
    const fields=data.error?.fields?.map(x=>`${x.field}: ${x.message}`).join('; ');
    const requestId=response.headers.get('X-Request-ID');
    throw new Error((fields||data.error?.message||data.detail||`HTTP ${response.status}`)
      +(requestId?` [request ${requestId}]`:''));
  }
  return data as T;
}
