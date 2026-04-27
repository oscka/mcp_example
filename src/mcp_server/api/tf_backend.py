# # mcp_server/api/tf_backend.py
import logging
from fastapi import APIRouter, Request, Response
from database import get_db_connection

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/terraform", tags=["Terraform Backend"])

@router.get("/state/{ID}")
async def get_state(ID: str):
    """
    Terraform 상태 조회 (초기화 및 Apply 시 호출)
    """
    async with get_db_connection() as conn:
        async with conn.execute("""
            SELECT data FROM tf_state WHERE resource_id = ?
        """, (ID,)) as cursor:
            row = await cursor.fetchone()

    # 데이터가 있으면 JSON 반환, 없으면 204 No Content 반환.(현재 Apply된 리소스가 없는 것으로 인식.)
    if row and row["data"]:
        return Response(content=row["data"], media_type="application/json")

    return Response(status_code=204)

@router.post("/state/{ID}")
async def update_state(request: Request, ID: str):
    """
    Terraform 상태 저장 (Apply 완료 후 반환되는 JSON 반환 값 저장)
    """
    state_data = await request.body()
    state_text = state_data.decode('utf-8')

    async with get_db_connection() as conn:
        await conn.execute("""
            INSERT INTO tf_state (resource_id, data, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(resource_id) DO UPDATE SET
                data = excluded.data,
                updated_at = CURRENT_TIMESTAMP
        """, (ID, state_text))
        await conn.commit()

    logger.info(f"[{ID}] 리소스의 Terraform 상태가 성공적으로 저장되었습니다.")
    return Response(status_code=200)

@router.api_route("/state/{ID}", methods=["LOCK"])
async def lock_state(request: Request, ID: str):
    """
    동시성 제어 (다른 작업자가 동시에 Apply를 시도하는 것을 방지)
    """
    lock_info_data = await request.body()
    lock_info_text = lock_info_data.decode('utf-8')

    async with get_db_connection() as conn:
        # 1. 잠겨있는 지 확인
        async with conn.execute("""
            SELECT is_locked, lock_info FROM tf_state WHERE resource_id = ?       
        """, (ID,)) as cursor:
            row = await cursor.fetchone()

        # 2. 잠겨있을 경우 423 Locked 에러와 함께 기존 Lock Info를 반환
        if row and row["is_locked"]:
            logger.warning(f"[{ID}] 리소스가 사용 중입니다.")
            return Response(status_code=423, content=row["lock_info"], media_type="application/json")
        
        # 3. 잠겨있지 않은 경우 잠금
        await conn.execute("""
            INSERT INTO tf_state (resource_id, is_locked, lock_info, updated_at)
            VALUES (?, 1, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(resource_id) DO UPDATE SET
                is_locked = 1,
                lock_info = excluded.lock_info,
                updated_at = CURRENT_TIMESTAMP    
        """, (ID, lock_info_text))
        await conn.commit()

    logger.info(f"[{ID}] 리소스를 사용합니다.")
    return Response(status_code=200)

@router.api_route("/state/{ID}", methods=["UNLOCK"])
async def unlock_state(ID: str):
    """
    동시성 제어 (잠금 해제 수행)
    """
    async with get_db_connection() as conn:
        await conn.execute("""
            UPDATE tf_state
            SET is_locked = 0,
                lock_info = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE resource_id = ?
        """, (ID,))
        await conn.commit()

    logger.info(f"[{ID}] 리소스 사용을 중단합니다.")
    return Response(status_code=200)

@router.delete("/state/{ID}")
async def delete_state(ID: str):
    """
    Terraform 상태 삭제
    """
    async with get_db_connection() as conn:
        await conn.execute("DELETE FROM tf_state WHERE resource_id = ?", (ID,))
        await conn.commit()

    logger.info(f"[{ID}] 리소스의 Terraform 상태 데이터가 삭제되었습니다.")
    return Response(status_code=200)
