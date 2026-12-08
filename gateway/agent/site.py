"""Pilot site connector. A bounded process per assigned source, not a 500k-camera design."""
import json, os, subprocess, threading, time
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit
import httpx
import psutil
from prometheus_client import Gauge, Counter, start_http_server

API=os.environ.get('API_BASE','http://backend:8000').rstrip('/')
RTSP=os.environ.get('MEDIA_RTSP_BASE','rtsp://mediamtx:8554').rstrip('/')
TENANT=os.environ.get('GATEWAY_TENANT_ID','')
IDENT=os.environ.get('GATEWAY_ID','')
SECRET=os.environ.get('GATEWAY_SECRET','')
MAX=int(os.environ.get('GATEWAY_MAX_CHANNELS','16'))
SPOOL=Path(os.environ.get('GATEWAY_SPOOL','/spool'))
CREDENTIALS_FILE=os.environ.get('GATEWAY_CREDENTIALS_FILE','')

def source_with_local_secret(camera_id,url):
    """Resolve camera credentials only at site; control plane stores no RTSP password."""
    if not CREDENTIALS_FILE:return url
    data=json.loads(Path(CREDENTIALS_FILE).read_text(encoding='utf-8'))
    credentials=data.get(str(camera_id))
    if not credentials:return url
    parts=urlsplit(url)
    if parts.username or parts.password:raise ValueError('Credential in central RTSP URL')
    user=quote(credentials['username'],safe='');password=quote(credentials['password'],safe='')
    return urlunsplit((parts.scheme,f'{user}:{password}@{parts.netloc}',parts.path,parts.query,''))
CHANNELS=Gauge('gateway_channels','Channels by connection state',['state'])
POLL_ERRORS=Counter('gateway_poll_errors_total','Control or source poll errors')
FFMPEG_RSS=Gauge('gateway_ffmpeg_rss_bytes','Aggregate resident bytes of site FFmpeg workers')

class Channel:
    def __init__(self, camera):
        self.camera=camera;self.process=None;self.last_progress=0;self.next_retry=0;self.retries=0
        self.state='reconnecting';self.detail='Starting';self.reader=None

    def command(self):
        c=self.camera
        dest=f'{RTSP.replace("rtsp://", "rtsp://gw_"+IDENT+":"+quote(SECRET,safe="")+"@",1)}/{c["stream_path"]}'
        args=['ffmpeg','-hide_banner','-loglevel','warning','-nostdin',
              '-stats_period','1','-progress','pipe:1','-rtsp_transport','tcp',
              '-rw_timeout','8000000','-i',source_with_local_secret(c['id'],c['source_url']),'-an']
        if c['target_fps']==30 and (c['width'],c['height'])==(640,360):
            args+=['-c:v','copy']
        else:
            args+=['-vf',f'fps={c["target_fps"]},scale={c["width"]}:{c["height"]}',
                   '-c:v','libx264','-preset','veryfast','-tune','zerolatency','-pix_fmt','yuv420p']
        return args+['-f','rtsp','-rtsp_transport','tcp',dest]

    def start(self):
        self.stop()
        process=subprocess.Popen(self.command(),stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1)
        self.process=process
        self.last_progress=time.monotonic();self.state='reconnecting';self.detail='Awaiting output frames'
        def read():
            for line in process.stdout:
                if self.process is process and line.startswith('frame=') and int(line.split('=',1)[1].strip() or '0')>0:
                    self.last_progress=time.monotonic();self.state='connected';self.detail='FFmpeg output frames advancing'
        self.reader=threading.Thread(target=read,daemon=True);self.reader.start()

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        self.process=None

    def tick(self):
        now=time.monotonic()
        if self.process and self.process.poll() is None and now-self.last_progress<=8:return
        if self.process:
            self.detail=('No output frame for 8s' if self.process.poll() is None else
                         f'FFmpeg exited {self.process.returncode}')
            self.stop();self.state='disconnected';self.retries+=1
            self.next_retry=now+min(30,2**min(self.retries-1,5))
        if now>=self.next_retry:
            try:self.start()
            except (OSError,ValueError,KeyError) as exc:
                self.state='disconnected';self.detail=str(exc)[:250]
                self.retries+=1;self.next_retry=now+min(30,2**min(self.retries-1,5))

class Agent:
    def __init__(self):
        if not all((TENANT,IDENT,SECRET)):raise RuntimeError('Gateway identity required')
        self.channels={};self.client=httpx.Client(timeout=8,headers={'X-Gateway-Secret':SECRET})
        SPOOL.mkdir(parents=True,exist_ok=True)
        self.journal=SPOOL/'health.jsonl'

    def request(self,method,action,**kwargs):
        url=f'{API}/internal/gateways/{TENANT}/{IDENT}/{action}'
        response=self.client.request(method,url,**kwargs);response.raise_for_status();return response.json()

    def poll(self):
        cameras=self.request('GET','config')['cameras']
        if len(cameras)>MAX:raise RuntimeError(f'Gateway capacity {MAX} exceeded')
        desired={str(c['id']):c for c in cameras}
        for key in set(self.channels)-set(desired):self.channels.pop(key).stop()
        for key,camera in desired.items():
            old=self.channels.get(key)
            if old is None:self.channels[key]=Channel(camera)
            elif old.camera['config_revision']!=camera['config_revision']:
                old.stop();self.channels[key]=Channel(camera)
        for channel in self.channels.values():channel.tick()
        data={'channels':[{'camera_id':key,'state':c.state,'detail':c.detail}
                          for key,c in self.channels.items()],
              'spool_bytes':self.journal.stat().st_size if self.journal.exists() else 0}
        try:self.request('POST','heartbeat',json=data)
        except (httpx.HTTPError,OSError):
            if self.journal.exists() and self.journal.stat().st_size>10_000_000:
                self.journal.replace(SPOOL/'health.previous.jsonl')
            with self.journal.open('a',encoding='utf-8') as f:f.write(json.dumps(data)+'\n')
        else:
            # Reconciliation is state based; the server stores only transitions, and the
            # current heartbeat supersedes offline snapshots.
            self.journal.write_text('',encoding='utf-8')

    def run(self):
        start_http_server(9101)
        try:
            while True:
                try:self.poll()
                except (httpx.HTTPError,OSError,RuntimeError) as exc:
                    POLL_ERRORS.inc();print(f'gateway poll: {exc}',flush=True)
                for state in ('connected','disconnected','reconnecting'):
                    CHANNELS.labels(state).set(sum(c.state==state for c in self.channels.values()))
                rss=0
                for channel in self.channels.values():
                    if channel.process and channel.process.poll() is None:
                        try:rss+=psutil.Process(channel.process.pid).memory_info().rss
                        except psutil.Error:pass
                FFMPEG_RSS.set(rss)
                time.sleep(3)
        finally:
            for channel in self.channels.values():channel.stop()

if __name__=='__main__':Agent().run()
