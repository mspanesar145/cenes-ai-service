from fastapi import HTTPException
from .config import settings as s

def model():
    if not s.openai_api_key: raise HTTPException(503,'OpenAI credentials not configured')
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=s.openai_model,api_key=s.openai_api_key,max_tokens=s.max_output_tokens,timeout=45,max_retries=0)

async def embed(text, user_id):
    if s.mock_mode: return [1.0]+[0.0]*1535
    if not s.openai_api_key: raise HTTPException(503,'Embedding provider not configured')
    from .store import reserve, settle
    from .costs import record
    from openai import AsyncOpenAI
    reserved=len(text.encode('utf-8'))+32
    day=await reserve(user_id,reserved)
    try:
        async with AsyncOpenAI(api_key=s.openai_api_key,max_retries=0,timeout=25) as api:
            result=await api.embeddings.create(model=s.embedding_model,input=text,dimensions=1536)
        actual=result.usage.total_tokens
        await settle(user_id,day,reserved,actual)
        await record(user_id,s.embedding_model,'embedding',actual,embedding=True)
        return result.data[0].embedding
    except Exception: raise HTTPException(502,'Embedding provider unavailable') from None
