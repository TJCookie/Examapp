"""FastAPI 应用入口。

开发环境：仅提供 API（Vite dev server 代理前端请求）
生产环境：mount Vue 构建产物，一个端口对外服务
"""

from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.routers import auth, bank, practice, wrong_question


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动/关闭时的资源管理。"""
    # 启动时：确保上传目录存在
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    yield
    # 关闭时：清理资源（当前无需操作）


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# ── CORS 中间件（开发环境允许 Vite dev server 跨域）─────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API 路由注册 ──────────────────────────────────────────
app.include_router(auth.router)
app.include_router(bank.router)
app.include_router(practice.router)
app.include_router(wrong_question.router)


# ── 全局异常处理 ──────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """统一错误响应格式，生产环境脱敏错误详情。"""
    return JSONResponse(
        status_code=500,
        content={
            "code": 500,
            "data": None,
            "message": "服务器内部错误" if not settings.DEBUG else str(exc),
        },
    )


# ── 健康检查（必须在静态文件挂载之前注册）───────────────────
@app.get("/api/health")
async def health_check():
    """健康检查接口。"""
    return {"code": 200, "data": {"status": "ok"}, "message": "ok"}


# ── 生产环境：托管前端静态文件 ─────────────────────────────
# 仅当 dist/ 目录存在时挂载（部署时执行 npm run build 后产生）
frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(frontend_dist), html=True),
        name="static",
    )
