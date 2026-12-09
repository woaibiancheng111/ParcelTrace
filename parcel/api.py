import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from urllib.parse import urlsplit
from .agent import investigate
from .db import Store, Conflict, Missing
from .model import Manifest, Review
from .demo import demos
from .replay import compare, Replay

ROOT = Path(__file__).resolve().parent.parent


def create_app(path=None, seed=True):
    @asynccontextmanager
    async def life(app):
        s = Store(path or os.environ.get("PARCEL_DB", ROOT / "var" / "parcel.sqlite"))
        if seed:
            for m in demos():
                s.ingest(m)
        app.state.store = s
        yield

    app = FastAPI(title="ParcelTrace · 仓配调查台", version="1.0.0", lifespan=life)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method == "POST"
            and origin
            and urlsplit(origin).netloc != request.headers.get("host")
        ):
            return JSONResponse({"detail": "跨源写入被拒绝"}, 403)
        return await call_next(request)

    @app.exception_handler(Conflict)
    async def conflict(req, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(Missing)
    async def missing(req, exc):
        return JSONResponse({"detail": "未找到快照"}, 404)

    @app.get("/health")
    def health():
        with app.state.store.tx() as c:
            c.execute("SELECT 1").fetchone()
        return {"status": "ok"}

    @app.get("/api/cases")
    def listing():
        return app.state.store.listing()

    @app.post("/api/cases")
    def ingest(m: Manifest):
        created = app.state.store.ingest(m)
        return JSONResponse({"id": m.id, "created": created}, 201 if created else 200)

    @app.get("/api/cases/{id}")
    def detail(id: str):
        return app.state.store.detail(id)

    @app.post("/api/cases/{id}/run")
    def run(id: str):
        return app.state.store.run(id, investigate)

    @app.post("/api/cases/{id}/review")
    def review(id: str, r: Review):
        return app.state.store.review(id, r)

    @app.post("/api/cases/{id}/replay")
    def replay(id: str, q: Replay):
        m = Manifest.model_validate(app.state.store.detail(id)["manifest"])
        if len(m.scans) == 150 and q.scenario == "pickup_received":
            raise Conflict("快照已达扫描记录上限，请选择水位回放。")
        return compare(m, q)

    app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="desk")
    return app


app = create_app()
