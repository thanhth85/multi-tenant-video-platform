import { useEffect, useState } from 'react';
import { api } from '../../shared/api/client';
import type { Session } from '../../shared/types';
export function Sites({session}:{session:Session}) {
  const [sites,setSites]=useState<{id:string;name:string}[]>([]);
  const [secret,setSecret]=useState('');
  useEffect(() => {let active=true;void api<{sites:typeof sites}>(`/api/tenants/${session.tenantId}/sites`,session.token)
    .then(x => {if(active)setSites(x.sites);}).catch(e=>session.notify(e.message));return()=>{active=false;};},
    [session.tenantId,session.token,session.revision]);
  async function enroll(id:string) {
    try{const x=await api<{gateway_id:string;secret:string}>(`/api/tenants/${session.tenantId}/sites/${id}/gateways`,session.token,'POST');
      setSecret(`${x.gateway_id}: ${x.secret}`);}
    catch(err){session.notify((err as Error).message);}}
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Sites & gateways</h1><p>Group cameras by site and provision a connector for each location.</p></div></div>
    {session.role==='manager' && <p>Ask the assigned Platform Operator to provision a new site and appoint its Manager.</p>}
    {secret && <aside className="credential">One-time gateway ID and secret: <code>{secret}</code>
      <button onClick={()=>setSecret('')}>Hide</button></aside>}
    <section className="panel"><div className="panel-heading"><h2>Registered sites</h2><span>{sites.length} site(s)</span></div>
      {sites.length?<div className="table-scroll"><table><thead><tr><th>Site</th><th>Site ID</th><th>Gateway</th></tr></thead><tbody>
        {sites.map(s=><tr key={s.id}><th scope="row">{s.name}</th><td><code>{s.id}</code></td>
          <td>{session.role==='manager' ? <button className="quiet-button" onClick={()=>void enroll(s.id)}>Enroll gateway</button> : 'Manager only'}</td></tr>)}</tbody></table></div>
        :<p className="muted">No sites registered.</p>}</section></div>;
}
