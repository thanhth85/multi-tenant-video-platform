import { useState } from 'react';
import { AppShell, type Page } from '../../shared/app/AppShell';
import { useConsoleSession } from '../../shared/app/useConsoleSession';
import { SignIn } from '../../shared/app/SignIn';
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
import { Reconciliation } from './features/reconciliation/Reconciliation';
import type { Session } from '../../shared/types';

export default function TenantApp(){
  const {config,token,identity,message,setMessage,signOut}=useConsoleSession('tenant');
  const [tenantId,setTenantId]=useState('');
  const [page,setPage]=useState<Page>('overview');
  const [revision,setRevision]=useState(0);
  const current=identity?.tenants.find(t=>t.tenant_id===tenantId)||identity?.tenants[0];
  const selectedTenant=current?.tenant_id||'';
  const session:Session|undefined=current&&token?{tenantId:selectedTenant,token,role:current.role,revision,
    refresh:()=>setRevision(n=>n+1),notify:setMessage}:undefined;
  if(!identity)return <SignIn area="tenant" config={config} message={message}/>;
  function tenantChange(id:string){setTenantId(id);setPage('overview');setMessage('');}
  const content=session?(
    page==='overview'?<TenantOverview session={session}/>
    :page==='live'?<LiveGrid session={session}/>
    :page==='cameras'?<Registry session={session}/>
    :page==='sites'?<Sites session={session}/>
    :page==='alerts'?<Alerts session={session}/>
    :page==='recordings'?<Playback session={session}/>
    :page==='policy'?<Policy session={session}/>
    :page==='usage'?<Usage session={session}/>
    :page==='billing'?<Billing session={session}/>
    :page==='reconciliation'?<Reconciliation session={session}/>
    :page==='members'?<Members session={session}/>:null
  ):<p>No tenant membership assigned.</p>;
  return <AppShell identity={identity} area="tenant" page={page} tenantId={selectedTenant}
    onPage={setPage} onTenant={tenantChange} onSignOut={signOut} message={message}
    onDismiss={()=>setMessage('')}>{content}</AppShell>;
}
