import { useEffect, useState } from 'react';
import { request, type Config, type Identity } from '../api/client';
import { parseConfig, parseIdentity } from '../api/validate';
import { completeLogin } from './auth';

export function useConsoleSession(area:'platform'|'tenant') {
  const [config,setConfig]=useState<Config>();
  const [token,setToken]=useState('');
  const [identity,setIdentity]=useState<Identity>();
  const [message,setMessage]=useState('Sign in to select a workspace.');
  useEffect(()=>{let active=true;
    void (async()=>{try{
      const prefix='/api/v1/'+area;
      const response=await fetch(prefix+'/config');
      if(!response.ok)throw Error('Backend unavailable');
      const cfg=parseConfig(await response.json());if(!active)return;setConfig(cfg);
      const access=await completeLogin(cfg);if(!active||!access)return;
      const me=parseIdentity(await request<unknown>(area,prefix+'/me',access),area);
      if(!active)return;setToken(access);setIdentity(me);setMessage('');
    }catch(error){if(active)setMessage((error as Error).message);}})();
    return()=>{active=false;};},[area]);
  function signOut(){setToken('');setIdentity(undefined);
    setMessage('Signed out locally. Sign in again to refresh the session.');}
  return {config,token,identity,message,setMessage,signOut};
}
