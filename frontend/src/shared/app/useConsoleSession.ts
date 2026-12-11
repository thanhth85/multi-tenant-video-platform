import { useEffect, useState } from 'react';
import { request, type Config, type Identity } from '../api/client';
import { parseConfig, parseIdentity } from '../api/validate';
import { completeLogin, refreshAccess, type AccessSession } from './auth';

export function useConsoleSession(area:'platform'|'tenant') {
  const [config,setConfig]=useState<Config>();
  const [session,setSession]=useState<AccessSession>();
  const [identity,setIdentity]=useState<Identity>();
  const [message,setMessage]=useState('Sign in to select a workspace.');
  useEffect(()=>{let active=true;
    void (async()=>{try{
      const prefix='/api/v1/'+area;
      const response=await fetch(prefix+'/config');
      if(!response.ok)throw Error('Backend unavailable');
      const cfg=parseConfig(await response.json());if(!active)return;setConfig(cfg);
      const access=await completeLogin(cfg);if(!active||!access)return;
      const me=parseIdentity(await request<unknown>(area,prefix+'/me',access.accessToken),area);
      if(!active)return;setSession(access);setIdentity(me);setMessage('');
    }catch(error){if(active)setMessage((error as Error).message);}})();
    return()=>{active=false;};},[area]);
  useEffect(()=>{
    if(!config||!session)return;
    const wait=Math.max(5000, session.expiresAt-Date.now()-60_000);
    let active=true;
    const timer=window.setTimeout(()=>{
      const renew=session.refreshToken
        ? refreshAccess(config, session.refreshToken)
        : Promise.reject(new Error('Sign-in expired. Sign in again.'));
      void renew.then(next=>{if(active)setSession(next);}).catch(error=>{
        if(!active)return;
        setSession(undefined);setIdentity(undefined);
        setMessage((error as Error).message);
      });
    }, wait);
    return()=>{active=false;window.clearTimeout(timer);};
  },[config,session]);
  function signOut(){setSession(undefined);setIdentity(undefined);
    setMessage('Signed out locally. Sign in again to refresh the session.');}
  return {config,token:session?.accessToken||'',identity,message,setMessage,signOut};
}
