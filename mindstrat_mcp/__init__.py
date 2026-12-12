"""MindStrat MCP server package.

Wraps the local MindStrat backend (FastAPI) as MCP tools. Tool implementations
are plain async functions taking a BackendClient, so they stay independent of
the MCP transport and can later be mounted inside the backend itself.
"""

from importlib.metadata import PackageNotFoundError, version

# pyproject.toml is the single place the version is written; the server
# announces it to clients during the MCP handshake.
try:
    __version__ = version("mindstrat-mcp")
except PackageNotFoundError:
    # Run from a source checkout that was never installed.
    __version__ = "0.0.0+dev"
