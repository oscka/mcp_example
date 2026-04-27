# mcp_server/core/base.py
import json
import logging
import asyncio
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from sqlite3 import IntegrityError
from mcp_server import database as db_service
from mcp_server.core.constants import ResourceState, CloudProvider
from mcp_server.schemas.base import ProvisioningManifest

_vmid_lock = asyncio.Lock()

class ResourceProvisioner(ABC):
    """
    모든 인프라 리소스 프로비지너의 최상위 추상 클래스.
    VM, LXC, Network 등 모든 리소스 관리 클래스는 이 클래스를 상속받아야 한다.
    """
    def __init__(self):
        self.logger = logging.getLogger(f"{self.__class__.__module__}.{self.__class__.__name__}")

    @property
    @abstractmethod
    def tf_executor(self):
        """
        Terraform Executor
        """
        pass

    @property
    @abstractmethod
    def ab_executor(self):
        """
        Ansible Executor
        """
        pass

    @classmethod
    @abstractmethod
    def provider_name(cls) -> CloudProvider:
        """
        Provider(Proxmox, AWS, Azure, GCP 등)을 반환한다.
        """
        pass

    @classmethod
    @abstractmethod
    def resource_type(cls) -> str:
        """
        리소스 타입 (예: 'vm', 'lxc')
        """
        pass

    @abstractmethod
    async def prepare_data(self, params: Any) -> ProvisioningManifest:
        """
        TF 변수 및 메타데이터를 준비하는 Hook.
        params 매개변수는 Pydantic 객체 형태로 들어온다.
        """
        pass
    
    async def create(self, params: Any) -> Dict[str, Any]:
        """
        리소스를 생성하는 함수
        """
        resource_id = f"{self.provider_name()}-{params.name}"

        # LIFECYCLE - PENDING
        try:
            await self.register_resource(resource_id, params.name, ResourceState.PENDING)
            
            async with _vmid_lock:
                prepared_data = await self.prepare_data(params)
                metadata = prepared_data.model_dump()
                tf_vars = prepared_data.tf_vars

                # LIFECYCLE - PROVISIONING
                await self.update_state(resource_id, ResourceState.PROVISIONING, metadata)
        except IntegrityError:
            self.logger.info(f"[{resource_id}] 중복 요청 감지 (Unique 제약 조건 위반).")   
            existing = await db_service.get_resource(resource_id)
            state = existing.get("state") if existing else "UNKNOWN"
            return {
                "success": True,
                "message": f"현재 '{params.name}' 리소스가 '{state}' 상태입니다."
            }

        async def run_provisioning_task():
            metadata = {}

            try:
                init_success, _, init_err = await self.tf_executor.init(resource_id)
                if not init_success:
                    raise RuntimeError(f"초기화 실패: {init_err}")
            
                apply_success, apply_out, apply_err = await self.tf_executor.apply(resource_id, vars=tf_vars)
                if not apply_success:
                    raise RuntimeError(f"생성 실패: {apply_err}")
            
                self.logger.info(f"[{resource_id}] {self.resource_type().upper()} 리소스 생성 완료. 환경 구성을 시작합니다.")

                # LIFECYCLE - CONFIGURING
                await self.update_state(resource_id, ResourceState.CONFIGURING, metadata)

                ansible_success, ansible_out = await self.ab_executor.run_playbook(target_name=params.name)
                if not ansible_success:
                    raise RuntimeError(f"Ansible 환경 구성 실패: {ansible_out}")

                # LIFECYCLE - RUNNING
                await self.update_state(resource_id, ResourceState.RUNNING, metadata)
                self.logger.info(f"[{resource_id}] 모든 프로비저닝 작업 완료.")

            # LIFECYCLE - ERROR
            except Exception as e:
                await self.update_state(resource_id, ResourceState.ERROR, metadata)
                self.logger.error(f"[{resource_id}] {self.resource_type().upper()} 리소스 생성 중 오류가 발생하였습니다: {e}")
            
        asyncio.create_task(run_provisioning_task())
            
        return {
            "success": True,
            "resource_id": resource_id,
            "message": f"'{params.name}' 생성이 시작되었습니다.",
        }

    async def update(self, params: Any) -> Dict[str, Any]:
        """
        기존 리소스의 설정(스펙, 테라폼 코드 변경 등)을 반영하는 함수
        """
        resource_id = f"{self.provider_name()}-{params.name}"
        resource = await db_service.get_resource(resource_id)
        if not resource:
            raise RuntimeError(f"업데이트할 리소스({resource_id})를 찾을 수 없습니다.")

        old_metadata = json.loads(resource["metadata"]) if isinstance(resource["metadata"], str) else (resource["metadata"] or {})

        async def run_update_task():
            try:
                prepared_data = await self.prepare_data(params)
                new_metadata = {**old_metadata, **prepared_data.model_dump()}

                await self.update_state(resource_id, ResourceState.PROVISIONING, new_metadata)

                self.logger.info(f"[{resource_id}] 변경된 설정으로 Terraform 업데이트를 시작합니다.")
                await self.update_state(resource_id, ResourceState.PROVISIONING, new_metadata)

                init_success, _, init_err = await self.tf_executor.init(resource_id)
                if not init_success:
                    raise RuntimeError(f"업데이트 전 초기화 실패: {init_err}")

                apply_success, apply_out, apply_err = await self.tf_executor.apply(resource_id, vars=prepared_data.tf_vars)
                if not apply_success:
                    raise RuntimeError(f"업데이트 실패: {apply_err}")

                await self.update_state(resource_id, ResourceState.RUNNING, new_metadata)

            except Exception as e:
                self.logger.error(f"[{resource_id}] 업데이트 중 오류 발생: {e}")
                await self.update_state(resource_id, ResourceState.ERROR, old_metadata)

        asyncio.create_task(run_update_task())

        return {
            "success": True, 
            "message": f"'{params.name}' 업데이트 프로세스를 시작했습니다."
        }

    async def destroy(self, params: Any) -> Dict[str, Any]:
        """
        리소스 삭제
        """
        resource_id = f"{self.provider_name()}-{params.name}"
        
        async def run_destroy_task():
            metadata = {}
            try:
                resource_data = await db_service.get_resource(resource_id)
                if not resource_data:
                    raise RuntimeError(f"DB에서 리소스({resource_id}) 정보를 찾을 수 없습니다.")

                metadata = json.loads(resource_data['metadata']) if isinstance(resource_data['metadata'], str) else resource_data['metadata'] 
                tf_vars = metadata.get('tf_vars', {})

                self.logger.info(f"[{resource_id}] 리소스 삭제 프로세스 시작...")
                await self.update_state(resource_id, ResourceState.DESTROYING)

                init_success, _, init_err = await self.tf_executor.init(resource_id)
                if not init_success:
                    raise RuntimeError(f"삭제 전 Terraform 초기화 실패: {init_err}")

                destroy_success, _, destroy_err = await self.tf_executor.destroy(resource_id, vars=tf_vars)
                if not destroy_success:
                    raise RuntimeError(f"삭제 실패: {destroy_err}")
        
                await self.unregister_resource(resource_id)
                self.logger.info(f"[{resource_id}] 리소스 삭제 완료.")
        
            except Exception as e:
                self.logger.error(f"[{resource_id}] 삭제 실패: {e}")
                await self.update_state(resource_id, ResourceState.ERROR, metadata)

        asyncio.create_task(run_destroy_task())

        return {
            "success": True,
             "message": f"'{params.name}' 삭제 프로세스를 시작했습니다."
        }

    async def list_all(self) -> List[Dict[str, Any]]:
        """
        리소스 목록 조회
        """
        return await db_service.get_resources_by_type(
            self.provider_name(), self.resource_type()
        )

    async def register_resource(self, resource_id: str, name: str, state: ResourceState, metadata: Optional[dict] = None):
        """
        Provisioner가 호출할 리소스 상태 등록 Helper
        """
        await db_service.register_new_resource(resource_id, name, self.provider_name(), self.resource_type(), state, metadata)

    async def update_state(self, resource_id: str, state: ResourceState, metadata: Optional[dict] = None):
        """
        Provisioner가 호출할 리소스 상태 업데이트 Helper
        """
        await db_service.update_resource_state(resource_id, state, metadata)

    async def unregister_resource(self, resource_id: str):
        """
        Provisioner가 호출할 리소스 삭제 Helper
        """
        await db_service.delete_resource(resource_id)
