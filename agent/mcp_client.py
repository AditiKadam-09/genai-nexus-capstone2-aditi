"""Start the MCP server over stdio and call its tools."""
import json
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


class Tools:
    """The server's tools, as listed by the server itself. No schema is copied into the agent."""

    def __init__(self, session: ClientSession, listed: list, trace):
        self.session = session
        self.trace = trace
        self.tools = {tool.name: tool for tool in listed}

    def is_read_only(self, name: str) -> bool:
        return bool(self.tools[name].annotations and self.tools[name].annotations.readOnlyHint)

    def is_destructive(self, name: str) -> bool:
        return bool(self.tools[name].annotations and self.tools[name].annotations.destructiveHint)

    async def call(self, name: str, args: dict, by: str = "agent") -> tuple[bool, object]:
        """Returns (ok, result). Every call goes into the trace with its duration."""
        started = time.perf_counter()
        response = await self.session.call_tool(name, args)
        texts = [block.text for block in response.content if block.type == "text"]
        ok = not response.isError
        if ok:
            # A tool that returns a list sends one JSON block per item.
            values = [json.loads(text) for text in texts]
            result = values if len(values) != 1 or name.startswith("list_") or name == "service_health" else values[0]
        else:
            result = " ".join(texts)
        self.trace.write("tool_call", by=by, tool=name, args=args, ok=ok, result=result,
                         seconds=round(time.perf_counter() - started, 3))
        return ok, result

    async def read(self, name: str, **args):
        """A call the agent's own code needs to succeed."""
        ok, result = await self.call(name, args, by="code")
        if not ok:
            raise RuntimeError(f"{name} failed: {result}")
        return result


@asynccontextmanager
async def connect(trace):
    # The SDK passes only a few environment variables to the server unless env is given.
    server = StdioServerParameters(command=sys.executable, args=["-m", "server"], cwd=str(ROOT),
                                   env=dict(os.environ))
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = (await session.list_tools()).tools
            documents = []
            for resource in (await session.list_resources()).resources:
                content = await session.read_resource(resource.uri)
                documents.append(content.contents[0].text)
            yield Tools(session, listed, trace), documents