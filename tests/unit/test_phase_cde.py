"""Offline invariant checks for routing, site command, segment parsing and placement."""
import importlib.util, tempfile
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import UUID
from fastapi import HTTPException
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend.shared.auth import route_grant as routes
from backend.shared.config import settings
from gateway.agent.detector import Detection
from gateway.agent import site
from backend.tenant.domain.camera import validate_rtsp_url

TENANT='11111111-1111-4111-8111-111111111111'
CAMERA='10000000-0000-4000-8000-000000000005'
PATH=f't/{TENANT}/edge1'
with patch.object(settings,'ROUTE_SIGNING_SECRET','test-route-signing-secret-with-32-plus-bytes'):
    token=routes.issue(TENANT,CAMERA,PATH,'alice',30)
    assert routes.verify(token,PATH,TENANT,CAMERA)['sub']=='alice'
    for changed in ((PATH+'-other',TENANT,CAMERA),(PATH,'22222222-2222-4222-8222-222222222222',CAMERA)):
        try:routes.verify(token,*changed)
        except HTTPException as exc:assert exc.status_code==403
        else:raise AssertionError('Route grant escaped its scope')
now=datetime.now(timezone.utc)
assert Detection(UUID(CAMERA),now,now+timedelta(seconds=1),'motion').payload()
with patch.object(site,'SECRET','secret'),patch.object(site,'IDENT','30000000-0000-4000-8000-000000000001'),patch.object(site,'RTSP','rtsp://mediamtx:8554'):
    c=site.Channel({'id':CAMERA,'source_url':'rtsp://camera/Streaming/Channels/101','stream_path':PATH,
                    'target_fps':30,'width':640,'height':360,'config_revision':1})
    assert '-c:v' in c.command() and c.command()[c.command().index('-c:v')+1]=='copy'
    assert c.command()[-1].startswith('rtsp://gw_30000000-0000-4000-8000-000000000001:secret@')
    c.camera['target_fps']=5
    assert any('fps=5' in x for x in c.command())
assert validate_rtsp_url('rtsp://camera/Streaming/Channels/101')
try:validate_rtsp_url('rtsp://admin:password@camera/Streaming/Channels/101')
except ValueError:pass
else:raise AssertionError('Central camera URL stored a password')

spec=importlib.util.spec_from_file_location('placement',Path(__file__).resolve().parents[2]/'media-controller/worker.py')
placement=importlib.util.module_from_spec(spec);spec.loader.exec_module(placement)
assert placement.choose('c',[{'id':'a','capacity':1},{'id':'b','capacity':2}],{'a':1,'b':0})=='b'
assert placement.choose('c',[{'id':'a','capacity':1}],{'a':1}) is None
spec=importlib.util.spec_from_file_location('recorder_worker',Path(__file__).resolve().parents[2]/'recorder/worker.py')
recorder=importlib.util.module_from_spec(spec);spec.loader.exec_module(recorder)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);f=root/'t'/TENANT/'edge1'/'2026-12-01_12-30-00-000000.mp4'
    f.parent.mkdir(parents=True);f.write_bytes(b'test')
    with patch.object(recorder,'ROOT',root):
        assert recorder.parse_segment(f)==(UUID(TENANT),'edge1',datetime(2026,12,1,12,30,tzinfo=timezone.utc))
        assert recorder.parse_segment(root/'wrong.mp4') is None
print('Phase C–E route scope, detector contract, FFmpeg modes, placement and path parsing: PASS')
