import { useEffect, useRef, useState } from 'react';
import { api } from '../../../shared/api/client';
import type { StreamState } from '../../../shared/types';
import { openWhep } from '../services/whep';

type Route = { whep_url: string; token: string };
export function useWebRtc(tenantId: string, cameraId: string, accessToken: string, visible: boolean, attempt: number) {
  const video = useRef<HTMLVideoElement>(null);
  const [state, setState] = useState<StreamState>('idle');
  const [error, setError] = useState('');
  useEffect(() => {
    if (!visible) { setState('idle'); return; }
    const abort = new AbortController();
    let dispose: (() => void) | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let frameTimer: ReturnType<typeof setTimeout> | undefined;
    let retries = 0;
    let played = false;
    const element=video.current;
    const onPlaying=()=>{if(!abort.signal.aborted){played=true;
      if(frameTimer)clearTimeout(frameTimer);
      retries=0;setState('playing');setError('');
    }};
    element?.addEventListener('playing',onPlaying);
    function retry(reason: string) {
      if (abort.signal.aborted) return;
      if (timer)clearTimeout(timer);
      if (frameTimer)clearTimeout(frameTimer);
      dispose?.();dispose=undefined;
      played=false;
      setError(reason);retries++;
      setState(retries>=6?'offline':'reconnecting');
      if (retries<6) timer=setTimeout(() => void connect(),Math.min(30000,1000*2**(retries-1)));
    }
    async function connect() {
      try {
        setState(retries ? 'reconnecting' : 'connecting');
        const route = await api<Route>(`/api/tenants/${tenantId}/cameras/${cameraId}/route`, accessToken);
        if (abort.signal.aborted || !video.current) return;
        dispose = await openWhep(route.whep_url, route.token, video.current, abort.signal,
          () => retry('WebRTC connection lost'));
        if (!abort.signal.aborted && !played) frameTimer=setTimeout(() => retry('No decoded video after 8 seconds'),8000);
      } catch (err) {
        if (abort.signal.aborted) return;
        const reason = (err as Error).message;
        setError(reason);
        if (/HTTP (401|403|404)/.test(reason)) { setState('error'); return; }
        retry(reason);
      }
    }
    void connect();
    return () => { abort.abort(); if (timer) clearTimeout(timer); if(frameTimer)clearTimeout(frameTimer);
      element?.removeEventListener('playing',onPlaying);dispose?.(); };
  }, [tenantId, cameraId, accessToken, visible, attempt]);
  return { video, state, error };
}
