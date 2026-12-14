from .rag import retrieve, document, indexable
async def search_events(client,query):
    return await retrieve(client,query[:500])
async def list_events(client):
    rows,limited=await client.events()
    return {'events':[document(e) for e in rows if indexable(e)][:50],'truncated':limited or len(rows)>50}
