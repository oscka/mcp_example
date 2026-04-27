# mcp_server/schemas/base.py
from pydantic import BaseModel, Field, ConfigDict
from typing import Dict, Any

class ProvisioningManifest(BaseModel):
    tf_vars: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(
        extra="allow",
        populate_by_name=True
    )
