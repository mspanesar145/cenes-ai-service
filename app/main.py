import json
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
    return await run(CenesClient(p),q)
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
            result=await run(CenesClient(p),q)
            yield 'event: result\ndata: '+json.dumps(result)+'\n\n'
        except Exception: yield 'event: error\ndata: {"error":"Request failed"}\n\n'
    return StreamingResponse(events(),media_type='text/event-stream',headers={'Cache-Control':'no-store'})
