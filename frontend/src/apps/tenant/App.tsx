import { useEffect, useState } from 'react';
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

function readSlug() {
  const match = window.location.pathname.match(/^\/t\/([a-z0-9][a-z0-9-]{2,62})\/?$/);
  return match ? match[1] : '';
}

export default function TenantApp(){
  const {token,identity,message,setMessage,signIn,signOut}=useConsoleSession('tenant');
  const [slug,setSlug]=useState(readSlug);
  const [page,setPage]=useState<Page>('overview');
  const [revision,setRevision]=useState(0);
  useEffect(()=>{
    const onPop=()=>setSlug(readSlug());
    window.addEventListener('popstate', onPop);
    return ()=>window.removeEventListener('popstate', onPop);
  },[]);
  useEffect(()=>{
    if(!identity?.tenants.length)return;
    const known=slug && identity.tenants.some(tenant=>tenant.slug===slug);
    const next=known?slug:slug?'':identity.tenants[0].slug;
    if(!next)return;
    const path='/t/'+next;
    if(window.location.pathname!==path)window.history.replaceState(null,'',path);
  },[identity,slug]);
  const current=identity?.tenants.find(tenant=>tenant.slug===slug)||(slug?undefined:identity?.tenants[0]);
  const selectedTenant=current?.tenant_id||'';
  const session:Session|undefined=current&&token&&identity?{tenantId:selectedTenant,token,role:current.role,subject:identity.subject,revision,
    refresh:()=>setRevision(n=>n+1),notify:setMessage}:undefined;
  if(!identity)return <SignIn area="tenant" message={message} onSignIn={signIn}/>;
  const signedIn=identity;
  function tenantChange(id:string){
    const tenant=signedIn.tenants.find(item=>item.tenant_id===id);
    if(!tenant)return;
    window.history.pushState(null,'','/t/'+tenant.slug);
    setSlug(tenant.slug);setPage('overview');setMessage('');
  }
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
  ):<p>{slug?`No active membership for ${slug}.`:'No tenant membership assigned.'}</p>;
  return <AppShell identity={identity} area="tenant" page={page} tenantId={selectedTenant}
    onPage={setPage} onTenant={tenantChange} onSignOut={signOut} message={message}
    onDismiss={()=>setMessage('')}>{content}</AppShell>;
}
