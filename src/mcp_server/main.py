# mcp_server/main.py
import logging
import traceback
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import JSONResponse
from fastapi_mcp import FastApiMCP
from contextlib import asynccontextmanager

# Routers
from mcp_server.api.tf_backend import router as tf_router
from mcp_server.api.mcp_router import router as mcp_router

# Database
from mcp_server.database import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(name)s - %(message)s")
logger = logging.getLogger(__name__)

def verify_local_request(request: Request):
    """
    요청한 클라이언트의 IP가 인지 확인하는 함수.
    """
    client_ip = request.client.host

    if client_ip not in ("127.0.0.1", "::1", "172.18.0.1"):
        logger.warning(f"비정상적인 접근 시도로 차단됨: {client_ip}가 Terraform Backend에 접근 시도")
        raise HTTPException(status_code=403)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("MCP Server 가동 준비 중...")
    await init_db()
    yield
    logging.info("MCP Server를 종료합니다.")

app = FastAPI(
    title="Infrastructure Provisioning MCP",
    description="인프라 자원을 프로비저닝하는 도구가 정의된 MCP Server",
    version="1.0.0",
    lifespan=lifespan
)

@app.exception_handler(Exception)
async def debug_exception_handler(request: Request, exc: Exception):
  print(f"{request.url.path}")
  print(f"{str(exc)}")
  traceback.print_exc()
  return JSONResponse(
    status_code=500,
    content={"message": "Internal Server Error", "trace": str(exc)}
  )


#app.include_router(tf_router, prefix="/terraform", dependencies=[Depends(verify_local_request)])
app.include_router(tf_router, dependencies=[Depends(verify_local_request)])
app.include_router(mcp_router)

mcp = FastApiMCP(app, include_tags=["mcp"])
mcp.mount_http(mcp_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("mcp_server.main:app", host="0.0.0.0", port=8000, reload=False)
