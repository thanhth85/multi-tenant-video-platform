"""Fault-controllable private RTSP source for the site gateway integration test."""
import subprocess,time
from pathlib import Path
root=Path('/app/videos')
while True:
    clips=sorted(p for p in root.rglob('*') if p.suffix.lower()=='.mp4')
    if not clips:
        print('No MP4 fixture; generate samples first',flush=True);time.sleep(5);continue
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-re','-stream_loop','-1',
         '-i',str(clips[0]),'-an','-c:v','copy','-f','rtsp','-rtsp_transport','tcp',
         'rtsp://source-mediamtx:8554/edge1']
    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL)
    print(f'private fixture publisher PID {proc.pid}',flush=True)
    proc.wait();time.sleep(2)
