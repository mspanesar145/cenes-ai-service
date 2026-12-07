from datetime import datetime, timedelta, timezone
from uuid import UUID
import httpx
from fastapi import HTTPException
from .config import settings as s
from .security import Principal

class CenesClient:
    def __init__(self, principal: Principal): self.p = principal
    async def get(self, base, path, params=None):
        if s.mock_mode:
            return {'content':[]} if path.endswith(('/me','/messages')) else []
        try:
            async with httpx.AsyncClient(timeout=12, follow_redirects=False) as c:
                r = await c.get(base+path,params=params,headers={'Authorization':'Bearer '+self.p.token})
            if r.status_code in (401,403,404): raise HTTPException(r.status_code,'Resource unavailable')
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError): raise HTTPException(502,'Cenes upstream unavailable') from None
    async def events(self):
        result=[]
        for page in range(s.max_pages):
            data=await self.get(s.event_url,'/api/v1/events/me',{'page':page,'size':50,'includeDeclined':'false'})
            result.extend(data['content'])
            if data.get('last',len(data['content'])<50): return result,False
        return result,True
    async def event(self,event_id):
        return await self.get(s.event_url,f'/api/v1/events/{UUID(str(event_id))}')
    async def members(self,event_id):
        await self.event(event_id)
        return await self.get(s.event_url,f'/api/v1/events/{UUID(str(event_id))}/members')
    async def chat(self,event_id):
        await self.event(event_id)
        return await self.get(s.chat_url,f'/api/v1/events/{UUID(str(event_id))}/chat/messages',{'size':30})
    async def calendar(self,start,end):
        return await self.get(s.calendar_url,'/api/calendar/google/events',{'startAt':start,'endAt':end})
    async def friends(self):
        return await self.get(s.event_url,'/api/v1/events/friends',{'page':0,'size':100})
    async def availability(self, start, end, member_ids):
        if s.mock_mode: return {'mock':True}
        # Only allow self or IDs returned by the user's friends endpoint.
        friends=await self.friends()
        allowed={self.p.user_id}|{str(x.get('userId')) for x in friends if isinstance(x,dict)}
        ids=[str(UUID(str(x))) for x in member_ids]
        if not ids or len(ids)>20 or not set(ids)<=allowed: raise HTTPException(403,'Guests must be verified friends')
        a,b=datetime.fromisoformat(start.replace('Z','+00:00')),datetime.fromisoformat(end.replace('Z','+00:00'))
        if not a.tzinfo or not b.tzinfo or b<=a or b-a>timedelta(days=1): raise ValueError('Invalid availability interval')
        try:
            async with httpx.AsyncClient(timeout=12) as c:
                r=await c.post(s.availability_url+'/api/v1/availability/check',json={'startTime':start,'endTime':end,'memberIds':ids},headers={'Authorization':'Bearer '+self.p.token})
                r.raise_for_status(); return r.json()
        except httpx.HTTPError: raise HTTPException(502,'Availability unavailable') from None
