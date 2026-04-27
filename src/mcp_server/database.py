# mcp_server/database.py
import os
import json
import aiosqlite
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from mcp_server.core.constants import ResourceState, CloudProvider

logger = logging.getLogger(__name__)

# 환경 변수에서 DB 경로 로드 (기본값: 현재 디렉토리의 infra_state.db)
DB_PATH = os.getenv("DB_PATH", "./data/infra_state.db")

async def init_db():
    """
    데이터베이스 스키마 초기화.
    """
    logger.info("데이터베이스 초기화를 시작합니다.")

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    
    async with get_db_connection() as conn:
        await conn.executescript("""
            -- WAL 모드 활성화
            PRAGMA journal_mode=WAL;

            -- # 1. Resource 테이블 및 트리거 생성
            CREATE TABLE IF NOT EXISTS resource (
                resource_id TEXT PRIMARY KEY, -- 고유 식별자
                name TEXT NOT NULL UNIQUE, -- 리소스 이름
                provider TEXT NOT NULL, -- Cloud Provider(AWS, GCP, Azure, Proxmox 등)
                type TEXT NOT NULL, -- 리소스 유형(vm, lxc 등)
                state TEXT NOT NULL, -- 리소스 상태(PENDING, RUNNING 등)
                metadata TEXT, -- Cloud Provider별 식별 데이터 정보
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP, -- 생성 시간
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP -- 갱신 시간
            );
                                 
            CREATE TRIGGER IF NOT EXISTS trg_resource_updated_at
            AFTER UPDATE ON resource
            BEGIN
                UPDATE resource SET updated_at = CURRENT_TIMESTAMP WHERE resource_id = OLD.resource_id;
            END;

            -- # 2. tf_state 테이블 및 트리거 생성
            CREATE TABLE IF NOT EXISTS tf_state (
                resource_id TEXT PRIMARY KEY, -- 고유 식별자
                data TEXT, -- tfstate 원본 데이터
                is_locked BOOLEAN DEFAULT 0, -- 잠금 여부 식별자(해제: 0, 잠금: 1)
                lock_info TEXT, -- Lock Info JSON 내용
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP -- 생성/갱신 시간
            );
   
            CREATE TRIGGER IF NOT EXISTS trg_tf_state_updated_at
            AFTER UPDATE ON tf_state
            BEGIN
                UPDATE tf_state SET updated_at = CURRENT_TIMESTAMP WHERE resource_id = OLD.resource_id;
            END;
        """)
        await conn.commit()
    
    await _recover_orphaned_locks()
    logger.info("데이터베이스 스키마 및 초기 설정이 완료되었습니다.")

async def _recover_orphaned_locks():
    """
    서버가 강제 종료되어 PROVISIONING 상태로 남아있는 고립된 리소스를 ERROR 상태로 복구(해제)하는 함수.
    """
    async with get_db_connection() as conn:
        async with conn.execute(f"""
            UPDATE resource 
            SET state = '{ResourceState.ERROR}'
            WHERE state IN ('{ResourceState.PROVISIONING}', '{ResourceState.DESTROYING}')
        """) as cursor:                    
            if cursor.rowcount > 0:
                logger.warning(f"{cursor.rowcount}개의 고립된(Orphaned) 작업 상태를 'ERROR'로 초기화했습니다.")
                                
        await conn.commit()

@asynccontextmanager
async def get_db_connection() -> AsyncGenerator[aiosqlite.Connection, None]:
    """
    DB 연결을 제공하는 Context Manager.
    """
    async with aiosqlite.connect(DB_PATH, timeout=10.0) as db:
        db.row_factory = aiosqlite.Row
        yield db

async def get_vmid(min_vmid: int, max_vmid: int) -> int:
    """
    Database의 metadata를 조회하여 사용 가능한 Proxmox VMID를 반환한다.
    """
    async with get_db_connection() as conn:
        async with conn.execute("""
            SELECT CAST(json_extract(metadata, '$.tf_vars.vmid') AS INTEGER) as vmid
            FROM resource
            WHERE provider = ? 
                AND type = 'vm'
                AND vmid IS NOT NULL
        """, (str(CloudProvider.PROXMOX),)) as cursor:
            rows = await cursor.fetchall()
            used_ids = {row["vmid"] for row in rows}

            for candidate in range(min_vmid, max_vmid + 1):
                if candidate not in used_ids:
                    logger.info(f"범위 {min_vmid}-{max_vmid} 내 빈 번호 할당: {candidate}")
                    return candidate
                
            raise RuntimeError(f"범위 {min_vmid}-{max_vmid} 내에 사용할 수 있는 빈 ID가 없습니다.")

async def register_new_resource(resource_id: str, name: str, provider: CloudProvider, resource_type: str, state: str, metadata: dict = None):
    """
    리소스 등록 함수.
    """
    if not isinstance(provider, CloudProvider):
        logger.warning(f"잘못된 Provider 타입이 입력됨: {type(provider)}")

    async with get_db_connection() as conn:
        await conn.execute("""
            INSERT INTO resource (resource_id, name, provider, type, state, metadata)
            VALUES (?, ?, ?, ?, ?, ?)                   
        """, (resource_id, name, str(provider), resource_type, str(state), json.dumps(metadata or {})))

        await conn.commit()

async def update_resource_state(resource_id: str, state: str, metadata: dict = None):
    """
    리소스 상태 및 메타데이터 업데이트 함수.
    """
    async with get_db_connection() as conn:
        if metadata:
            await conn.execute("""
                UPDATE resource SET state = ?, metadata = ?
                WHERE resource_id = ?
            """, (str(state), json.dumps(metadata), resource_id))

        else:
            await conn.execute("""
                UPDATE resource SET state = ?
                WHERE resource_id = ?
            """, (str(state), resource_id))
        
        await conn.commit()

async def delete_resource(resource_id: str):
    """
    리소스 삭제 함수
    """
    async with get_db_connection() as conn:
        await conn.execute("DELETE FROM resource WHERE resource_id = ?", (resource_id,))
        await conn.commit()
        logger.info(f"[{resource_id}] 리소스 데이터 삭제 완료.")

async def get_resources_by_type(provider: CloudProvider, resource_type: str):
    """
    특정 Provider와 타입의 모든 리소스 조회.
    """
    async with get_db_connection() as conn:
        async with conn.execute("""
            SELECT resource_id, name, type, state, metadata, created_at, updated_at
            FROM resource
            WHERE provider = ? AND type = ?                      
        """, (str(provider), resource_type)) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

async def get_resource(resource_id: str) -> dict:
    """
    특정 리소스의 전체 정보를 DB에서 조회합니다.
    삭제(Destroy) 시 메타데이터(tf_vars)를 복원하기 위해 필수적인 함수입니다.
    """
    async with get_db_connection() as conn:
        async with conn.execute("""
            SELECT resource_id, name, provider, type, state, metadata, created_at, updated_at
            FROM resource
            WHERE resource_id = ?
        """, (resource_id,)) as cursor:
            row = await cursor.fetchone()

        if row:
            return dict(row)
        return None
