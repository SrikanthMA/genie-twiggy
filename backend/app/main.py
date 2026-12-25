import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool
from starlette.routing import Route

from . import mcp_server
from .agent.api import router as agent_router
from .api.commerce import router as commerce_router
from .api.voice import router as voice_router
from .config import get_settings
from .db import session_scope
from .errors import CommerceError
from .seed import seed
from .services import orders

log = logging.getLogger("twiggy")
settings = get_settings()
for noisy in ("httpx", "httpx2", "mcp.server.streamable_http_manager"):
    logging.getLogger(noisy).setLevel(logging.WARNING)


async def _simulator() -> None:
    while True:
        try:
            await run_in_threadpool(orders.tick)
        except Exception:
            log.exception("order simulator pass failed")
        await asyncio.sleep(settings.sim_tick_s)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await run_in_threadpool(seed)
    # A session manager can run only once, so each app start gets its own.
    mcp_server.endpoint.manager = mcp_server.make_manager()
    task = asyncio.create_task(_simulator())
    async with mcp_server.endpoint.manager.run():
        yield
    task.cancel()


app = FastAPI(title="Twiggy Commerce API", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")], allow_credentials=True,
        allow_methods=["*"], allow_headers=["*"],
    )  # fmt: skip


_CSP = "; ".join(
    (
        "default-src 'self'", "img-src 'self' data: https://*.wikimedia.org", "style-src 'self' 'unsafe-inline'", "font-src 'self' data:",
        "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
    )
)  # fmt: skip


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if not request.url.path.startswith("/api/docs"):  # the API docs page loads its own assets
        response.headers["Content-Security-Policy"] = _CSP
    if request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@app.exception_handler(CommerceError)
async def commerce_error(_: Request, e: CommerceError) -> JSONResponse:
    return JSONResponse(e.as_dict(), status_code=e.status)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, e: RequestValidationError) -> JSONResponse:
    fields = [{"field": ".".join(map(str, x["loc"][1:])), "problem": x["msg"].removeprefix("Value error, ")} for x in e.errors()]
    message = "; ".join(f"{f['field']}: {f['problem']}" for f in fields)
    return JSONResponse(CommerceError("INVALID_INPUT", message, 422, fields=fields).as_dict(), status_code=422)


@app.api_route("/api/health", methods=["GET", "HEAD"])  # uptime pingers send HEAD
def health() -> dict:
    with session_scope() as db:
        db.execute(text("select 1"))
    return {
        "ok": True, "llm": settings.llm_on, "model": settings.llm_model if settings.llm_on else None,
        "tool_mode": settings.llm_tool_mode if settings.llm_on else None, "voice_transcription": settings.stt_on,
    }  # fmt: skip


app.include_router(commerce_router)
app.include_router(agent_router)
app.include_router(voice_router)
for path in ("/mcp", "/mcp/"):
    app.router.routes.append(Route(path, endpoint=mcp_server.endpoint, methods=["GET", "POST", "DELETE"]))

if settings.frontend_dist.is_dir():
    app.mount("/assets", StaticFiles(directory=settings.frontend_dist / "assets"), name="assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str):
        # MCP clients probe /.well-known; they must get a 404, not a web page.
        if path.startswith(("api/", ".well-known/", "mcp")):
            return JSONResponse(CommerceError("NOT_FOUND", "Not found.", 404).as_dict(), status_code=404)
        root = settings.frontend_dist.resolve()
        file = (root / path).resolve()
        if path and file.is_file() and file.is_relative_to(root):
            return FileResponse(file)
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
