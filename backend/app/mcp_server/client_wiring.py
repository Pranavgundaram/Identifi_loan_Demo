"""Spins up the mock-banking MCP server as a stdio subprocess and exposes its
tools as LangChain `Tool` objects via `langchain-mcp-adapters`, plus a thin
adapter converting those into CrewAI `BaseTool` instances (CrewAI's own
`crewai-tools` MCP adapter targets a different session-management shape than
`langchain-mcp-adapters`' pre-loaded tool list, so a small delegate is simpler
than reconciling the two).
"""

import sys
from pathlib import Path
from typing import Any

from langchain_core.tools import BaseTool as LangChainBaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from crewai.tools import BaseTool as CrewAIBaseTool
from pydantic import create_model

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent

_client: MultiServerMCPClient | None = None


def _build_client() -> MultiServerMCPClient:
    return MultiServerMCPClient(
        {
            "mock-banking": {
                "transport": "stdio",
                "command": sys.executable,
                "args": ["-m", "app.mcp_server.server"],
                "cwd": str(BACKEND_DIR),
            }
        }
    )


async def get_banking_tools() -> list[LangChainBaseTool]:
    """Returns the mock-banking MCP tools as LangChain tools."""
    global _client
    if _client is None:
        _client = _build_client()
    return await _client.get_tools()


_JSON_SCHEMA_TYPES: dict[str, type] = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "object": dict,
    "array": list,
}


def _resolve_prop_type(prop_schema: dict) -> tuple[type, bool]:
    """Returns (base_python_type, nullable). Handles the `anyOf: [{type: X}, {type:
    null}]` shape FastMCP emits for `X | None`-typed tool parameters — a bare
    `.get("type")` misses this and falls back to schema-less `Any`, which OpenAI's
    function-calling schema validator rejects (every property needs a 'type')."""
    if "type" in prop_schema:
        return _JSON_SCHEMA_TYPES.get(prop_schema["type"], Any), False
    branches = prop_schema.get("anyOf") or prop_schema.get("oneOf") or []
    nullable = any(b.get("type") == "null" for b in branches)
    base = next((b for b in branches if b.get("type") not in (None, "null")), None)
    if base is not None:
        return _JSON_SCHEMA_TYPES.get(base.get("type"), Any), nullable
    return Any, nullable


def _pydantic_model_from_json_schema(name: str, schema: dict) -> type:
    required = set(schema.get("required", []))
    properties = schema.get("properties", {})
    fields: dict[str, Any] = {}
    for prop_name, prop_schema in properties.items():
        py_type, nullable = _resolve_prop_type(prop_schema)
        if nullable:
            py_type = py_type | None
        if prop_name not in required:
            py_type = py_type | None
            fields[prop_name] = (py_type, None)
        else:
            fields[prop_name] = (py_type, ...)
    return create_model(name, **fields)


class _LangChainToolDelegate(CrewAIBaseTool):
    """Adapts a LangChain (MCP-derived) tool to CrewAI's BaseTool interface."""

    _lc_tool: LangChainBaseTool

    def __init__(self, lc_tool: LangChainBaseTool, **kwargs: Any) -> None:
        schema = lc_tool.args_schema
        if isinstance(schema, dict):
            args_schema = _pydantic_model_from_json_schema(f"{lc_tool.name}Args", schema)
        else:
            args_schema = schema
        super().__init__(
            name=lc_tool.name,
            description=lc_tool.description,
            args_schema=args_schema,
            **kwargs,
        )
        self._lc_tool = lc_tool

    def _run(self, *args: Any, **kwargs: Any) -> Any:
        import asyncio

        return asyncio.run(self._lc_tool.ainvoke(kwargs))

    async def _arun(self, *args: Any, **kwargs: Any) -> Any:
        return await self._lc_tool.ainvoke(kwargs)


def to_crewai_tools(lc_tools: list[LangChainBaseTool]) -> list[CrewAIBaseTool]:
    return [_LangChainToolDelegate(t) for t in lc_tools]


async def get_banking_tools_for_crewai() -> list[CrewAIBaseTool]:
    return to_crewai_tools(await get_banking_tools())
