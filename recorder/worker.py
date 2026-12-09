"""Reconcile completed MediaMTX fMP4 segments with object storage and the ledger."""
import hashlib, os, re, subprocess, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID
from minio import Minio
import psycopg
from psycopg.rows import dict_row
from prometheus_client import Counter, Gauge, start_http_server

ROOT=Path(os.environ.get('RECORD_SPOOL','/recordings')).resolve()
DSN=os.environ.get('WORKER_DATABASE_URL','')
BUCKET=os.environ.get('OBJECT_BUCKET','recordings')
SEGMENT=re.compile(r'^(\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-\d{6})\.mp4$')
WAIT=int(os.environ.get('SEGMENT_SETTLE_SECONDS','15'))
UPLOADED=Counter('recorder_uploaded_segments_total','Committed recording segments')
UPLOAD_BYTES=Counter('recorder_uploaded_bytes_total','Committed recording bytes')
ERRORS=Counter('recorder_errors_total','Recorder errors')
PENDING=Gauge('recorder_spool_segments','Segments pending upload')

def parse_segment(path):
    try:
        relative=path.resolve().relative_to(Path(ROOT).resolve())
        if len(relative.parts)!=4 or relative.parts[0]!='t' or not SEGMENT.fullmatch(relative.name):return None
        tenant=UUID(relative.parts[1]);stamp=datetime.strptime(SEGMENT.fullmatch(relative.name).group(1),
            '%Y-%m-%d_%H-%M-%S-%f').replace(tzinfo=timezone.utc)
        return tenant,relative.parts[2],stamp
    except (ValueError,OverflowError):return None

def duration(path):
    result=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration',
                           '-of','default=noprint_wrappers=1:nokey=1',str(path)],
                          capture_output=True,text=True,timeout=15,check=True)
    return max(0.001,float(result.stdout.strip()))

def object_client():
    return Minio(os.environ.get('OBJECT_ENDPOINT','minio:9000'),
                 access_key=os.environ['OBJECT_ACCESS_KEY'],secret_key=os.environ['OBJECT_SECRET_KEY'],
                 secure=False)

def eligible(conn,tenant,camera,starts,ends):
    p=conn.execute('''SELECT version,record_mode,retention_days FROM tenant_policies
        WHERE tenant_id=%s AND effective_at<=%s ORDER BY effective_at DESC,version DESC LIMIT 1''',
        (tenant,starts)).fetchone()
    if not p:return None
    if p['record_mode']=='event' and not conn.execute('''SELECT 1 FROM recording_events
        WHERE tenant_id=%s AND camera_id=%s AND starts_at<%s AND ends_at>%s LIMIT 1''',
        (tenant,camera,ends,starts)).fetchone():return None
    return p

def apply_segment(conn,storage,path):
    info=parse_segment(path)
    if not info:return False
    tenant,slug,starts=info
    # Do not ingest a file currently open by MediaMTX.
    if time.time()-path.stat().st_mtime<WAIT:return False
    try:ends=starts+timedelta(seconds=duration(path))
    except (subprocess.CalledProcessError,ValueError,subprocess.TimeoutExpired):return False
    with conn.transaction():
        camera=conn.execute('SELECT id FROM cameras WHERE tenant_id=%s AND stream_path=%s',
                            (tenant,f't/{tenant}/{slug}')).fetchone()
        if not camera:return False
        p=eligible(conn,tenant,camera['id'],starts,ends)
        if not p:
            path.unlink(missing_ok=True);return True
        key=f'tenants/{tenant}/streams/{camera["id"]}/{starts:%Y/%m/%d/%H}/{path.name}'
        existing=conn.execute('SELECT id FROM recordings WHERE tenant_id=%s AND object_key=%s',
                              (tenant,key)).fetchone()
        if existing:
            path.unlink(missing_ok=True);return True
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    size=path.stat().st_size
    if size==0:return False
    if not storage.bucket_exists(BUCKET):storage.make_bucket(BUCKET)
    storage.fput_object(BUCKET,key,str(path),metadata={'sha256':digest.hexdigest()})
    with conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(str(tenant),))
        # The deterministic object key makes replay after a crash idempotent.
        added=conn.execute('''INSERT INTO recordings(tenant_id,camera_id,object_key,sha256,size_bytes,
            starts_at,ends_at,policy_version,retention_until)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT(tenant_id,object_key) DO NOTHING RETURNING id''',
            (tenant,camera['id'],key,digest.hexdigest(),size,starts,ends,p['version'],
             ends+timedelta(days=p['retention_days']))).fetchone()
        if added:
            conn.execute('''INSERT INTO usage_events(tenant_id,event_key,camera_id,occurred_at,
                hot_delta_bytes,policy_version) VALUES(%s,%s,%s,%s,%s,%s)
                ON CONFLICT(tenant_id,event_key) DO NOTHING''',
                (tenant,f'record:{key}',camera['id'],ends,size,p['version']))
            conn.execute('''INSERT INTO usage_balances(tenant_id,hot_bytes,last_storage_event_at)
                VALUES(%s,%s,%s) ON CONFLICT(tenant_id) DO UPDATE SET
                hot_bytes=usage_balances.hot_bytes+EXCLUDED.hot_bytes,
                last_storage_event_at=GREATEST(usage_balances.last_storage_event_at,EXCLUDED.last_storage_event_at)''',
                (tenant,size,ends))
            UPLOADED.inc();UPLOAD_BYTES.inc(size)
    path.unlink(missing_ok=True)
    return True

def retention(conn,storage):
    rows=conn.execute('''SELECT id,tenant_id,camera_id,object_key,size_bytes,policy_version
        FROM recordings WHERE state='ready' AND NOT legal_hold AND retention_until<now()
        ORDER BY retention_until LIMIT 100''').fetchall()
    for row in rows:
        with conn.transaction():
            conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(str(row['tenant_id']),))
            current=conn.execute('''SELECT id FROM recordings WHERE id=%s AND state='ready'
                AND NOT legal_hold AND retention_until<now() FOR UPDATE''',(row['id'],)).fetchone()
            if not current:continue
            # Hold the row lock while deleting: legal hold cannot race an object deletion.
            # A crash after remote delete but before commit is retried safely.
            storage.remove_object(BUCKET,row['object_key'])
            updated=conn.execute('''UPDATE recordings SET state='deleted' WHERE id=%s
                AND state='ready' AND NOT legal_hold AND retention_until<now() RETURNING id''',
                (row['id'],)).fetchone()
            if updated:
                conn.execute('''INSERT INTO usage_events(tenant_id,event_key,camera_id,occurred_at,
                    hot_delta_bytes,policy_version) VALUES(%s,%s,%s,now(),%s,%s)
                    ON CONFLICT(tenant_id,event_key) DO NOTHING''',
                    (row['tenant_id'],f'delete:{row["object_key"]}',row['camera_id'],
                     -row['size_bytes'],row['policy_version']))
                conn.execute('''UPDATE usage_balances SET hot_bytes=GREATEST(0,hot_bytes-%s),
                    last_storage_event_at=now() WHERE tenant_id=%s''',
                    (row['size_bytes'],row['tenant_id']))

def run():
    if not DSN:raise RuntimeError('WORKER_DATABASE_URL required')
    ROOT.mkdir(parents=True,exist_ok=True)
    start_http_server(9103)
    storage=object_client()
    while True:
        try:
            with psycopg.connect(DSN,row_factory=dict_row) as conn:
                paths=list(ROOT.glob('t/*/*/*.mp4'));PENDING.set(len(paths))
                for path in paths:
                    try:apply_segment(conn,storage,path)
                    except Exception as exc:
                        ERRORS.inc();print(f'recorder segment {path.name}: {exc}',flush=True)
                retention(conn,storage)
        except Exception as exc:ERRORS.inc();print(f'recorder: {exc}',flush=True)
        time.sleep(5)

if __name__=='__main__':run()
