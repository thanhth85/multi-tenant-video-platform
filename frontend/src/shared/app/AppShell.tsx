import type { ReactNode } from 'react';
import type { Identity, Tenant } from '../api/client';

export type Area = 'platform' | 'tenant';
export type Page = 'overview' | 'tenants' | 'operators' | 'subscriptions' | 'live' | 'cameras' | 'sites' | 'alerts' |
  'recordings' | 'policy' | 'usage' | 'billing' | 'members' | 'reconciliation';
type Item = { id: Page; label: string; icon: string };
const platformItems: Item[] = [
  { id: 'overview', label: 'Platform overview', icon: '◫' },
  { id: 'tenants', label: 'Tenants', icon: '▤' },
  { id: 'subscriptions', label: 'Subscriptions', icon: '◈' },
  { id: 'operators', label: 'Administration', icon: '♙' },
];
const tenantItems: Item[] = [
  { id: 'overview', label: 'Overview', icon: '◫' },
  { id: 'live', label: 'Live wall', icon: '▣' },
  { id: 'cameras', label: 'Cameras', icon: '◉' },
  { id: 'sites', label: 'Sites & gateways', icon: '⌂' },
  { id: 'alerts', label: 'Alerts', icon: '!' },
  { id: 'recordings', label: 'Recordings', icon: '▷' },
  { id: 'policy', label: 'Recording policy', icon: '⚙' },
  { id: 'usage', label: 'Usage & quota', icon: '▥' },
  { id: 'billing', label: 'Invoices', icon: '＄' },
  { id: 'reconciliation', label: 'Reconciliation', icon: '≡' },
  { id: 'members', label: 'Members', icon: '♙' },
];
const allowed: Record<Tenant['role'], Page[]> = {
  manager: ['overview','live','cameras','sites','alerts','recordings','policy','usage','billing','reconciliation','members'],
  operator: ['overview','live','cameras','sites','alerts','recordings'],
  viewer: ['overview','live','alerts','recordings'],
  billing: ['overview','policy','usage','billing'],
};

export function pagesFor(area: Area, role?: Tenant['role']): Item[] {
  return area === 'platform' ? platformItems : tenantItems.filter(item => role && allowed[role].includes(item.id));
}

export function AppShell({ identity, area, page, tenantId, onPage, onTenant, onSignOut,
  message, onDismiss, children }: { identity: Identity; area: Area; page: Page; tenantId: string;
  onPage: (page: Page) => void; onTenant: (id: string) => void;
  onSignOut: () => void; message: string; onDismiss: () => void; children: ReactNode }) {
  const current = identity.tenants.find(tenant => tenant.tenant_id === tenantId);
  const navigation = pagesFor(area, current?.role);
  const selected = navigation.find(item => item.id === page);
  return <div className="shell">
    <aside className="sidebar" aria-label="Main navigation">
      <div className="brand"><span className="brand-mark">◉</span><span>Video Platform<small>Multi-tenant surveillance</small></span></div>
      <div className="sidebar-caption">{area === 'platform' ? 'PLATFORM' : 'TENANT WORKSPACE'}</div>
      <nav aria-label={area === 'platform' ? 'Platform pages' : 'Tenant pages'}>
        {navigation.map(item => <button key={item.id} className={`nav-item ${page===item.id?'selected':''}`}
          aria-current={page===item.id?'page':undefined} onClick={() => onPage(item.id)}>
          <span aria-hidden="true">{item.icon}</span>{item.label}</button>)}
      </nav>
      <div className="sidebar-bottom"><span className="avatar">{area === 'platform' ? 'P' : (current?.slug[0]||'T').toUpperCase()}</span>
        <div><strong>{area === 'platform' ? 'Platform '+identity.platform_role : current?.slug}</strong><small>{area === 'platform' ? 'Assigned tenant reports' : current?.role}</small></div></div>
    </aside>
    <div className="workspace">
      <header className="topbar">
        <div className="breadcrumb"><span>{area === 'platform' ? 'Platform Console' : 'Tenant Console'}</span><span aria-hidden="true">/</span><strong>{selected?.label}</strong></div>
        <div className="topbar-actions">
          <a className="quiet-button" href={import.meta.env.VITE_OTHER_CONSOLE_URL
            || (area==='platform'?'http://127.0.0.1:5173/':'http://127.0.0.1:5174/')}
             aria-label="Open other console">{area==='platform'?'Tenant Console':'Platform Console'}</a>
          {area==='tenant' && <label className="tenant-picker">Tenant <select value={tenantId} onChange={e=>onTenant(e.target.value)}>
            {identity.tenants.map(tenant=><option key={tenant.tenant_id} value={tenant.tenant_id}>{tenant.slug} · {tenant.role}</option>)}
          </select></label>}
          <button className="quiet-button" onClick={onSignOut}>Sign out</button>
        </div>
      </header>
      {message && <div className="notice" role="status" aria-live="polite"><span>{message}</span>
        <button type="button" className="quiet-button" aria-label="Dismiss notice" onClick={onDismiss}>Dismiss</button></div>}
      <main className={`content ${page==='live'?'content-live':''}`} key={`${area}:${tenantId}:${page}`}>
        {children}
      </main>
    </div>
  </div>;
}
