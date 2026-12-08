import { useEffect, useState } from 'react';
import { api } from '../../shared/api/client';
import type { Session } from '../../shared/types';
type Recording={id:string;camera_id:string;starts_at:string;ends_at:string;size_bytes:number;retention_until:string;legal_hold:boolean};
export function Playback({session}:{session:Session}) {
  const [items,setItems]=useState<Recording[]>([]);
  const [playing,setPlaying]=useState('');
  const [source,setSource]=useState('');
  useEffect(()=>{let active=true;void api<{recordings:Recording[]}>(`/api/tenants/${session.tenantId}/recordings`,session.token)
    .then(x=>{if(active)setItems(x.recordings);}).catch(e=>session.notify(e.message));
    return()=>{active=false;setPlaying('');};},[session.tenantId,session.token,session.revision]);
  useEffect(()=>{if(!playing)return;const controller=new AbortController();let url='';
    void fetch(`/api/tenants/${session.tenantId}/recordings/${playing}/content`,
      {headers:{Authorization:`Bearer ${session.token}`},signal:controller.signal})
      .then(r=>{if(!r.ok)throw Error(`Playback HTTP ${r.status}`);return r.blob();})
      .then(blob=>{if(!controller.signal.aborted){url=URL.createObjectURL(blob);setSource(url);}})
      .catch(e=>{if(!controller.signal.aborted)session.notify(e.message);});
    return()=>{controller.abort();if(url)URL.revokeObjectURL(url);setSource('');};},
    [session.tenantId,session.token,playing]);
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Recordings</h1><p>Authorized segments. This pilot downloads one segment into browser memory.</p></div></div>
    {source && <section className="panel"><div className="panel-heading"><h2>Segment playback</h2></div>
      <video src={source} controls playsInline className="playback"/></section>}
    <section className="panel"><div className="panel-heading"><h2>Recent segments</h2><span>{items.length} in this list</span></div>
      {items.length?<div className="table-scroll"><table><thead><tr><th>Start</th><th>End</th><th>Camera ID</th><th>Size</th><th>Action</th></tr></thead><tbody>
        {items.map(r=><tr key={r.id}><td>{new Date(r.starts_at).toLocaleString()}</td>
          <td>{new Date(r.ends_at).toLocaleString()}</td><td><code>{r.camera_id.slice(0,8)}</code></td>
          <td>{(r.size_bytes/1e6).toFixed(1)} MB</td><td><button className="quiet-button" onClick={()=>setPlaying(r.id)}>Play segment</button></td></tr>)}</tbody></table></div>
        :<p className="muted">No completed segments available.</p>}</section></div>;
}
