import { useEffect, useState } from 'react';
import { api, type Health, type Summary, type Usage } from '../../api';
import type { Session } from '../../../../shared/types';
import { StatCard, UsageBar, StatusBadge } from '../../../../shared/ui/Stats';

type Alert={id:number;kind:string;detail:string;occurred_at:string;acknowledged_at:string|null};

export function TenantOverview({session}:{session:Session}) {
  const [summary,setSummary]=useState<Summary>();const [health,setHealth]=useState<Health>();
  const [usage,setUsage]=useState<Usage>();const [alerts,setAlerts]=useState<Alert[]>([]);
  const [error,setError]=useState('');
  const financial=session.role==='manager'||session.role==='billing';
  const operational=session.role!=='billing';
  useEffect(()=>{let active=true;const root=`/api/v1/tenants/${session.tenantId}`;
    setSummary(undefined);setHealth(undefined);setUsage(undefined);setAlerts([]);
    const requests:Promise<unknown>[]=[api<Summary>(`${root}/summary`,session.token).then(result=>{if(active)setSummary(result);})];
    if(operational){requests.push(api<Health>(`${root}/health-summary`,session.token).then(result=>{if(active)setHealth(result);}));
      requests.push(api<{alerts:Alert[]}>(`${root}/alerts?limit=6`,session.token).then(result=>{if(active)setAlerts(result.alerts);}));}
    if(financial)requests.push(api<Usage>(`${root}/usage`,session.token).then(result=>{if(active)setUsage(result);}));
    void Promise.all(requests).then(()=>{if(active)setError('');}).catch(e=>{if(active)setError((e as Error).message);});
    return()=>{active=false;};},[session.tenantId,session.token,session.revision,financial,operational]);
  if(error)return <p role="alert">Dashboard: {error}</p>;
  if(!summary)return <p>Loading tenant overview…</p>;
  const pct=(value:number,total:number)=>total?Math.round(100*value/total):0;
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE · {session.role.toUpperCase()}</span>
    <h1>{session.role==='billing'?'Plan and usage':'Camera overview'}</h1>
    <p>{session.role==='operator'?'Prioritize offline cameras and active incidents.':
      session.role==='viewer'?'Live camera availability and recent events.':
      session.role==='billing'?'Current entitlements and measured storage.':'Health, plan capacity and alerts for this tenant.'}</p></div>
    <div className="heading-actions"><span className="as-of">{health ? `Updated ${new Date(health.as_of).toLocaleString()}` : 'Snapshot'}</span>
      <button className="quiet-button" onClick={session.refresh}>Refresh</button></div></div>
    <div className="stat-grid">
      <StatCard label="Registered cameras" value={summary.camera_count.toLocaleString()}
        note={`${summary.camera_remaining.toLocaleString()} slots remain`}/>
      {operational&&<><StatCard label="Online" value={health?.online.toLocaleString()??'…'}
        note="Fresh publisher reports" tone="good"/>
        <StatCard label="Offline" value={health?.offline.toLocaleString()??'…'}
          note={`${health?.reconnecting??0} reconnecting`} tone="bad"/>
        <StatCard label="Unknown" value={health?.unknown.toLocaleString()??'…'}
          note="No fresh heartbeat" tone="warn"/></>}
      {!operational&&<StatCard label="Current plan" value={summary.plan.code}
        note={`Version ${summary.plan.version}`}/>}
    </div>
    <div className="dashboard-columns">
      {operational&&<section className="panel"><div className="panel-heading"><h2>Camera health by site</h2>
        <span>{health?.registered??0} registered</span></div>
        {health?.sites.length ? <div className="site-list">{health.sites.map(site=><div key={site.site_id||'unassigned'} className="site-row">
          <div className="site-row-header"><strong>{site.site_name}</strong><span>{site.online}/{site.registered} online</span></div>
          <div className="stacked-track" role="img" aria-label={`${site.site_name}: ${site.online} online, ${site.offline} offline, ${site.reconnecting} reconnecting, ${site.unknown} unknown`}>
            <span className="segment-good" style={{width:`${pct(site.online,site.registered)}%`}}/>
            <span className="segment-bad" style={{width:`${pct(site.offline,site.registered)}%`}}/>
            <span className="segment-warn" style={{width:`${pct(site.reconnecting,site.registered)}%`}}/>
          </div><small>{site.offline} offline · {site.reconnecting} reconnecting · {site.unknown} unknown</small>
        </div>)}</div>:<p className="muted">No cameras assigned yet.</p>}
      </section>}
      <section className="panel"><div className="panel-heading"><h2>Plan capacity</h2>
        <span>{summary.plan.code} · version {summary.plan.version}</span></div>
        <UsageBar label="Camera slots" value={summary.camera_count} max={summary.plan.camera_limit}/>
        {financial&&usage&&<UsageBar label="Hot storage (TB)" value={Number((usage.hot_bytes/1e12).toFixed(2))}
          max={Number((usage.hot_included_bytes/1e12).toFixed(2))}/>}
        {financial&&summary.plan.monthly_usd!==undefined&&<p className="small-note">Base plan: USD {summary.plan.monthly_usd}/month. Overage is calculated separately.</p>}
        {!financial&&<p className="small-note">Plan pricing and invoices are available to tenant admins and billing users.</p>}
      </section>
    </div>
    {operational&&<section className="panel"><div className="panel-heading"><h2>Recent alerts</h2><span>{alerts.filter(a=>!a.acknowledged_at).length} unacknowledged in this list</span></div>
      {alerts.length?<div className="alert-list">{alerts.map(alert=><div className="alert-row" key={alert.id}>
        <StatusBadge state={alert.acknowledged_at?'acknowledged':'needs_attention'}/>
        <strong>{alert.kind}</strong><span>{alert.detail}</span><time>{new Date(alert.occurred_at).toLocaleString()}</time>
      </div>)}</div>:<p className="muted">No recent alerts.</p>}
    </section>}
  </div>;
}
