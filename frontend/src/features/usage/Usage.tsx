import { useEffect, useState } from 'react';
import { api, type Usage as UsageModel } from '../../shared/api/client';
import type { Session } from '../../shared/types';
import { StatCard, UsageBar } from '../../components/Stats';
export function Usage({session}:{session:Session}) {
  const [usage,setUsage]=useState<UsageModel>();
  useEffect(()=>{if(session.role!=='manager'&&session.role!=='billing')return;
    let active=true;void api<UsageModel>(`/api/tenants/${session.tenantId}/usage`,session.token)
      .then(u=>{if(active)setUsage(u);}).catch(e=>session.notify(e.message));return()=>{active=false;};},
    [session.tenantId,session.token,session.role,session.revision]);
  if(session.role!=='manager'&&session.role!=='billing')return null;
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Usage & quota</h1><p>Committed storage use and the current plan allowance.</p></div>
    <button className="quiet-button" onClick={session.refresh}>Refresh</button></div>
    {usage ? <><div className="stat-grid">
      <StatCard label="Hot storage" value={`${(usage.hot_bytes/1e12).toFixed(3)} TB`}/>
      <StatCard label="Included" value={`${(usage.hot_included_bytes/1e12).toFixed(1)} TB`}/>
      <StatCard label="Overage" value={`${(usage.hot_overage_bytes/1e12).toFixed(3)} TB`} tone="warn"/>
      <StatCard label="Archive storage" value={`${(usage.archive_bytes/1e12).toFixed(3)} TB`}/>
    </div><section className="panel"><div className="panel-heading"><h2>Storage allowance</h2></div>
      <UsageBar label="Hot storage (GB)" value={Number((usage.hot_bytes/1e9).toFixed(2))}
        max={Number((usage.hot_included_bytes/1e9).toFixed(2))}/>
      <p className="small-note">Overage alerts are advisory; the storage ledger is authoritative. This view is a snapshot.</p>
    </section></> : <p>Loading usage…</p>}</div>;
}
