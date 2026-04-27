# mcp_server/schemas/proxmox.py
from pydantic import BaseModel, Field

class ProxmoxVMCreateInput(BaseModel):
    name: str = Field(..., description=(
        "VM 이름(예: sandbox-01)"
    ))
    flavor: str = Field("small", description=(
        "VM 사양(small, medium, large)"
    ), enum=["small", "medium", "large"])
    purpose: str = Field("dev", description="(예: dev, sandbox)")

class ProxmoxVMDestroyInput(BaseModel):
    name: str = Field(..., description=(
        "VM 이름(예: sandbox-01)"
    ))
