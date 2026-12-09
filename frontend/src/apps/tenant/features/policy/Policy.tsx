import { useEffect, useState, type FormEvent } from 'react';
import { api, type Policy as PolicyModel } from '../../api';
import type { Session } from '../../../../shared/types';
export function Policy({session}:{session:Session}) {
  const [policy,setPolicy]=useState<PolicyModel>();const [estimate,setEstimate]=useState('');
  useEffect(()=>{let active=true;void api<PolicyModel>(`/api/v1/tenants/${session.tenantId}/policy`,session.token)
    .then(p=>{if(active)setPolicy(p);}).catch(e=>session.notify(e.message));return()=>{active=false;};},
    [session.tenantId,session.token,session.revision]);
  async function save(e:FormEvent<HTMLFormElement>){e.preventDefault();if(!policy)return;
    try{await api(`/api/v1/tenants/${session.tenantId}/policy`,session.token,'PUT',
      {if_match_version:policy.version,record_mode:policy.record_mode,retention_days:policy.retention_days});session.refresh();}
    catch(err){session.notify((err as Error).message);}}
  async function simulate(e:FormEvent<HTMLFormElement>){e.preventDefault();if(!policy)return;
    const data=new FormData(e.currentTarget);
    try{const result=await api<{hot_tb:string;monthly_usd_estimate:string}>(
      `/api/v1/tenants/${session.tenantId}/simulate`,session.token,'POST',
      {cameras:Number(data.get('cameras')),bitrate_mbps:Number(data.get('bitrate')),
        retention_days:policy.retention_days,record_mode:policy.record_mode,
        event_duty_cycle:Number(data.get('duty')),archive_tb:0,egress_tb:0});
      setEstimate(`${result.hot_tb} TB hot · USD ${result.monthly_usd_estimate}/month (simulation)`);}
    catch(err){session.notify((err as Error).message);}}
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Recording policy</h1><p>Versioned mode and retention, with a capacity estimate before changes.</p></div></div>
    <section className="panel"><div className="panel-heading"><h2>Current policy</h2><span>{policy && `Version ${policy.version}`}</span></div>
      {policy ? <form className="form-row" onSubmit={save}>
        <label>Mode <select value={policy.record_mode} disabled={session.role!=='manager'} onChange={e=>setPolicy({...policy,record_mode:e.target.value as PolicyModel['record_mode']})}>
          <option value="continuous">Continuous</option><option value="event">Event</option></select></label>
        <label>Retention days <input type="number" min="1" max="365" disabled={session.role!=='manager'} value={policy.retention_days}
          onChange={e=>setPolicy({...policy,retention_days:Number(e.target.value)})}/></label>
        {session.role==='manager' && <button>Save new version</button>}</form> : <p>Loading policy…</p>}</section>
    <section className="panel"><div className="panel-heading"><h2>Policy simulator</h2><span>Estimate only</span></div>
      <form className="form-row" onSubmit={simulate}>
        <label>Cameras <input name="cameras" type="number" min="0" defaultValue="4"/></label>
        <label>Mbps <input name="bitrate" type="number" min="0.1" step="0.1" defaultValue="2"/></label>
        <label>Event duty <input name="duty" type="number" min="0" max="1" step="0.01" defaultValue="0.15"/></label>
        <button>Simulate</button></form>{estimate&&<p role="status">{estimate}</p>}</section></div>;
}
