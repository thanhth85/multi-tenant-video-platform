"""Bounded API load probe; not a camera capacity benchmark."""
import argparse,concurrent.futures,os,time
import httpx
p=argparse.ArgumentParser();p.add_argument('--requests',type=int,default=200);p.add_argument('--concurrency',type=int,default=16)
a=p.parse_args()
if not 1<=a.requests<=100000 or not 1<=a.concurrency<=128:raise SystemExit('Invalid limits')
base=os.environ.get('API_BASE','http://127.0.0.1:8002')
url=base+'/api/v1/tenants/11111111-1111-4111-8111-111111111111/cameras?limit=4'
token=os.environ['ALICE_TOKEN']
def work(_):
    start=time.monotonic()
    with httpx.Client(timeout=15) as client:r=client.get(url,headers={'Authorization':f'Bearer {token}'})
    return r.status_code,(time.monotonic()-start)*1000
start=time.monotonic()
with concurrent.futures.ThreadPoolExecutor(max_workers=a.concurrency) as pool:results=list(pool.map(work,range(a.requests)))
latency=sorted(x[1] for x in results)
print({'requests':len(results),'ok':sum(s==200 for s,_ in results),'elapsed_s':round(time.monotonic()-start,2),
       'p50_ms':round(latency[len(latency)//2],1),'p95_ms':round(latency[int(len(latency)*.95)-1],1)})
