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
    else:
        assert len(r['slots'])==3
        assert r['slots'][0]['available']==(2 if mode=='free' else 1)
        assert r['slots'][0]['draft']['guests'][0]['userId']==GUEST

def test_weekend():
    assert {a.weekday() for a,b in candidates(question().planning,NOW)}=={5,6}
