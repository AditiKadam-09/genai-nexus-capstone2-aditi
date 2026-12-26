"""Start the server over stdio: python -m server"""
from server.app import mcp

mcp.run(transport="stdio")