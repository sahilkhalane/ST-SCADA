import asyncio,time,logging,math,random
from app.database.db import engine,rows,scalar,now
from app.services.readings import record,sample
from app.repositories.config import configs
from app.connectors.readonly import poll
def simulate(t,stamp,scenario):
 tick=stamp.timestamp()
 lo=t["min_value"];hi=t["max_value"];span=hi-lo
 wave=math.sin(tick/11+sum(map(ord,t['id'])))+.32*math.sin(tick/3)+random.uniform(-.18,.18)
 value=lo+span*(.5+.24*wave)
 if t['sim_pattern']=='walk':value=min(hi,max(lo,(t.get('current_value') or lo+span*.5)+random.uniform(-.02,.02)*span))
 if t['sim_pattern']=='random':value=random.uniform(lo,hi)
 if t['tag_type']=='digital' or t['sim_pattern']=='bool':value=float(random.random()<.95)
 if 'demo_value' in t:
  value=t['demo_value']+wave*t.get("swing",0)
  if t['id']=='pressure' and scenario in ('warning','critical','mixed'):value=(12.85 if scenario=='warning' else 14.25)+wave*.09
  if t['id']=='return-temp' and scenario in ('warning','mixed'):value=94+wave*.5
 if scenario=='lost' or (scenario=='offline' and t["external_id"]=='1'):return sample(t,None,stamp,"simulation","lost" if scenario=="lost" else "offline")
 return sample(t,round(value,4),stamp,"simulation")
async def cycle(s,mode,stamp):
 async with engine.begin() as c:
  tags=await configs(c,"tags",s)
  await record(c,s,[simulate(t,stamp,mode) for t in tags],{t["id"]:t for t in tags})
async def acquire(d):
 async with engine.begin() as c:tags=await configs(c,'tags',d['site_id'],device=d['id'])
 data=await poll(d,tags)
 async with engine.begin() as c:
  if not await scalar(c,"select simulator_enabled from settings where site_id=:s",s=d['site_id']):
   await record(c,d['site_id'],data,{t['id']:t for t in tags})
async def safe(job):
 try:await job
 except Exception:logging.exception("Acquisition failure")
async def worker():
 async with engine.connect() as leader:
  if not await scalar(leader,"select pg_try_advisory_lock(479205)"):raise SystemExit("Acquisition already running")
  await leader.commit()
  due={};jobs={};refresh=0
  while True:
   clock=time.monotonic()
   if clock>=refresh:
    sites=await rows(leader,"select * from settings")
    devices=await configs(leader,"devices")
    await leader.commit()
    refresh=clock+1
   simulated={s['site_id']:s['scenario'] for s in sites if s['simulator_enabled']}
   work=[('site'+s,1,lambda s=s,m=m:cycle(s,m,now())) for s,m in simulated.items()]
   work.extend(('device'+d['id'],d['poll_interval_ms']/1000,lambda d=d:acquire(d)) for d in devices if d['site_id'] not in simulated and d["connector"]!="none")
   for k,interval,job in work:
    if clock>=due.get(k,0) and (k not in jobs or jobs[k].done()):
     due[k]=max(due.get(k,clock)+interval,clock+interval*.5)
     jobs[k]=asyncio.create_task(safe(job()))
   await asyncio.sleep(.04)
if __name__=='__main__':asyncio.run(worker())
