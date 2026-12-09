import { useState } from 'react';
import { AppShell, type Page } from '../../shared/app/AppShell';
import { useConsoleSession } from '../../shared/app/useConsoleSession';
import { SignIn } from '../../shared/app/SignIn';
import { PlatformOverview, TenantDirectory } from './features/platform/PlatformOverview';
import { PlatformAdministration } from './features/platform/PlatformAdministration';
import { Subscriptions } from './features/platform/Subscriptions';

export default function PlatformApp(){
  const {config,token,identity,message,setMessage,signOut}=useConsoleSession('platform');
  const [page,setPage]=useState<Page>('overview');
  if(!identity)return <SignIn area="platform" config={config} message={message}/>;
  const content=page==='operators'?<PlatformAdministration token={token} role={identity.platform_role}/>
    :page==='subscriptions'?<Subscriptions token={token}/>
    :page==='tenants'?<TenantDirectory token={token}/>:<PlatformOverview token={token}/>;
  return <AppShell identity={identity} area="platform" page={page} tenantId=""
    onPage={setPage} onTenant={()=>{}} onSignOut={signOut} message={message}
    onDismiss={()=>setMessage('')}>{content}</AppShell>;
}
