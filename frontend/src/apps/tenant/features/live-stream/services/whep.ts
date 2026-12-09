/** A WHEP session owns its peer, resource, abort signal and media tracks. */
export async function openWhep(url: string, token: string, video: HTMLVideoElement,
  signal: AbortSignal, onLost: () => void): Promise<() => void> {
  const pc = new RTCPeerConnection();
  let resource = '';
  let closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    pc.ontrack = null;
    pc.onconnectionstatechange = null;
    video.srcObject = null;
    pc.getReceivers().forEach(receiver => receiver.track?.stop());
    pc.close();
    if (resource) void fetch(resource, { method: 'DELETE', headers: { Authorization: `Bearer ${token}` } }).catch(() => {});
  };
  signal.addEventListener('abort', close, { once: true });
  try {
    pc.ontrack = event => { if (!signal.aborted) video.srcObject = event.streams[0]; };
    pc.onconnectionstatechange = () => {
      if (!closed && (pc.connectionState === 'failed' || pc.connectionState === 'disconnected')) onLost();
    };
    pc.addTransceiver('video', { direction: 'recvonly' });
    await pc.setLocalDescription(await pc.createOffer());
    if (pc.iceGatheringState !== 'complete') await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => { cleanup(); reject(Error('ICE timeout')); }, 8000);
      const check = () => { if (pc.iceGatheringState === 'complete') { cleanup(); resolve(); } };
      const abort = () => { cleanup(); reject(Error('Session cancelled')); };
      const cleanup = () => { clearTimeout(timer); pc.removeEventListener('icegatheringstatechange', check); signal.removeEventListener('abort', abort); };
      pc.addEventListener('icegatheringstatechange', check);
      signal.addEventListener('abort', abort, { once: true });
      check();
    });
    const response = await fetch(url, { method: 'POST', signal, headers: {
      'Content-Type': 'application/sdp', Authorization: `Bearer ${token}` }, body: pc.localDescription!.sdp });
    if (!response.ok) throw Error(`WHEP HTTP ${response.status}`);
    resource = new URL(response.headers.get('Location') || url, url).href;
    const answer = await response.text();
    if (!signal.aborted) await pc.setRemoteDescription({ type: 'answer', sdp: answer });
    if (signal.aborted) throw Error('Session cancelled');
    return close;
  } catch (error) { close(); throw error; }
}
