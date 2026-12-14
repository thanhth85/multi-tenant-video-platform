import { useState } from 'react';
import { AppShell, type Page } from '../../shared/app/AppShell';
import { useConsoleSession } from '../../shared/app/useConsoleSession';
import { SignIn } from '../../shared/app/SignIn';
import { PlatformOverview, TenantDirectory } from './features/platform/PlatformOverview';
import { Accounts } from './features/platform/Accounts';
import { Subscriptions } from './features/platform/Subscriptions';

export default function PlatformApp(){
  const {token,identity,message,setMessage,signIn,signOut}=useConsoleSession('platform');
  const [page,setPage]=useState<Page>('overview');
  if(!identity)return <SignIn area="platform" message={message} onSignIn={signIn}/>;
  const content=page==='operators'?<Accounts token={token} role={identity.platform_role} subject={identity.subject}/>
    :page==='subscriptions'?<Subscriptions token={token}/>
    :page==='tenants'?<TenantDirectory token={token}/>:<PlatformOverview token={token}/>;
  return <AppShell identity={identity} area="platform" page={page} tenantId=""
    onPage={setPage} onTenant={()=>{}} onSignOut={signOut} message={message}
    onDismiss={()=>setMessage('')}>{content}</AppShell>;
}
