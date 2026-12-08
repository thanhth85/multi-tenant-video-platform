"""Four scoped RTSP fixture streams for the tenant pilot, not a production gateway."""
import os
from pathlib import Path
import subprocess
import time
import json
import threading
from urllib.request import Request, urlopen
from urllib.error import URLError
from urllib.parse import quote

from gateway.fixtures.media import compatible

TENANT='11111111-1111-4111-8111-111111111111'
FILES=sorted(p for p in Path(__file__).resolve().parents[2] / 'videos'.rglob('*') if p.suffix.lower() in ('.mp4','.mov','.mkv','.avi'))
secret=os.environ.get('MEDIA_PUBLISH_SECRET','')
api=os.environ.get('API_BASE','http://backend:8000').rstrip('/')
if not secret or not FILES:
    raise SystemExit('Set MEDIA_PUBLISH_SECRET and place sample clips under videos/')
processes={}
last_frame={}
started={}

def report(n,state,detail):
    camera_id=f'10000000-0000-4000-8000-{n:012d}'
    request=Request(f'{api}/internal/publishers/{TENANT}/{camera_id}/heartbeat',
        data=json.dumps({'state':state,'detail':detail}).encode(),method='POST',
        headers={'Content-Type':'application/json','X-Publisher-Secret':secret})
    try:
        with urlopen(request,timeout=2):pass
    except (URLError,TimeoutError) as exc:
        print(f'demo{n} heartbeat: {exc}',flush=True)

def progress(n,process):
    if process.stdout is None:return
    for line in process.stdout:
        if line.startswith('frame='):
            try:frame=int(line.split('=',1)[1].strip())
            except ValueError:continue
            if frame>0 and processes.get(n) is process:last_frame[n]=time.monotonic()

try:
    while True:
        for n in range(1,5):
            old=processes.get(n)
            now=time.monotonic()
            if old and old.poll() is None and now-last_frame.get(n,started[n])<=8:
                state='connected' if n in last_frame else 'reconnecting'
                report(n,state,'Publisher output frames advancing' if state=='connected' else 'Awaiting first frame')
                continue
            if old:
                state='decoder_stalled' if old.poll() is None else 'disconnected'
                report(n,state,'No output frame within 8 seconds' if state=='decoder_stalled' else 'FFmpeg exited')
                if old.poll() is None:
                    old.terminate()
                    try:old.wait(timeout=3)
                    except subprocess.TimeoutExpired:old.kill();old.wait()
                old.stdout and old.stdout.close()
                last_frame.pop(n,None)
            source=FILES[(n-1)%len(FILES)]
            mode_copy=compatible(source)
            command=['ffmpeg','-hide_banner','-loglevel','error','-nostdin',
                     '-stats_period','1','-progress','pipe:1','-re',
                     '-stream_loop','-1','-i',str(source),'-an']
            if mode_copy:
                command+=['-c:v','copy']
            else:
                command+=['-vf','fps=30,scale=640:360','-c:v','libx264','-profile:v','baseline',
                          '-preset','veryfast','-tune','zerolatency','-pix_fmt','yuv420p','-g','30','-bf','0']
            destination=(f'rtsp://publisher:{quote(secret,safe="")}@mediamtx:8554/'
                         f't/{TENANT}/demo{n}')
            command+=['-f','rtsp','-rtsp_transport','tcp',destination]
            processes[n]=subprocess.Popen(command,stdin=subprocess.DEVNULL,
                                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            started[n]=time.monotonic()
            threading.Thread(target=progress,args=(n,processes[n]),daemon=True).start()
            report(n,'reconnecting','Publisher started; awaiting first frame')
            print(f'demo{n}: publisher PID {processes[n].pid}, mode={"copy" if mode_copy else "transcode"}',flush=True)
        time.sleep(3)
except KeyboardInterrupt:
    pass
finally:
    for process in processes.values():
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=3)
            except subprocess.TimeoutExpired:process.kill();process.wait()
