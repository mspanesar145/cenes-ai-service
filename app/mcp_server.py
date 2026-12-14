"""Optional local stdio MCP server. Never expose publicly; token is supplied by the operator."""
import os
from mcp.server.fastmcp import FastMCP
from .security import authenticate
from fastapi.security import HTTPAuthorizationCredentials
from .clients import CenesClient
from .read_tools import search_events as search_impl, list_events as list_impl

mcp=FastMCP('Cenes read-only tools')
def client():
    return CenesClient(authenticate(HTTPAuthorizationCredentials(scheme='Bearer',credentials=os.environ['CENES_ACCESS_TOKEN'])))

@mcp.tool()
async def search_events(query:str):
    return await search_impl(client(),query)

@mcp.tool()
async def list_events():
    return await list_impl(client())

if __name__=='__main__': mcp.run(transport='stdio')
