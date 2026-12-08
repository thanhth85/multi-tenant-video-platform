import { memo, useState } from 'react';
import type { Camera } from '../../../shared/api/client';
import type { Session } from '../../../shared/types';
import { useVisibleStream } from '../hooks/useVisibleStream';
import { useWebRtc } from '../hooks/useWebRtc';

function VideoTile({ camera, session }: { camera: Camera; session: Session }) {
  const [attempt, retry] = useState(0);
  const { container, visible } = useVisibleStream();
  const { video, state, error } = useWebRtc(session.tenantId,camera.id,session.token,visible,attempt);
  return <article ref={container} className="tile"><h3>{camera.name}</h3>
    <video ref={video} autoPlay muted playsInline controls />
    <p aria-live="polite">{state}{error && `: ${error}`}</p><small>{camera.stream_path}</small>
    <div>{camera.target_fps} FPS configured · source {camera.status} <button onClick={() => retry(n => n+1)}>Retry</button></div>
  </article>;
}
export default memo(VideoTile,(a,b) => a.camera.id===b.camera.id && a.camera.name===b.camera.name &&
  a.camera.stream_path===b.camera.stream_path && a.camera.status===b.camera.status &&
  a.camera.target_fps===b.camera.target_fps && a.session.tenantId===b.session.tenantId &&
  a.session.token===b.session.token && a.session.revision===b.session.revision);
