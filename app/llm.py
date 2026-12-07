import json
import httpx
from fastapi import HTTPException
from .config import settings as s

async def complete(messages, system, tools=None):
    if s.mock_mode: return {'content':[{'type':'text','text':'Local mock response; no AI provider was called.'}],'usage':{}}
    if not s.openai_api_key: raise HTTPException(503,'OpenAI credentials not configured')
    payload={'model':s.openai_model,'instructions':system,'input':messages,'max_output_tokens':s.max_output_tokens,'store':False,'parallel_tool_calls':False}
    if tools: payload['tools']=tools
    try:
        async with httpx.AsyncClient(timeout=45) as c:
            r=await c.post('https://api.openai.com/v1/responses',headers={'Authorization':'Bearer '+s.openai_api_key},json=payload)
            r.raise_for_status(); raw=r.json()
        if raw.get('status')!='completed': raise HTTPException(502,'AI response incomplete')
        blocks=[]
        for item in raw.get('output',[]):
            if item['type']=='function_call':
                try: args=json.loads(item['arguments'])
                except (ValueError,TypeError): args={}
                blocks.append({'type':'tool_use','id':item['call_id'],'name':item['name'],'input':args})
            elif item['type']=='message':
                blocks.extend({'type':'text','text':b['text']} for b in item.get('content',[]) if b['type']=='output_text')
        return {'content':blocks,'output':raw.get('output',[]),'usage':raw.get('usage') or {}}
    except httpx.HTTPError: raise HTTPException(502,'AI provider unavailable') from None

async def embed(text):
    if s.mock_mode: return [1.0]+[0.0]*1535
    if not s.openai_api_key: raise HTTPException(503,'Embedding provider not configured')
    try:
        async with httpx.AsyncClient(timeout=25) as c:
            r=await c.post('https://api.openai.com/v1/embeddings',headers={'Authorization':'Bearer '+s.openai_api_key},json={'model':s.embedding_model,'input':text,'dimensions':1536})
            r.raise_for_status(); return r.json()['data'][0]['embedding']
    except httpx.HTTPError: raise HTTPException(502,'Embedding provider unavailable') from None
