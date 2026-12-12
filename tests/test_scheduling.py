import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo
from types import SimpleNamespace
from app.models import Question
from app.scheduling import schedule,candidates
from app.config import settings
from fastapi import HTTPException
import pytest

OWNER='00000000-0000-4000-8000-000000000001'
GUEST='00000000-0000-4000-8000-000000000002'
NOW=datetime(2026,12,12,12,tzinfo=ZoneInfo('Asia/Kuala_Lumpur'))
def question(): return Question(message='Dinner',action='plan_dinner',timezone='Asia/Kuala_Lumpur',planning={'day':'weekend','after_hour':18,'duration_hours':2})
class Client:
    p=SimpleNamespace(user_id=OWNER)
    calls=0
    mode='free'
    async def friends(self):
        self.calls+=1
        return [{'userId':GUEST,'displayName':'Friend'}]
    async def check_verified_availability(self,a,b,ids):
        assert ids==[OWNER,GUEST]
        if self.mode=='error': raise HTTPException(502)
        return {'members':[{'userId':i,'status':'BUSY' if self.mode=='busy' and i==GUEST else 'AVAILABLE'} for i in ids]}
@pytest.mark.parametrize('mode',['free','busy','error'])
def test_schedule(monkeypatch,mode):
    monkeypatch.setattr(settings,'mock_mode',False)
    c=Client();c.mode=mode
    r=asyncio.run(schedule(c,question(),NOW))
    assert c.calls==1 and r['usage']['input_tokens']==0
    if mode=='error': assert not r['slots'] and 'incomplete' in r['answer']
    elif mode=='busy': assert not r['slots']
    else:
        assert len(r['slots'])==3
        assert r['slots'][0]['available']==(2 if mode=='free' else 1)
        assert r['slots'][0]['draft']['guests'][0]['userId']==GUEST

def test_weekend():
    assert {a.weekday() for a,b in candidates(question().planning,NOW)}=={5,6}

def test_full_week_ranked(monkeypatch):
    monkeypatch.setattr(settings,'mock_mode',False)
    class Monthly(Client):
        seen=set()
        async def monthly_verified_availability(self,month,start,end,zone,ids):
            self.seen.add(start)
            return {f'2026-12-{d}':{i:'AVAILABLE' if d in (14,18,20) else 'BUSY' for i in ids} for d in range(14,21)}
    c=Monthly(); q=Question(message='Plan',action='plan_smart',timezone='Asia/Kuala_Lumpur',planning={'day':'next_week','after_hour':0,'duration_hours':2})
    r=asyncio.run(schedule(c,q,NOW))
    assert {x['draft']['startTime'][:10] for x in r['slots']}=={'2026-12-14','2026-12-18','2026-12-20'}
    assert min(c.seen)=='09:00' and max(c.seen)=='19:00'
    assert r['planning_context']['duration_hours']==2


def test_single_date_named_guest_fallback(monkeypatch):
    monkeypatch.setattr(settings,'mock_mode',False)
    class Monthly(Client):
        async def monthly_verified_availability(self,*args): raise HTTPException(502)
    q=Question(message='Birthday',timezone='Asia/Kuala_Lumpur',planning={'start_date':'2027-01-01','duration_hours':3,'kind':'birthday','guest_names':['Friend'],'title':'Birthday celebration'})
    r=asyncio.run(schedule(Monthly(),q,NOW))
    assert r['slots'] and all(x['draft']['startTime'].startswith('2027-01-01') for x in r['slots'])
    assert r['slots'][0]['draft']['title']=='Birthday celebration'

@pytest.mark.parametrize('busy',[False,True])
def test_private_me_time(monkeypatch,busy):
    monkeypatch.setattr(settings,'mock_mode',False)
    class Personal(Client):
        async def friends(self): raise AssertionError('Personal time must not fetch friends')
        async def check_verified_availability(self,a,b,ids):
            assert ids==[OWNER]
            return {'members':[{'userId':OWNER,'status':'BUSY' if busy else 'AVAILABLE'}]}
    q=Question(message='Me Time',action='plan_smart',timezone='Asia/Kuala_Lumpur',planning={'kind':'me_time','day':'tomorrow','location':'ignored','title':'Reading break'})
    r=asyncio.run(schedule(Personal(),q,NOW))
    assert r['usage']['input_tokens']==0
    if busy: assert not r['slots']
    else:
        assert r['slots']
        for slot in r['slots']:
            d=slot['draft']; assert d['eventType']=='ME_TIME' and d['title']=='Reading break' and not d['location'] and not d['guests'] and not d['guest_ids']
