import json
from fastapi import HTTPException
from . import store
from .llm import embed
from .config import settings

def indexable(e):
    return e.get("eventType")=="NORMAL" and e.get("visibility")=="SHARED_WITH_MEMBERS" and e.get("status", e.get("eventStatus"))=="ACTIVE"

def document(e):
    return {k:e.get(k) for k in ('id','title','description','location','startTime','endTime','status','eventType','imageUrl')}

async def index(client):
    events,truncated=await client.events(); count=0
    for e in events:
        if not indexable(e): continue
        from langchain_core.documents import Document
        doc=Document(page_content=json.dumps(document(e),ensure_ascii=False)[:4000],metadata={"event_id":str(e["id"]),"user_id":client.p.user_id})
        body=doc.page_content
        if not settings.mock_mode:
            async with store.connection() as c:
                cur=await c.execute('SELECT body FROM ai_documents WHERE user_id=%s AND event_id=%s',(client.p.user_id,e['id']))
                old=await cur.fetchone()
            if old and old[0]==body: continue
            await store.upsert(client.p.user_id,e['id'],body,await embed(body,client.p.user_id))
        count+=1
    if not truncated and not settings.mock_mode:
        ids=[str(e['id']) for e in events if indexable(e)]
        async with store.connection() as c:
            await c.execute('DELETE FROM ai_documents WHERE user_id=%s AND NOT (event_id = ANY(%s::uuid[]))',(client.p.user_id,ids))
    return {'indexed':count,'truncated':truncated}

async def retrieve(client,query):
    if settings.mock_mode: return []
    await index(client)
    ids=await store.search(client.p.user_id,query,await embed(query,client.p.user_id)); results=[]
    for eid in ids:
        try: e=await client.event(eid)
        except HTTPException as exc:
            if exc.status_code in (403,404): continue
            raise
        if indexable(e): results.append(document(e))
    return results
