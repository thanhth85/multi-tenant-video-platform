import { useState } from 'react';
import { AppShell, type Page } from './app/AppShell';
import { useConsoleSession } from './app/useConsoleSession';
import { SignIn } from './app/SignIn';
import { PlatformOverview, TenantDirectory } from './features/platform/PlatformOverview';
import { PlatformAdministration } from './features/platform/PlatformAdministration';

export default function PlatformApp(){
  const {config,token,identity,message,setMessage,signOut}=useConsoleSession('platform');
  const [page,setPage]=useState<Page>('overview');
  if(!identity)return <SignIn area="platform" config={config} message={message}/>;
  const content=page==='operators'?<PlatformAdministration token={token} role={identity.platform_role}/>
    :page==='tenants'?<TenantDirectory token={token}/>:<PlatformOverview token={token}/>;
  return <AppShell identity={identity} area="platform" page={page} tenantId=""
    onPage={setPage} onTenant={()=>{}} onSignOut={signOut} message={message}
    onDismiss={()=>setMessage('')}>{content}</AppShell>;
}
