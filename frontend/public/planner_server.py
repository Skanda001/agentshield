"""Example MCP planning server. Keep beside connect_agent.py."""

import json

from connect_agent import plan
from mcp.server.fastmcp import FastMCP

server = FastMCP("AgentShield example")


@server.tool()
def plan_action(message: str) -> str:
    """Propose one action without running it."""
    return json.dumps(plan(message))


if __name__ == "__main__":
    server.run(transport="stdio")
