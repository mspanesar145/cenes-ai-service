import asyncio
from datetime import datetime, timedelta, time, timezone
from collections import defaultdict
from fastapi import HTTPException
from .models import Draft
from .config import settings


def candidates(plan, now):
    today=now.date(); monday=today-timedelta(days=today.weekday())
    if plan.start_date: first,last=plan.start_date,plan.end_date
    elif plan.day=='today': first=last=today
    elif plan.day=='tomorrow': first=last=today+timedelta(days=1)
    elif plan.day=='weekend': first=monday+timedelta(days=5); last=first+timedelta(days=1)
    elif plan.day=='this_week': first,last=today,monday+timedelta(days=6)
    elif plan.day in ('this_month','next_month'):
        first=today.replace(day=1)
        if plan.day=='next_month': first=(first+timedelta(days=32)).replace(day=1)
        last=(first+timedelta(days=32)).replace(day=1)-timedelta(days=1)
    else: first=monday+timedelta(days=7); last=first+timedelta(days=6)
    start=plan.after_hour or (18 if plan.kind=='dinner' else 9)
    end=23 if plan.kind=='dinner' and plan.end_hour==21 else plan.end_hour
    for i in range((last-first).days+1):
        day=first+timedelta(days=i)
        for minute in range(start*60,end*60-plan.duration_hours*60+1,30):
            a=datetime.combine(day,time(minute//60,minute%60),now.tzinfo)
            utc=a.astimezone(timezone.utc)
            if utc.astimezone(now.tzinfo).replace(tzinfo=None)!=a.replace(tzinfo=None): continue
            b=(utc+timedelta(hours=plan.duration_hours)).astimezone(now.tzinfo)
            if utc<=now.astimezone(timezone.utc) or b.date()!=day or b.time()>time(end): continue
            yield a,b

async def schedule(client,q,now):
    result={'draft':None,'sources':[],'slots':[],'usage':{'input_tokens':0,'output_tokens':0}}
    if settings.mock_mode: return dict(result,answer='Mock mode: live availability is not checked.')
    plan=q.planning
    personal=plan.kind in ('me_time','relax')
    friends=[] if personal else await client.friends()
    guests=[{'userId':str(x['userId']),'displayName':x.get('displayName') or 'Friend'} for x in friends if str(x['userId'])!=client.p.user_id]
    if not personal and (plan.guest_names or plan.guest_ids):
        from .agent import resolve_guests
        guests=resolve_guests(plan,friends,client.p.user_id)
    if len(guests)>499: raise HTTPException(422,'Too many guests')
    if not guests and not personal: return dict(result,answer='No friends found to plan with.')
    ids=[client.p.user_id]+[g['userId'] for g in guests]
    options=list(candidates(plan,now)); groups=defaultdict(list)
    for a,b in options: groups[(a.strftime('%Y-%m'),a.strftime('%H:%M'),b.strftime('%H:%M'))].append((a,b))
    verified=[]; failures=0
    async def check_group(key,pairs):
        if hasattr(client,'monthly_verified_availability'):
            try:
                data=await client.monthly_verified_availability(*key,q.timezone,ids)
                out=[(a,b,data[a.date().isoformat()]) for a,b in pairs if a.date().isoformat() in data]
                pairs=[(a,b) for a,b in pairs if a.date().isoformat() not in data]
            except (HTTPException,ValueError,KeyError,TypeError): out=[]
        else: out=[]
        for a,b in pairs:
            try:
                data=await client.check_verified_availability(a.isoformat(),b.isoformat(),ids)
                out.append((a,b,{str(x['userId']):x['status'] for x in data['members']}))
            except (HTTPException,ValueError,KeyError,TypeError): out.append((a,b,None))
        return out
    items=list(groups.items())
    try:
        async with asyncio.timeout(75):
            for i in range(0,len(items),6):
                for batch in await asyncio.gather(*(check_group(k,p) for k,p in items[i:i+6])): verified.extend(batch)
    except TimeoutError: pass
    failures=len(options)-len(verified)
    valid=[]; free_by_day=defaultdict(int)
    for a,b,status in verified:
        if not status or set(status)!=set(ids) or any(v not in ('AVAILABLE','BUSY') for v in status.values()): failures+=1; continue
        if status[ids[0]]!='AVAILABLE': continue
        available=sum(v=='AVAILABLE' for v in status.values())
        if available==len(ids): free_by_day[a.date()]+=1
        valid.append((a,b,status,available))
    def score(item):
        a,b,status,n=item
        target=18 if not personal else 11
        return (n,free_by_day[a.date()],int(a.weekday()>=4 and not personal),-abs(a.hour+a.minute/60-target),-a.timestamp())
    ranked=sorted(valid,key=score,reverse=True)
    full=[x for x in ranked if x[3]==len(ids)]
    pool=full or (ranked if plan.majority else [])
    if plan.majority and not full: pool=[x for x in pool if (x[3]-1)*2>len(guests)]
    selected=[]; days=set()
    for x in pool:
        if x[0].date() not in days: selected.append(x); days.add(x[0].date())
        if len(selected)==3: break
    for x in pool:
        if len(selected)==3: break
        if all(x[1]<=y[0] or x[0]>=y[1] for y in selected): selected.append(x)
    # Retain up to three distinct alternatives even when only one short window exists.
    for x in pool:
        if len(selected)==3: break
        if x not in selected: selected.append(x)
    title={'dinner':'Dinner with Friends','birthday':'Birthday Party','me_time':'Me Time','relax':'Relaxing Me Time'}.get(plan.kind,'Get-together with Friends')
    if q.action=='plan_dinner': title='Dinner with Friends'
    if plan.title: title=plan.title
    for a,b,status,n in selected:
        d=Draft(eventType="ME_TIME" if personal else "NORMAL",title=title,description=title,location="" if personal else plan.location,startTime=a,endTime=b,timezone=q.timezone,guest_ids=[g['userId'] for g in guests],guest_names=[g['displayName'] for g in guests]).model_dump(mode='json'); d['guests']=guests
        result['slots'].append({'draft':d,'available':n,'total':len(ids),'ownerAvailable':True,'members':[dict(g,status=status[g['userId']]) for g in guests],'reason':('A free period in your schedule.' if personal else 'This time works for you and every invited friend.') if n==len(ids) else 'Some invited friends are busy.'})
    if full:
        answer = ('I found a free period for you to take a break.' if personal else 'I found a suitable time for your event when everyone is available.')
        if personal and selected:
            answer = 'I found a suitable personal break on ' + selected[0][0].strftime('%A, %d %B') + '. You can review a private Me Time draft.'
        if len(selected)>1: answer += ' Here is my recommendation, along with other suitable options.'
    elif selected: answer='No fully available slot was confirmed. These alternatives have busy guests.'
    else: answer='No suitable slot was confirmed.'
    if failures: answer+=' Some times could not be checked; results may be incomplete.'
    return dict(result,answer=answer,planning_context=plan.model_dump(mode="json"))
