# mcp_server/core/executor/terraform.py
import asyncio
import os
import json
import logging
import shutil
from typing import Dict, Any, Optional, List

class TerraformExecutor:
    """
    Terraform 명령어를 실행하는 클래스.
    """
    def __init__(self, working_dir: str, backend_url: str):
        self.working_dir = working_dir
        self.backend_url = backend_url
        self.logger = logging.getLogger(__name__)
        self.lock = asyncio.Lock()

    async def _exec(
        self, 
        resource_id: str, 
        command: str, 
        vars: Optional[Dict[str, Any]] = None, 
        extra_args: Optional[List[str]] = None
    ):
        """
        내부 subprocess 실행 로직
        """
        target_url = f"{self.backend_url}/{resource_id}"

        if command == "init":
            dot_tf_dir = os.path.join(self.working_dir, ".terraform")
            if os.path.exists(dot_tf_dir):
                self.logger.info(f"[{resource_id}] 이전 테라폼 캐시 삭제 중...")
                shutil.rmtree(dot_tf_dir)

        tf_env = os.environ.copy()
        tf_env.update({
            "TF_HTTP_ADDRESS": target_url,
            "TF_HTTP_LOCK_ADDRESS": target_url,
            "TF_HTTP_UNLOCK_ADDRESS": target_url,
            "TF_IN_AUTOMATION": "true"
        })

        full_cmd = ["terraform", command, "-input=false", "-no-color"]
        if command in ["apply", "destroy"]:
            full_cmd.append("-auto-approve")
        elif command in ["init"]:
            full_cmd.extend([
            "-reconfigure",
            f"-backend-config=address={target_url}",
            f"-backend-config=lock_address={target_url}",
            f"-backend-config=unlock_address={target_url}",
        ])

        if extra_args:
            full_cmd.extend(extra_args)

        if vars:
            for k, v in vars.items():
                if isinstance(v, (dict, list)):
                    value_str = json.dumps(v)
                else:
                    value_str = str(v)

                full_cmd.append(f"-var={k}={value_str}")

        # subprocesses 순차 처리 보장(동시성 제어)
        async with self.lock:
            self.logger.debug(f"[{resource_id}] Lock 획득 - Terraform 실행 시작")

            process = await asyncio.create_subprocess_exec(
                *full_cmd, env=tf_env, cwd=self.working_dir,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            self.logger.debug(f"[{resource_id}] Lock 해제 - Terraform 실행 종료")

        success = process.returncode == 0
        out_str = stdout.decode(errors="replace").strip()
        err_str = stderr.decode(errors="replace").strip()

        if not success:
            self.logger.error(
                f"[{resource_id}] Terraform {command} 명령 실패 (ExitCode: {process.returncode})\n"
                f"Error Details: {err_str if err_str else out_str}..."
            )

        return success, out_str, err_str
    
    async def init(self, resource_id: str):
        self.logger.info(f"[{resource_id}] 백엔드 연결 초기화 중...")
        return await self._exec(resource_id, "init")
    
    async def apply(self, resource_id: str, vars: Dict[str, Any]):
        self.logger.info(f"[{resource_id}] 프로비저닝 배포 중...")
        return await self._exec(resource_id, "apply", vars=vars)
    
    async def destroy(self, resource_id: str, vars: Dict[str, Any]):
        self.logger.info(f"[{resource_id}] 리소스 삭제 중...")
        return await self._exec(resource_id, "destroy", vars=vars)
