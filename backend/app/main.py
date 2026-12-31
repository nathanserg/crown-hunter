import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from app.config import FRONTEND_BUILD_DIR
from app.db import init_db
from app.errors import DomainError
from app.library import keep_fresh, syncer
from app.routers import auth, library


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    keeper = asyncio.create_task(keep_fresh())
    yield
    keeper.cancel()
    await syncer.stop()


app = FastAPI(title="CrownHunter", lifespan=lifespan)

for module in (auth, library):
    app.include_router(module.router, prefix="/api")


@app.exception_handler(DomainError)
async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


# In production the backend also serves the built frontend (cd frontend && npm run build).
if FRONTEND_BUILD_DIR.is_dir():
    build_dir = FRONTEND_BUILD_DIR.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404)
        file = (build_dir / path).resolve()
        if path and file.is_file() and build_dir in file.parents:
            return FileResponse(file)
        return FileResponse(build_dir / "200.html")  # single-page app: it picks the page
