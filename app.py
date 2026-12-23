"""TRACE & SOUL — run python app.py for a local, persistent installation."""
from contextlib import closing, asynccontextmanager
import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import core
import posts
import projects
import legal


@asynccontextmanager
async def lifespan(application: FastAPI):
    with closing(core.connect()) as db:
        for module in (core, posts, projects, legal):
            module.setup(db)
        db.commit()
    yield


app = FastAPI(title="Trace & Soul", lifespan=lifespan, docs_url=None,
              redoc_url=None, openapi_url=None)
STATIC = Path(__file__).resolve().parent / "static"


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"detail": "請檢查欄位是否完整，並確認文字長度及數字格式。"}, status_code=422)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        # No cross-origin requests or plain HTML form submissions.
        if request.headers.get("x-requested-with") != "TraceSoul" or \
                request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
            return JSONResponse({"detail": "請從本站操作。"}, status_code=403)
        size = request.headers.get("content-length", "")
        if not size and request.method == "DELETE" and "transfer-encoding" not in request.headers:
            size = "0"
        if not size.isdigit() or len(size) > 10:
            return JSONResponse({"detail": "請提供有效的資料長度。"}, status_code=411)
        if int(size) > (9 * 1024**2 if request.url.path.startswith("/api/posts") else 100000):
            return JSONResponse({"detail": "提交的資料太大，圖片請小於 8 MB。"}, status_code=413)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
        "img-src 'self' blob: data:; form-action 'self'; style-src 'self' 'unsafe-inline'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith('/api/'):
        response.headers["Cache-Control"] = "private, no-store"
    return response


for module in (core, posts, projects, legal):
    app.include_router(module.router)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.getenv("TRACE_HOST", "127.0.0.1"),
                port=int(os.getenv("PORT", "8000")), proxy_headers=False)
