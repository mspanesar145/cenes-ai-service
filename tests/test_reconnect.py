import asyncio
from datetime import datetime, timedelta, timezone
from app.reconnect import reconnect
class Client:
    async def friends(self): return [{'userId':'a','displayName':'Alice'},{'userId':'b','displayName':'Bob'}]
    async def events(self): return ([{'id':'e','endTime':(datetime.now(timezone.utc)-timedelta(days=60)).isoformat()}],False)
    async def members(self,id): return [{'userId':'a','status':'ACCEPTED'},{'userId':'b','status':'PENDING'}]
def test_reconnect_accepted_only():
    result=asyncio.run(reconnect(Client()))
    assert 'Alice' in result['answer'] and 'Bob' not in result['answer']
