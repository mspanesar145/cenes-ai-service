from fastapi import HTTPException
from .config import settings as s

def model():
    if not s.openai_api_key: raise HTTPException(503,'OpenAI credentials not configured')
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=s.openai_model,api_key=s.openai_api_key,max_tokens=s.max_output_tokens,timeout=45,max_retries=0)

async def embed(text, user_id):
    if s.mock_mode: return [1.0]+[0.0]*1535
    if not s.openai_api_key: raise HTTPException(503,'Embedding provider not configured')
    from .store import reserve
    await reserve(user_id,len(text.encode('utf-8'))+32)
    from langchain_openai import OpenAIEmbeddings
    try:
        return await OpenAIEmbeddings(model=s.embedding_model,api_key=s.openai_api_key,dimensions=1536,max_retries=0,request_timeout=25).aembed_query(text)
    except Exception: raise HTTPException(502,'Embedding provider unavailable') from None
