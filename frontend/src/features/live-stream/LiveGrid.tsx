import { useEffect, useState, type FormEvent } from 'react';
import type { Camera } from '../../shared/api/client';
import type { Session } from '../../shared/types';
import { api } from '../../shared/api/client';
import { StatusBadge } from '../../components/Stats';
import VideoTile from './components/VideoTile';

export function LiveGrid({ session }: { session: Session }) {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [columns, setColumns] = useState<1|2|3|4>(2);
  const [page, setPage] = useState(0);
  const [count, setCount] = useState(0);
  const [selectedId,setSelectedId] = useState('');
  const [targetFps,setTargetFps] = useState(15);
  const size = columns*columns;
  useEffect(() => { setPage(0);setSelectedId(''); }, [session.tenantId, columns]);
  useEffect(() => { let active=true;
    void Promise.all([api<{cameras:Camera[]}>(`/api/tenants/${session.tenantId}/cameras?limit=${size}&offset=${page*size}`,session.token),
      api<{camera_count:number}>(`/api/tenants/${session.tenantId}/summary`,session.token)])
      .then(([list,total])=>{if(active){setCameras(list.cameras);setCount(total.camera_count);}})
      .catch(e=>{if(active)session.notify((e as Error).message);});
    return()=>{active=false;};
  },[session.tenantId,session.token,session.revision,page,size]);
  const selected=cameras.find(camera=>camera.id===selectedId);
  function choose(camera:Camera){setSelectedId(camera.id);setTargetFps(camera.target_fps);}
  async function changeFps(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();if(!selected || !Number.isInteger(targetFps) || targetFps<1 || targetFps>30)return;
    try {await api(`/api/tenants/${session.tenantId}/cameras/${selected.id}`,session.token,'PUT',
      {target_fps:targetFps});session.notify(`${selected.name}: requested ${targetFps} FPS. Applying configuration…`);
      session.refresh();}
    catch (error) {session.notify((error as Error).message);}
  }
  return <section className="live-wall"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Live wall</h1><p>Sessions open only for visible cameras and close when you leave this page.</p></div>
    <StatusBadge state={cameras.some(camera=>camera.status==='connected')?'connected':'unknown'}/></div>
    <div className="live-toolbar"><label>Grid <select value={columns} onChange={e=>{setCameras([]);setColumns(Number(e.target.value) as 1|2|3|4);}}>
      {[1,2,3,4].map(n=><option key={n} value={n}>{n}×{n} · {n*n} camera{n>1?'s':''}</option>)}
    </select></label><span>{count} registered · up to {size} connections on this page</span>
      <div className="toolbar-spacer"/><div className="pager-controls">
        <button disabled={!page} onClick={()=>{setCameras([]);setSelectedId('');setPage(n=>n-1);}}>Previous</button>
        <span>Page {page+1} / {Math.max(1,Math.ceil(count/size))}</span>
        <button disabled={(page+1)*size>=count} onClick={()=>{setCameras([]);setSelectedId('');setPage(n=>n+1);}}>Next</button>
      </div></div>
    <div className={`grid video-grid grid-${columns}`}>
      {cameras.map(camera=><div key={camera.id} className="video-cell"><VideoTile camera={camera} session={session}/>
        <div className="video-cell-actions"><StatusBadge state={camera.status}/>
          <button onClick={()=>choose(camera)}>Details</button></div>
      </div>)}
    </div>
    {!cameras.length&&<p className="muted">No cameras on this page. Register a camera or check its site publisher.</p>}
    {selected&&<aside className="panel camera-details"><div className="panel-heading"><h2>{selected.name}</h2>
      <button className="quiet-button" onClick={()=>setSelectedId('')}>Close details</button></div>
      <div className="details-grid"><p><strong>Source</strong><StatusBadge state={selected.status}/></p>
        <p><strong>Resolution</strong>{selected.width} × {selected.height}</p>
        <p><strong>Configured FPS</strong>{selected.target_fps}</p>
        <p><strong>Revision</strong>{selected.config_revision}</p></div>
      {(session.role==='manager'||session.role==='operator')&&<form className="toolbar" onSubmit={e=>void changeFps(e)}>
        <label>Change target FPS <input type="number" min={1} max={30} step={1} value={targetFps}
          onChange={e=>setTargetFps(Number(e.target.value))}/></label>
        <button disabled={!Number.isInteger(targetFps)||targetFps<1||targetFps>30}>Apply to this camera</button>
      </form>}</aside>}
  </section>;
}
