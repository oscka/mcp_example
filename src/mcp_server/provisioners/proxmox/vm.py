# mcp_server/provisioners/proxmox/vm.py
import asyncio
import json
from typing import Any, Dict, List
from mcp_server.core.base import ResourceProvisioner
from mcp_server.core.constants import CloudProvider
from mcp_server.core.executor.terraform import TerraformExecutor
from mcp_server.core.executor.ansible import AnsibleExecutor
from mcp_server.core.registry import ProvisionerRegistry
from mcp_server.database import get_vmid
from mcp_server.schemas.base import ProvisioningManifest 
from mcp_server.schemas.proxmox import ProxmoxVMCreateInput
from mcp_server.utils import get_env_int

VMID_MIN = get_env_int("PM_VMID_MIN", 20000)
VMID_MAX = get_env_int("PM_VMID_MAX", 30000)

lock = asyncio.Lock()

terraform_executor = TerraformExecutor(
    working_dir="./terraform/proxmox",
    backend_url="http://127.0.0.1:8000/terraform/state"
)

ansible_executor = AnsibleExecutor(
    ansible_dir="./ansible",
    default_playbook="base.yml",
    default_inventory="sandbox.proxmox.yml"
)

@ProvisionerRegistry.register
class ProxmoxVMProvisioner(ResourceProvisioner):
    @property
    def tf_executor(self):
        return terraform_executor
    
    @property
    def ab_executor(self):
        return ansible_executor

    @classmethod
    def provider_name(cls):
        return CloudProvider.PROXMOX

    @classmethod
    def resource_type(cls):
        return "vm"
    
    async def prepare_data(self, params: ProxmoxVMCreateInput) -> ProvisioningManifest:
        async with lock:
            vmid = await get_vmid(VMID_MIN, VMID_MAX)

        tf_vars = params.model_dump()
        tf_vars["vmid"] = vmid

        return ProvisioningManifest(
            tf_vars=tf_vars
        )
        
    async def list_all(self) -> List[Dict[str, Any]]:
        """
        현재 Proxmox 노드에 배포된 VM 리소스 목록 조회
        """
        resources = await super().list_all()

        if not resources:
            return []
        
        for item in resources:
            try:
                metadata = json.loads(item.get("metadata", "{}"))

                tf_vars = metadata.get("tf_vars", {})
                
                item["flavor"] = tf_vars.get("flavor") or "N/A"
                item["vmid"]  = tf_vars.get("vmid") or "N/A"

                del item["metadata"]
            except (json.JSONDecodeError, TypeError):
                item["flavor"] = item["vmid"]  = "N/A"

        return resources
