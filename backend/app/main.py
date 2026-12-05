import json
import logging
import os
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymysql.err import OperationalError

from app.core.logging import configure_logging
from app.routers import auth, guest, kitchen, member, public, staff

configure_logging()
logger = logging.getLogger("restaurant.api")
app = FastAPI(title="中餐厅智能点餐与供餐协同系统", version="1.1")

allowed_origins = [x.strip() for x in os.environ.get("ALLOWED_ORIGINS", "http://127.0.0.1:5178,http://localhost:5178").split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Member-Token", "X-Request-ID"],
)


@app.middleware("http")
async def request_trace_and_headers(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid4().hex[:12]
    started = monotonic()
    response = await call_next(request)
    elapsed_ms = int((monotonic() - started) * 1000)
    response.headers["X-Request-ID"] = req_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path != "/api/v1/health":
        logger.info(
            json.dumps(
                {"req_id": req_id, "method": request.method, "path": request.url.path, "status": response.status_code, "ms": elapsed_ms},
                ensure_ascii=False,
            )
        )
    return response


@app.exception_handler(HTTPException)
def on_http(_request, error):
    data = error.detail if isinstance(error.detail, dict) else {"code": "HTTP_ERROR", "message": str(error.detail)}
    return JSONResponse(status_code=error.status_code, content=data, headers=error.headers)


@app.exception_handler(RequestValidationError)
def on_validation(_request, error):
    issues = [{"field": ".".join(str(x) for x in e["loc"]), "message": e["msg"]} for e in error.errors()]
    return JSONResponse(status_code=422, content={"code": "INVALID_INPUT", "message": "输入格式有误", "issues": issues})


@app.exception_handler(OperationalError)
def on_database(_request, error):
    if error.args[0] in {1205, 1213}:
        return JSONResponse(status_code=409, content={"code": "TRANSACTION_RETRY", "message": "数据正在更新，请重试"})
    return JSONResponse(status_code=503, content={"code": "DATABASE_UNAVAILABLE", "message": "数据库暂时不可用"})


api = APIRouter(prefix="/api/v1")
for sub_router in (public.router, auth.router, guest.router, staff.router, kitchen.router, member.router):
    api.include_router(sub_router)
app.include_router(api)
