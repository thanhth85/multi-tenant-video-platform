import { useEffect, useState } from 'react';
import { api, type Config, type Identity } from './shared/api/client';
import type { Session } from './shared/types';
import { beginLogin, completeLogin } from './app/auth';
import { AppShell, type Area, type Page } from './app/AppShell';
import { PlatformOverview, TenantDirectory } from './features/platform/PlatformOverview';
import { TenantOverview } from './features/overview/TenantOverview';
import { Registry } from './features/cameras/Registry';
import { Sites } from './features/sites/Sites';
import { Members } from './features/tenants/Members';
import { LiveGrid } from './features/live-stream/LiveGrid';
import { Playback } from './features/playback/Playback';
import { Alerts } from './features/alerts/Alerts';
import { Policy } from './features/policy/Policy';
import { Usage } from './features/usage/Usage';
import { Billing } from './features/billing/Billing';

export default function App() {
  const [config,setConfig]=useState<Config>();
  const [token,setToken]=useState('');
  const [identity,setIdentity]=useState<Identity>();
  const [tenantId,setTenantId]=useState('');
  const [area,setArea]=useState<Area>('tenant');
  const [page,setPage]=useState<Page>('overview');
  const [revision,setRevision]=useState(0);
  const [message,setMessage]=useState('Sign in to select a workspace.');
  useEffect(()=>{let active=true;
    void (async()=>{try{const response=await fetch('/api/config');if(!response.ok)throw Error('Backend unavailable');
      const cfg=await response.json() as Config;if(!active)return;setConfig(cfg);
      const access=await completeLogin(cfg);if(!active||!access)return;
      const me=await api<Identity>('/api/me',access);if(!active)return;
      setToken(access);setIdentity(me);setTenantId(me.tenants[0]?.tenant_id||'');
      setArea(me.platform_role?'platform':'tenant');setMessage('');
    }catch(error){if(active)setMessage((error as Error).message);}})();
    return()=>{active=false;};},[]);
  const current=identity?.tenants.find(t=>t.tenant_id===tenantId);
  const session:Session|undefined=current&&token?{tenantId,token,role:current.role,revision,
    refresh:()=>setRevision(n=>n+1),notify:setMessage}:undefined;

  function tenantChange(id:string){setTenantId(id);setPage('overview');setMessage('');}
  function areaChange(next:Area){setArea(next);setPage('overview');setMessage('');}
  function signOut(){setToken('');setIdentity(undefined);setTenantId('');setArea('tenant');setPage('overview');
    setMessage('Signed out locally. Sign in again to refresh the session.');}

  if(!identity)return <div className="login-screen"><div className="login-card"><span className="brand-mark">◉</span>
    <span className="eyebrow">MULTI-TENANT VIDEO SURVEILLANCE</span><h1>One clear view of every camera.</h1>
    <p>Sign in to open the console available to your role.</p>
    <button disabled={!config} onClick={()=>config&&void beginLogin(config)}>Sign in with OIDC</button>
    <p role="status" aria-live="polite" className="small-note">{message}</p></div></div>;

  const content=area==='platform' ?
    (page==='tenants'?<TenantDirectory token={token}/>:<PlatformOverview token={token}/>) : session ? (
      page==='overview'?<TenantOverview session={session}/>
      :page==='live'?<LiveGrid session={session}/>
      :page==='cameras'?<Registry session={session}/>
      :page==='sites'?<Sites session={session}/>
      :page==='alerts'?<Alerts session={session}/>
      :page==='recordings'?<Playback session={session}/>
      :page==='policy'?<Policy session={session}/>
      :page==='usage'?<Usage session={session}/>
      :page==='billing'?<Billing session={session}/>
      :page==='members'?<Members session={session}/>:null
    ):<p>No tenant membership assigned.</p>;
  return <AppShell identity={identity} area={area} page={page} tenantId={tenantId}
    onArea={areaChange} onPage={setPage} onTenant={tenantChange} onSignOut={signOut}
    message={message} onDismiss={()=>setMessage('')}>
    {content}</AppShell>;
}
