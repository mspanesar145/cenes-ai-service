from .store import connection
from .config import settings

async def load(user, cid):
    if settings.mock_mode or not cid: return None
    async with connection() as c:
        cur=await c.execute('SELECT turns,planning FROM ai_conversations WHERE user_id=%s AND id=%s',(user,cid))
        return await cur.fetchone()

async def save(user,cid,turns,planning):
    if settings.mock_mode or not cid: return
    from psycopg.types.json import Jsonb
    async with connection() as c:
        await c.execute('INSERT INTO ai_conversations(user_id,id,turns,planning) VALUES (%s,%s,%s,%s) ON CONFLICT(user_id,id) DO UPDATE SET turns=excluded.turns,planning=excluded.planning,updated_at=now()',(user,cid,Jsonb(turns[-40:]),Jsonb(planning)))

async def listing(user):
    if settings.mock_mode: return []
    async with connection() as c:
        cur=await c.execute("SELECT id, turns->0->>'content',updated_at FROM ai_conversations WHERE user_id=%s ORDER BY updated_at DESC LIMIT 50",(user,))
        return [{'id':str(i),'title':(t or 'Chat')[:80],'updated_at':d.isoformat()} for i,t,d in await cur.fetchall()]

async def delete(user,cid):
    if not settings.mock_mode:
        async with connection() as c: await c.execute('DELETE FROM ai_conversations WHERE user_id=%s AND id=%s',(user,cid))

async def metric(user,feature,result,failed,ms):
    if settings.mock_mode: return
    u=(result or {}).get('usage',{})
    async with connection() as c:
        await c.execute('INSERT INTO ai_metrics(user_id,feature,requests,failures,input_tokens,output_tokens,latency_ms) VALUES (%s,%s,1,%s,%s,%s,%s) ON CONFLICT(user_id,day,feature) DO UPDATE SET requests=ai_metrics.requests+1,failures=ai_metrics.failures+excluded.failures,input_tokens=ai_metrics.input_tokens+excluded.input_tokens,output_tokens=ai_metrics.output_tokens+excluded.output_tokens,latency_ms=ai_metrics.latency_ms+excluded.latency_ms',(user,feature,int(failed),u.get('input_tokens',0),u.get('output_tokens',0),ms))
