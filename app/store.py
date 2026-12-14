from contextlib import asynccontextmanager
from fastapi import HTTPException
from .config import settings as s

@asynccontextmanager
async def connection():
    import psycopg
    if not s.database_url: raise HTTPException(503,'AI database not configured')
    async with await psycopg.AsyncConnection.connect(s.database_url,connect_timeout=5) as conn:
        yield conn

async def reserve(user_id, tokens=0, *, request=False):
    if s.mock_mode: return
    async with connection() as c:
        await c.execute('SELECT pg_advisory_xact_lock(841903)')
        cur=await c.execute("SELECT coalesce(sum(reserved_tokens),0) FROM ai_usage WHERE day>=date_trunc('month',CURRENT_DATE)")
        if (await cur.fetchone())[0]+tokens>s.monthly_token_budget: raise HTTPException(429,'Monthly AI budget reached')
        cur=await c.execute('SELECT requests FROM ai_usage WHERE user_id=%s AND day=CURRENT_DATE',(user_id,))
        row=await cur.fetchone()
        if request and row and row[0]>=s.daily_requests: raise HTTPException(429,'Daily AI limit reached')
        cur=await c.execute('INSERT INTO ai_usage VALUES (%s,CURRENT_DATE,%s,%s) ON CONFLICT(user_id,day) DO UPDATE SET requests=ai_usage.requests+excluded.requests,reserved_tokens=ai_usage.reserved_tokens+excluded.reserved_tokens RETURNING day',(user_id,int(request),tokens))
        return (await cur.fetchone())[0]

async def settle(user_id, day, reserved, actual):
    if s.mock_mode or actual is None: return
    async with connection() as c:
        await c.execute('SELECT pg_advisory_xact_lock(841903)')
        await c.execute('UPDATE ai_usage SET reserved_tokens=reserved_tokens+%s WHERE user_id=%s AND day=%s',(actual-reserved,user_id,day))

async def upsert(user,event,body,vector):
    async with connection() as c:
        await c.execute('INSERT INTO ai_documents(user_id,event_id,body,embedding) VALUES (%s,%s,%s,%s::vector) ON CONFLICT(user_id,event_id) DO UPDATE SET body=excluded.body,embedding=excluded.embedding,updated_at=now()',(user,event,body,str(vector)))

async def search(user,query,vector):
    from .search_language import lexical_query
    query=lexical_query(query)
    async with connection() as c:
        cur=await c.execute('''WITH semantic AS (SELECT event_id,row_number() OVER(ORDER BY embedding <=> %s::vector) r FROM ai_documents WHERE user_id=%s ORDER BY embedding <=> %s::vector LIMIT 30), lexical AS (SELECT event_id,row_number() OVER(ORDER BY ts_rank_cd(to_tsvector('simple',body),websearch_to_tsquery('simple',%s)) DESC) r FROM ai_documents WHERE user_id=%s AND to_tsvector('simple',body) @@ websearch_to_tsquery('simple',%s) ORDER BY r LIMIT 30), scores AS (SELECT event_id,sum(score) score FROM (SELECT event_id,1.0/(60+r) score FROM semantic UNION ALL SELECT event_id,1.0/(60+r) FROM lexical) q GROUP BY event_id) SELECT event_id FROM scores ORDER BY score DESC LIMIT 8''',(str(vector),user,str(vector),query,user,query))
        return [str(r[0]) for r in await cur.fetchall()]
