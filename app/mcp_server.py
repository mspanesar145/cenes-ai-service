"""Optional local stdio MCP server. Never expose publicly; token is supplied by the operator."""
import os
from mcp.server.fastmcp import FastMCP
from .security import authenticate
from fastapi.security import HTTPAuthorizationCredentials
from .clients import CenesClient
from .rag import retrieve

mcp=FastMCP('Cenes read-only tools')
def client():
    return CenesClient(authenticate(HTTPAuthorizationCredentials(scheme='Bearer',credentials=os.environ['CENES_ACCESS_TOKEN'])))

@mcp.tool()
async def search_events(query:str):
    return await retrieve(client(),query[:500])

@mcp.tool()
async def list_events():
    rows,limited=await client().events()
    return {'events':rows,'truncated':limited}

if __name__=='__main__': mcp.run(transport='stdio')
