# mcp_server/api/mcp/proxmox.py
from fastapi import APIRouter
from mcp_server.provisioners.proxmox.vm import ProxmoxVMProvisioner
from mcp_server.schemas.proxmox import ProxmoxVMCreateInput, ProxmoxVMDestroyInput

# Proxmox VM Tools
router = APIRouter(tags=["proxmox"])
pm_vm = ProxmoxVMProvisioner()

@router.post("/pm_create_vm", operation_id="pm_create_vm", description=(
    "Proxmox 노드에 VM을 1개 생성하고 기초 환경을 구성하는 도구이다.\n"
    "이 도구는 사용 시 다음 규칙을 준수해야 한다.\n"
    "1. 여러 대의 VM을 생성해야 할 경우에는, 이 도구를 반복해서 호출해야 한다.\n"
    "2. name 파라미터는 반드시 소문자와 하이픈(-)만 사용해야 한다." 
))
async def pm_create_vm(params: ProxmoxVMCreateInput):
    return await pm_vm.create(params)
    
@router.post("/pm_update_vm", operation_id="pm_update_vm", description=(
    "기존에 생성된 Proxmox VM의 설정(스펙, 용도 등)을 변경하고 업데이트하는 도구이다.\n"
    "이 도구는 사용 시 다음 규칙을 준수해야 한다.\n"
    "1. 반드시 업데이트할 대상 VM의 정확한 name 파라미터를 포함해야 한다.\n"
    "2. flavor(스펙)나 purpose(용도) 등 변경하려는 파라미터만 포함하여 전달하면 된다."
))
async def pm_update_vm(params: ProxmoxVMCreateInput):
    return await pm_vm.update(params)

@router.post("/pm_destroy_vm", operation_id="pm_destroy_vm", description="Proxmox 노드에 있는 특정 이름의 VM을 삭제하는 도구이다.")
async def pm_destroy_vm(params: ProxmoxVMDestroyInput):
    return await pm_vm.destroy(params)

@router.get("/pm_list_vm", operation_id="pm_list_vm", description="Proxmox 노드에 생성된 전체 VM 목록을 조회하는 도구이다.")
async def pm_list_vm():
    return await pm_vm.list_all()
