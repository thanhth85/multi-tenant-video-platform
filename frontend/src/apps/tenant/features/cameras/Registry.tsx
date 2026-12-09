import { useEffect, useState, type FormEvent } from 'react';
import { api, revokeCameraRoute, type Camera, type Summary } from '../../api';
import type { Session } from '../../../../shared/types';
import { StatusBadge, UsageBar } from '../../../../shared/ui/Stats';

type Site={id:string;name:string};
export function Registry({ session }: { session: Session }) {
  const [summary,setSummary]=useState<Summary>();
  const [cameras,setCameras]=useState<Camera[]>([]);const [sites,setSites]=useState<Site[]>([]);
  const [credential,setCredential]=useState('');const [showForm,setShowForm]=useState(false);
  const [q,setQ]=useState('');const [search,setSearch]=useState('');const [site,setSite]=useState('');
  const [status,setStatus]=useState('');const [page,setPage]=useState(0);const [total,setTotal]=useState(0);
  const limit=20;
  useEffect(()=>{let active=true;const base=`/api/v1/tenants/${session.tenantId}`;
    void Promise.all([api<Summary>(`${base}/summary`,session.token),
      api<{sites:Site[]}>(`${base}/sites`,session.token)])
      .then(([s,t])=>{if(active){setSummary(s);setSites(t.sites);}})
      .catch(e=>{if(active)session.notify((e as Error).message);});
    return()=>{active=false;};},[session.tenantId,session.token,session.revision]);
  useEffect(()=>{let active=true;const query=new URLSearchParams({limit:String(limit),offset:String(page*limit),q:search,status});
    if(site)query.set('site_id',site);
    void api<{cameras:Camera[];total:number}>(`/api/v1/tenants/${session.tenantId}/cameras?${query}`,session.token)
      .then(result=>{if(active){setCameras(result.cameras);setTotal(result.total);}})
      .catch(e=>{if(active)session.notify((e as Error).message);});
    return()=>{active=false;};},[session.tenantId,session.token,session.revision,page,search,site,status]);
  async function add(e:FormEvent<HTMLFormElement>){e.preventDefault();const form=e.currentTarget;
    const data=Object.fromEntries(new FormData(form));
    try{await api(`/api/v1/tenants/${session.tenantId}/cameras`,session.token,'POST',
      data);form.reset();setShowForm(false);session.refresh();}
    catch(err){session.notify((err as Error).message);}}
  async function remove(camera:Camera){if(!confirm(`Delete ${camera.name}?`))return;
    try{await api(`/api/v1/tenants/${session.tenantId}/cameras/${camera.id}`,session.token,'DELETE');
      session.refresh();}catch(err){session.notify((err as Error).message);}}
  async function issue(camera:Camera){try{const result=await api<{password:string;stream_path:string}>(
    `/api/v1/tenants/${session.tenantId}/cameras/${camera.id}/publisher-credential`,session.token,'POST');
    setCredential(`publisher / ${result.password} / ${result.stream_path}`);}
    catch(err){session.notify((err as Error).message);}}
  async function revoke(camera:Camera){try{const result=await revokeCameraRoute(session.token,session.tenantId,camera.id);
    session.notify(`Routes for ${camera.name} revoked at ${result.revoked_at}`);}
    catch(err){session.notify((err as Error).message);}}
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Cameras</h1><p>Search and inspect the cameras registered to this tenant.</p></div>
    {(session.role==='manager'||session.role==='operator')&&<button onClick={()=>setShowForm(value=>!value)}>
      {showForm?'Cancel':'Add camera'}</button>}</div>
    {summary&&<div className="panel compact-panel"><UsageBar label="Camera plan capacity"
      value={summary.camera_count} max={summary.plan.camera_limit}/></div>}
    {credential&&<aside className="credential" role="status">One-time publisher credential: <code>{credential}</code>
      <button onClick={()=>setCredential('')}>Hide</button></aside>}
    {showForm&&<section className="panel"><h2>Register RTSP camera</h2><form className="form-row" onSubmit={e=>void add(e)}>
      <label>Camera name <input name="name" required maxLength={100}/></label>
      <label>RTSP source URL <input name="source_url" type="url" required placeholder="rtsp://camera/Streaming/Channels/101"/></label>
      <label>Site <select name="site_id" required><option value="">Select an assigned site</option>
        {sites.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <button>Add camera</button></form></section>}
    <section className="panel"><form className="toolbar" onSubmit={e=>{e.preventDefault();setPage(0);setSearch(q);}}>
      <label>Search <input value={q} maxLength={100} onChange={e=>setQ(e.target.value)} placeholder="Camera name"/></label>
      <label>Site <select value={site} onChange={e=>{setSite(e.target.value);setPage(0);}}>
        <option value="">All sites</option>{sites.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Status <select value={status} onChange={e=>{setStatus(e.target.value);setPage(0);}}>
        <option value="">All statuses</option>{['connected','disconnected','reconnecting','decoder_stalled','unknown'].map(item=>
          <option key={item} value={item}>{item.replaceAll('_',' ')}</option>)}</select></label>
      <button>Search</button></form>
      <div className="table-scroll"><table><thead><tr><th>Name</th><th>Site</th><th>Source health</th><th>Configured FPS</th><th>Resolution</th><th>Actions</th></tr></thead>
        <tbody>{cameras.map(camera=><tr key={camera.id}><th scope="row">{camera.name}</th>
          <td>{sites.find(item=>item.id===camera.site_id)?.name||'Unassigned'}</td>
          <td><StatusBadge state={camera.status}/></td><td>{camera.target_fps}</td>
          <td>{camera.width} × {camera.height}</td><td>{(session.role==='manager'||session.role==='operator')&&<>
            {session.role==='manager'&&<button className="quiet-button" onClick={()=>void issue(camera)}>Credential</button>}
            <button className="quiet-button" onClick={()=>void revoke(camera)}>Revoke routes</button>
            {session.role==='manager'&&<button className="quiet-button" onClick={()=>void remove(camera)}>Delete</button>}</>}</td></tr>)}</tbody></table></div>
      {!cameras.length&&<p className="muted">No camera matches these filters.</p>}
      <div className="pager"><span>{total} matching camera(s) · page {page+1}/{Math.max(1,Math.ceil(total/limit))}</span>
        <div><button disabled={!page} onClick={()=>setPage(n=>n-1)}>Previous</button>
          <button disabled={(page+1)*limit>=total} onClick={()=>setPage(n=>n+1)}>Next</button></div></div>
    </section>
  </div>;
}
