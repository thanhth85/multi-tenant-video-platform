import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../../api';
import type { Session } from '../../../../shared/types';
import { StatusBadge } from '../../../../shared/ui/Stats';
type Alert={id:number;kind:string;detail:string;occurred_at:string;acknowledged_at:string|null};
export function Alerts({session}:{session:Session}) {
  const [alerts,setAlerts]=useState<Alert[]>([]);
  useEffect(()=>{let active=true;
    const load=()=>void api<{alerts:Alert[]}>(`/api/v1/tenants/${session.tenantId}/alerts`,session.token)
      .then(x=>{if(active)setAlerts(x.alerts);}).catch(e=>{if(active)session.notify(e.message);});
    load();const timer=setInterval(load,10000);
    return()=>{active=false;clearInterval(timer);};},[session.tenantId,session.token,session.revision]);
  async function ack(id:number){try{await api(`/api/v1/tenants/${session.tenantId}/alerts/${id}/acknowledge`,
    session.token,'POST');session.refresh();}catch(e){session.notify((e as Error).message);}}
  async function trigger(e:FormEvent<HTMLFormElement>){e.preventDefault();const form=e.currentTarget;
    const camera=String(new FormData(form).get('camera_id')||'');const now=new Date();
    try{await api(`/api/v1/tenants/${session.tenantId}/recording-events`,session.token,'POST',
      {camera_id:camera,starts_at:new Date(now.getTime()-10000).toISOString(),
        ends_at:new Date(now.getTime()+30000).toISOString(),kind:'manual'});
      form.reset();session.notify('Event recording window submitted.');}
    catch(err){session.notify((err as Error).message);}}
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Alerts</h1><p>Review source failures and acknowledge incidents.</p></div></div>
    {(session.role==='manager'||session.role==='operator')&&<section className="panel"><div className="panel-heading"><h2>Manual event recording</h2></div>
      <form className="form-row" onSubmit={trigger}><label>Camera UUID <input name="camera_id" required placeholder="Camera ID for 40-second window"/></label>
        <button>Trigger recording event</button></form></section>}
    <section className="panel"><div className="panel-heading"><h2>Recent alerts</h2><span>{alerts.filter(a=>!a.acknowledged_at).length} unacknowledged</span></div>
      {alerts.length?<div className="table-scroll"><table><thead><tr><th>Status</th><th>Type</th><th>Detail</th><th>Time</th><th>Action</th></tr></thead><tbody>
        {alerts.map(a=><tr key={a.id}><td><StatusBadge state={a.acknowledged_at?'acknowledged':'needs_attention'}/></td>
          <th scope="row">{a.kind}</th><td>{a.detail}</td><td>{new Date(a.occurred_at).toLocaleString()}</td>
          <td>{!a.acknowledged_at && (session.role==='manager'||session.role==='operator') &&
            <button className="quiet-button" onClick={()=>void ack(a.id)}>Acknowledge</button>}</td></tr>)}</tbody></table></div>
        :<p className="muted">No recent alerts.</p>}</section></div>;
}
