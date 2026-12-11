import asyncio
from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from .models import Draft
from .config import settings


def candidates(plan, now):
    today=now.date()
    if plan.day=='today': days=[today]
    elif plan.day=='tomorrow': days=[today+timedelta(days=1)]
    elif plan.day=='weekend':
        sat=today+timedelta(days=(5-today.weekday())%7) if today.weekday()!=6 else today-timedelta(days=1)
        days=[sat,sat+timedelta(days=1)]
    else:
        monday=today+timedelta(days=7-today.weekday())
        days=[monday+timedelta(days=i) for i in range(7)]
    for day in days:
        for hour in range(plan.after_hour,23):
            for minute in (0,30):
                a=datetime.combine(day,time(hour,minute),now.tzinfo)
                utc=a.astimezone(timezone.utc)
                if utc.astimezone(now.tzinfo).replace(tzinfo=None)!=a.replace(tzinfo=None): continue
                b=(utc+timedelta(hours=plan.duration_hours)).astimezone(now.tzinfo)
                if utc<=now.astimezone(timezone.utc) or b.date()!=day or b.time()>time(23): continue
                yield a,b

async def schedule(client,q,now):
    result={'draft':None,'sources':[],'slots':[],'usage':{'input_tokens':0,'output_tokens':0}}
    if settings.mock_mode: return dict(result,answer='Mock mode: live availability is not checked.')
    plan=q.planning
    friends=await client.friends()
    guests=[{'userId':str(x['userId']),'displayName':x.get('displayName') or 'Friend'} for x in friends if str(x['userId'])!=client.p.user_id]
    if len(guests)>499: raise HTTPException(422,'Too many guests')
    if not guests: return dict(result,answer='No friends found to plan dinner with.')
    ids=[client.p.user_id]+[g['userId'] for g in guests]
    options=list(candidates(plan,now))
    # Bounded concurrency and deadline; stop once three fully free slots are found.
    failures=0; checked=0; partial=[]
    async def check(a,b):
        try:
            data=await client.check_verified_availability(a.isoformat(),b.isoformat(),ids)
            statuses={str(x['userId']):x['status'] for x in data['members']}
            d=Draft(title='Dinner with Friends',description='Dinner with friends',location=plan.location,startTime=a,endTime=b,timezone=q.timezone,guest_ids=[g['userId'] for g in guests],guest_names=[g['displayName'] for g in guests]).model_dump(mode='json')
            d['guests']=guests
            return {'draft':d,'available':sum(v=='AVAILABLE' for v in statuses.values()),'total':len(ids),'ownerAvailable':statuses[ids[0]]=='AVAILABLE','members':[dict(g,status=statuses[g['userId']]) for g in guests]}
        except (HTTPException,ValueError,KeyError,TypeError): return None
    try:
        async with asyncio.timeout(75):
            for i in range(0,len(options),6):
                batch=await asyncio.gather(*(check(a,b) for a,b in options[i:i+6]))
                checked+=len(batch)
                for slot in batch:
                    if slot is None: failures+=1
                    elif slot['available']==slot['total']: result['slots'].append(slot)
                    elif slot['ownerAvailable']: partial.append(slot)
                if len(result['slots'])>=3: break
    except TimeoutError: failures+=1
    result['slots']=result['slots'][:3]
    if not result['slots']:
        result['slots']=sorted(partial,key=lambda s:-s['available'])[:3]
    if result['slots'] and result['slots'][0]['available']==len(ids): answer='Found times when everyone is available. Choose a slot to review your draft.'
    elif result['slots']: answer='No fully available slot was confirmed. These alternatives have busy guests; adjust your plans before saving.'
    else: answer='No suitable slot was confirmed.'
    if failures or checked<len(options) and len(result['slots'])<3: answer+=' Some times could not be checked; results may be incomplete.'
    return dict(result,answer=answer)
