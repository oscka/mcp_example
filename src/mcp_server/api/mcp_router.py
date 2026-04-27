# mcp_server/api/mcp_router.py
from fastapi import APIRouter
from mcp_server.api.mcp.proxmox import router as proxmox_router

router = APIRouter()

# MCP Tool APIs
router.include_router(proxmox_router, tags=["mcp"])
