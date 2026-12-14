from decimal import Decimal
from .config import settings as s
from .store import connection
import logging

def estimate(i,o,c,embedding=False):
    rates=(s.embedding_usd_per_million,0,0) if embedding else (s.input_usd_per_million,s.output_usd_per_million,s.cached_usd_per_million)
    counts=(i-c,o,c)
    if any(n and (r is None or r<0) for n,r in zip(counts,rates)): return None
    return sum(Decimal(str(r or 0))*n for n,r in zip(counts,rates))/Decimal(1000000)

async def record(user,model,feature,i,o=0,c=0,embedding=False):
    if s.mock_mode: return
    try:
        c=max(0,min(i,c))
        async with connection() as db:
            await db.execute('INSERT INTO ai_provider_usage(user_id,model,feature,input_tokens,output_tokens,cached_tokens,estimated_usd) VALUES (%s,%s,%s,%s,%s,%s,%s)',(user,model,feature,i,o,c,estimate(i,o,c,embedding)))
    except Exception: logging.getLogger('uvicorn.error').warning('AI_PROVIDER_USAGE_WRITE_FAILED')
