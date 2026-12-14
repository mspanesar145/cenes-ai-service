import json
import time
import asyncio
from uuid import UUID
from . import conversations
from .models import HistoryTurn, Planning
from fastapi import HTTPException
import logging
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi import FastAPI, Depends
from fastapi.responses import StreamingResponse
from .security import authenticate, Principal
from .models import Question
from .clients import CenesClient
from .agent import run
from .rag import index, retrieve
from .store import reserve
from .config import settings
app=FastAPI(title='Cenes AI Service',version='0.2.0', docs_url='/docs' if settings.mock_mode else None, redoc_url=None, openapi_url='/openapi.json' if settings.mock_mode else None)
@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    errors=[{'loc':e['loc'],'type':e['type'],'msg':'Invalid request field'} for e in exc.errors()]
    logging.getLogger('uvicorn.error').warning('AI_REQUEST_VALIDATION fields=%s',errors)
    return JSONResponse(status_code=422,content={'detail':errors})
@app.get('/actuator/health')
def health(): return {'status':'UP','mock':settings.mock_mode}
@app.post('/api/v1/ai/chat')
async def chat(q:Question,p:Principal=Depends(authenticate)):
    await reserve(p.user_id,request=True)
    return await execute_chat(q,p)
@app.post('/api/v1/ai/search')
async def search(q:Question,p:Principal=Depends(authenticate)):
    await reserve(p.user_id,request=True)
    return {'events':await retrieve(CenesClient(p),q.message)}
@app.post('/api/v1/ai/index/refresh')
async def refresh(p:Principal=Depends(authenticate)):
    await reserve(p.user_id,request=True)
    return await index(CenesClient(p))
@app.post('/api/v1/ai/chat/stream')
async def stream(q:Question,p:Principal=Depends(authenticate)):
    await reserve(p.user_id,request=True)
    async def events():
        yield 'event: status\ndata: {"status":"processing"}\n\n'
        try:
            queue=asyncio.Queue()
            task=asyncio.create_task(execute_chat(q,p,queue.put_nowait))
            try:
                while not task.done():
                    try:
                        item=await asyncio.wait_for(queue.get(),timeout=1)
                        yield "event: progress\ndata: "+json.dumps(item)+"\n\n"
                    except asyncio.TimeoutError:
                        yield ": heartbeat\n\n"
                while not queue.empty():
                    yield "event: progress\ndata: "+json.dumps(queue.get_nowait())+"\n\n"
                result=task.result()
            finally:
                if not task.done(): task.cancel()
            yield 'event: result\ndata: '+json.dumps(result)+'\n\n'
        except Exception: yield 'event: error\ndata: {"error":"Request failed"}\n\n'
    return StreamingResponse(events(),media_type='text/event-stream',headers={'Cache-Control':'no-store'})

async def execute_chat(q,p,progress=None):
    start=time.monotonic(); result=None
    try:
        old=await conversations.load(p.user_id,q.conversation_id)
        turns,planning=old or ([],None)
        if old:
            q.history=[HistoryTurn(role=t['role'],content=t['content'][:4000]) for t in turns[-12:]]
            if planning: q.planning_context=Planning.model_validate(planning)
        result=await run(CenesClient(p),q,progress=progress)
        if q.conversation_id:
            await conversations.save(p.user_id,q.conversation_id,turns+[{'role':'user','content':q.message},{'role':'assistant','content':result['answer'],'result':result}],result.get('planning_context',planning))
        return result
    finally:
        try: await conversations.metric(p.user_id,q.action or 'agent',result,result is None,int((time.monotonic()-start)*1000))
        except Exception: logging.getLogger('uvicorn.error').warning('AI_METRIC_WRITE_FAILED')

@app.get('/api/v1/ai/conversations')
async def conversations_list(p:Principal=Depends(authenticate)):
    return await conversations.listing(p.user_id)

@app.get('/api/v1/ai/conversations/{cid}')
async def conversation_get(cid:UUID,p:Principal=Depends(authenticate)):
    row=await conversations.load(p.user_id,cid)
    if not row: raise HTTPException(404,'Conversation not found')
    return {'turns':row[0],'planning_context':row[1]}

@app.delete('/api/v1/ai/conversations/{cid}')
async def conversation_delete(cid:UUID,p:Principal=Depends(authenticate)):
    await conversations.delete(p.user_id,cid)
    return {'deleted':True}

@app.get('/api/v1/ai/friends')
async def ai_friends(p:Principal=Depends(authenticate)):
    return [{'userId':str(x['userId']),'displayName':x.get('displayName') or 'Friend'} for x in await CenesClient(p).friends() if str(x['userId'])!=p.user_id]

@app.get('/api/v1/ai/usage')
async def ai_usage(p:Principal=Depends(authenticate)):
    if settings.mock_mode: return []
    from .store import connection
    async with connection() as c:
        cur=await c.execute("SELECT model,feature,sum(input_tokens),sum(output_tokens),sum(cached_tokens),CASE WHEN count(estimated_usd)=count(*) THEN sum(estimated_usd) END FROM ai_provider_usage WHERE user_id=%s AND created_at>=date_trunc('month',now()) GROUP BY model,feature",(p.user_id,))
        return [{'model':m,'feature':f,'input_tokens':i,'output_tokens':o,'cached_tokens':k,'estimated_usd':str(v) if v is not None else None} for m,f,i,o,k,v in await cur.fetchall()]
