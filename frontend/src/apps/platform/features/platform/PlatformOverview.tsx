import { useEffect, useState } from 'react';
import { api, type PlatformOverview as Data, type PlatformTenant } from '../../api';
import { StatCard, StatusBadge } from '../../../../shared/ui/Stats';

function usePlatformData(token: string) {
  const [data,setData]=useState<Data>();const [error,setError]=useState('');
  const [revision,setRevision]=useState(0);
  useEffect(()=>{let active=true;
    void api<Data>('/api/v1/platform/overview?days=30',token)
      .then(result=>{if(active){setData(result);setError('');}})
      .catch(e=>{if(active)setError((e as Error).message);});
    return()=>{active=false;};},[token,revision]);
  return {data,error,refresh:()=>setRevision(n=>n+1)};
}

function CountChart({points}:{points:Data['registrations']}) {
  const max=Math.max(1,...points.map(item=>item.registered));
  return <div><div className="bar-chart" role="img" aria-label={`Tenant registrations over ${points.length} days; total ${points.reduce((n,item)=>n+item.registered,0)}`}>
    {points.map(item=><div key={item.day} className="bar-column" title={`${item.day}: ${item.registered} tenant(s)`}>
      <span style={{height:`${Math.max(item.registered?6:2,item.registered/max*100)}%`}} /></div>)}
  </div><div className="chart-axis"><span>{points[0]?.day}</span><span>{points.at(-1)?.day}</span></div></div>;
}

export function PlatformOverview({token}:{token:string}) {
  const {data,error,refresh}=usePlatformData(token);
  if(error)return <p role="alert">Platform statistics: {error}</p>;
  if(!data)return <p>Loading platform statistics…</p>;
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">PLATFORM CONSOLE</span>
    <h1>Platform overview</h1><p>Registration and camera health across tenants.</p></div>
    <div className="heading-actions"><span className="as-of">Updated {new Date(data.as_of).toLocaleString()}</span>
      <button className="quiet-button" onClick={refresh}>Refresh</button></div></div>
    <div className="stat-grid">
      <StatCard label="Registered tenants" value={data.tenant_count} note={`+${data.new_tenants} in 30 days`}/>
      <StatCard label="Registered cameras" value={data.registered.toLocaleString()} note="Across all tenants"/>
      <StatCard label="Online cameras" value={data.online.toLocaleString()} note="Fresh source reports" tone="good"/>
      <StatCard label="Needs attention" value={(data.offline+data.unknown).toLocaleString()}
        note={`${data.offline} offline · ${data.unknown} unknown`} tone="bad"/>
    </div>
    <div className="dashboard-columns"><section className="panel"><div className="panel-heading"><h2>Tenant registrations</h2><span>Last 30 days</span></div>
      <CountChart points={data.registrations}/></section>
      <section className="panel"><div className="panel-heading"><h2>Current plans</h2><span>Tenants per plan</span></div>
        {data.plans.length ? <div className="plan-list">{data.plans.map(plan=><div key={plan.code} className="plan-row">
          <span>{plan.code}</span><div className="plan-track"><span style={{width:`${100*plan.tenants/Math.max(1,data.tenant_count)}%`}}/></div><strong>{plan.tenants}</strong>
        </div>)}</div>:<p className="muted">No tenants yet.</p>}
      </section></div>
    <section className="panel"><div className="panel-heading"><h2>Tenants requiring attention</h2><span>Top 10 by offline and unknown cameras</span></div>
      <TenantTable rows={data.attention}/></section>
  </div>;
}

export function TenantTable({rows}:{rows:PlatformTenant[]}) {
  if(!rows.length)return <p className="muted">No registered tenants.</p>;
  return <div className="table-scroll"><table><thead><tr><th>Tenant</th><th>Current plan</th><th>Online / registered</th>
    <th>Offline</th><th>Unknown</th><th>Provisioning / report</th></tr></thead><tbody>
    {rows.map(row=><tr key={row.id}><th scope="row">{row.slug}</th><td>{row.plan_code} v{row.plan_version}<small className="block-note">
      USD {row.monthly_usd.toLocaleString()}/month · {row.camera_limit.toLocaleString()} slots</small></td>
      <td>{row.online.toLocaleString()} / {row.registered.toLocaleString()}</td><td>{row.offline}</td><td>{row.unknown}</td>
      <td>{row.status!=='active'?row.status:!row.measured_at?'Awaiting telemetry':
        Date.now()-new Date(row.measured_at).getTime()>90000?'Telemetry stale':
        <StatusBadge state={row.offline||row.unknown?'needs_attention':'connected'}/>}</td></tr>)}
  </tbody></table></div>;
}

export function TenantDirectory({token}:{token:string}) {
  const [q,setQ]=useState('');const [search,setSearch]=useState('');
  const [page,setPage]=useState(0);const [items,setItems]=useState<PlatformTenant[]>([]);
  const [total,setTotal]=useState(0);const [asOf,setAsOf]=useState('');const [error,setError]=useState('');
  const [revision,setRevision]=useState(0);const limit=25;
  useEffect(()=>{let active=true;
    void api<{tenants:PlatformTenant[];total:number;as_of:string}>(
      `/api/v1/platform/tenants?limit=${limit}&offset=${page*limit}&q=${encodeURIComponent(search)}`,token)
      .then(result=>{if(active){setItems(result.tenants);setTotal(result.total);setAsOf(result.as_of);setError('');}})
      .catch(e=>{if(active)setError((e as Error).message);});
    return()=>{active=false;};},[token,page,search,revision]);
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">PLATFORM CONSOLE</span>
    <h1>Tenants</h1><p>Current plan and camera availability for each registered tenant.</p></div>
    <div className="heading-actions"><span className="as-of">{asOf && `Updated ${new Date(asOf).toLocaleString()}`}</span>
      <button className="quiet-button" onClick={()=>setRevision(n=>n+1)}>Refresh</button></div></div>
    <section className="panel"><form className="toolbar" onSubmit={e=>{e.preventDefault();setPage(0);setSearch(q);}}>
      <label>Find tenant <input value={q} maxLength={100} onChange={e=>setQ(e.target.value)} placeholder="Search by tenant name"/></label>
      <button type="submit">Search</button></form>
      {error?<p role="alert">{error}</p>:<TenantTable rows={items}/>}
      <div className="pager"><span>{total} tenant(s) · page {page+1} of {Math.max(1,Math.ceil(total/limit))}</span>
        <div><button disabled={page===0} onClick={()=>setPage(n=>n-1)}>Previous</button>
          <button disabled={(page+1)*limit>=total} onClick={()=>setPage(n=>n+1)}>Next</button></div></div>
    </section>
  </div>;
}
